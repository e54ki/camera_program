# =============================================================================
# utils/camera_worker.py — ライブ映像取り込みスレッド
# =============================================================================
# 【このファイルの役割】
# UI を止めないよう、別スレッドでカメラから連続フレームを読む。
# =============================================================================

# --- 変数名の略語メモ ---
# cap … capture（キャプチャ＝カメラ映像の取り込み）の略。
# fps … frames per second（1秒あたりのコマ数）。間隔定数とセットで使う。

import threading  # 画面側と取り込み側で、休止時間を安全に受け渡すため

import cv2  # OpenCV。カメラ映像の取り込みに使うライブラリ
import numpy as np  # 仮カメラの色つき画像を作るための数値配列ライブラリ
from PySide6.QtCore import QThread, Signal  # 別スレッドとシグナル（＝通知）の仕組み

from utils.constants import (  # 取り込みの休止、サイズ、縦横比、仮カメラ番号
    CAPTURE_ASPECT_HEIGHT,
    CAPTURE_ASPECT_WIDTH,
    CAPTURE_FALLBACK_HEIGHT,
    CAPTURE_FALLBACK_WIDTH,
    CAPTURE_FRAME_HEIGHT,
    CAPTURE_FRAME_WIDTH,
    GRAB_INTERVAL_MS,
    MOCK_CAMERA_INDEX_LEFT,
    MOCK_CAMERA_INDEX_RIGHT,
)
from utils.image_utils import crop_center_to_aspect  # 16:9 以外のときは中央を残して切り出す


def frame_has_capture_aspect(bgr_frame) -> bool:
    """
    画像の縦横比が、保存したい 16:9 かどうかを返す。
    関数名の frame は「1枚」、capture は「取り込み」、aspect は「縦横比」。

    Args:
        bgr_frame: OpenCV が返した BGR 画像。shape は (高さ, 幅, 色)。

    Returns:
        bool: 16:9 に近ければ True。縦が 0 なら False。
    """
    # frame_height / frame_width … 実際に届いた画像の縦・横。頼んだサイズとは限らない。
    frame_height, frame_width = bgr_frame.shape[:2]
    if frame_height <= 0 or frame_width <= 0:
        return False

    # target_aspect … 欲しい横÷縦。16:9 なら約 1.778。
    target_aspect = CAPTURE_ASPECT_WIDTH / CAPTURE_ASPECT_HEIGHT
    # current_aspect … いまの画像の横÷縦。
    current_aspect = frame_width / frame_height
    # 0.02 は、2% 以内の差なら同じ 16:9 とみなす幅。4:3（約 1.33）はここから外れる。
    return abs(current_aspect - target_aspect) < 0.02


def request_frame_size(cap: cv2.VideoCapture, frame_width: int, frame_height: int) -> None:
    """
    カメラに、取り込みたい幅と高さを頼む。
    関数名の request は「頼む」、frame は「1枚」、size は「大きさ」。

    Args:
        cap (cv2.VideoCapture): 開いているカメラ。cap = capture（取り込み）の略。
        frame_width (int): 頼む幅（ピクセル）。
        frame_height (int): 頼む高さ（ピクセル）。

    Note:
        横を先、縦を後に指定する。カメラが非対応なら、別のサイズになることがある。
    """
    # set … VideoCapture のメソッド。取り込みの設定をカメラへ渡す。
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, frame_width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, frame_height)


class CameraWorker(QThread):
    """
    1台のカメラから連続でフレームを読む作業スレッド。
    クラス名の Worker（ワーカー）は「裏方で働く人」という意味。
    UI スレッドを止めないために、読み取りだけをここに隔離する。
    """

    # frame_ready … 「フレームの準備ができた」シグナル。
    # object 型で numpy 配列を渡し、UI 側で描画する。
    frame_ready = Signal(object)

    # error_occurred … 開けない・読めないときのエラーメッセージ用シグナル。
    error_occurred = Signal(str)

    def __init__(self, camera_index: int, parent=None) -> None:
        """
        Args:
            camera_index (int): 開くカメラの番号（0, 1, 2…）。
            parent: Qt の親オブジェクト。所有関係の管理用。省略可。
        """
        super().__init__(parent)

        # camera_index … このワーカーが担当するカメラ番号を保持する。
        self.camera_index = camera_index

        # _running … ループを続けるかどうかの旗（フラグ）。
        # 先頭の _ は「クラス外から直接いじらない」という慣習の印。
        self._running = False

        # _grab_interval_ms … 1枚読んだあとに休むミリ秒。
        # grab は「1枚つかむ」、interval は「間隔」、ms は millisecond（1000分の1秒）。
        # 画面の描き直し間隔とは別。長く休むと、表示が実物より遅れる。
        self._grab_interval_ms = GRAB_INTERVAL_MS

        # _interval_lock … 休止時間を、画面側とこのスレッドが同時に触らないための錠。
        # lock は「錠」。with で囲んだあいだだけ片方だけが中を触る。
        self._interval_lock = threading.Lock()

    def _is_mock_camera(self) -> bool:
        """
        このワーカーが仮カメラ（実機なし）担当かを返す。
        関数名の is は「〜かどうか」、mock は「本物の代わりの仮」。

        Returns:
            bool: 仮カメラ番号なら True。
        """
        return self.camera_index in (
            MOCK_CAMERA_INDEX_LEFT,
            MOCK_CAMERA_INDEX_RIGHT,
        )

    def _make_mock_frame(self, frame_tick: int) -> np.ndarray:
        """
        仮カメラ用の動く絵を1枚作る。
        関数名の make は「作る」、mock は「仮」、frame は「1コマ」。

        Args:
            frame_tick (int): 何枚目か。tick は「時計の刻み」。
                値が進むほど、縦の帯が右へ動いてライブっぽく見える。

        Returns:
            np.ndarray: FHD（1920×1080）の BGR 画像。左右で色を変える。

        Note:
            上下が分かるよう、横しま・上端／下端の目印・目盛りを入れる。
            単色だと、向きや位置の変化が分からないため。
        """
        # frame_height / frame_width … 仮映像の縦・横。実機確認用なので FHD で十分。
        frame_height = CAPTURE_FALLBACK_HEIGHT
        frame_width = CAPTURE_FALLBACK_WIDTH

        # stripe_a / stripe_b … 横しまの2色（BGR）。左は青寄り、右は緑寄り。
        # stripe は「しま模様」。交互に塗ると、上下を削った量が目で追える。
        if self.camera_index == MOCK_CAMERA_INDEX_LEFT:
            stripe_a = (170, 80, 30)
            stripe_b = (120, 50, 20)
            side_label = "MOCK LEFT"
        else:
            stripe_a = (30, 150, 80)
            stripe_b = (20, 100, 50)
            side_label = "MOCK RIGHT"

        # mock_frame … 仮の1枚。zeros で真っ黒のキャンバスを用意する。
        # zeros … NumPy の関数。指定サイズのゼロ配列を作る。
        mock_frame = np.zeros((frame_height, frame_width, 3), dtype=np.uint8)

        # stripe_height … 1本の横しまの厚さ（ピクセル）。
        stripe_height = 40
        # range … 組み込み関数。0 から高さ未満まで、しまの厚さごとに進む。
        for y in range(0, frame_height, stripe_height):
            # stripe_color … この帯の色。偶数番は A、奇数番は B。
            # // … 整数の割り算。何本目のしまかを求める。
            stripe_color = stripe_a if (y // stripe_height) % 2 == 0 else stripe_b
            # y_end … このしまの下端（画像の下端を超えない）。
            y_end = min(y + stripe_height, frame_height)
            mock_frame[y:y_end, :] = stripe_color

        # edge_bar_height … 上端／下端の目印バーの厚さ。削るとすぐ消えて分かる。
        edge_bar_height = 36
        # 上端は赤系、下端は黄系。プレビューで左右反転しても色で区別できる。
        mock_frame[0:edge_bar_height, :] = (40, 40, 220)
        mock_frame[frame_height - edge_bar_height : frame_height, :] = (40, 220, 220)

        # putText … OpenCV の関数。画像の上に文字を描く。
        # 文字は鏡反転で読みにくくなるので、色バーとあわせて「端」だと分かる印にする。
        cv2.putText(
            mock_frame,
            "TOP",
            (40, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            mock_frame,
            "BOTTOM",
            (40, frame_height - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (20, 20, 20),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            mock_frame,
            side_label,
            (40, frame_height // 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            2.0,
            (255, 255, 255),
            3,
            cv2.LINE_AA,
        )

        # tick_step … 縦方向の目盛り間隔（ピクセル）。tick は「目盛り」。
        tick_step = 100
        for y in range(0, frame_height, tick_step):
            # line … OpenCV の関数。細い横線を左端に引く。
            cv2.line(mock_frame, (0, y), (70, y), (255, 255, 255), 2)
            # 何ピクセル目かを数字で書く。上下の位置の目安になる。
            cv2.putText(
                mock_frame,
                str(y),
                (80, y + 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

        # band_width … 動く白い縦帯の幅（ピクセル）。band は「帯」。
        band_width = 80
        # band_x … 帯の左端。frame_tick で右へ進め、右端で折り返す。
        band_x = (frame_tick * 12) % max(1, frame_width - band_width)
        # 半透明っぽく見せるため、帯のところを明るくする（完全塗りつぶしではない）。
        # clip … NumPy の関数。0〜255 に収める。
        bright_band = np.clip(
            mock_frame[:, band_x : band_x + band_width].astype(np.int16) + 80,
            0,
            255,
        ).astype(np.uint8)
        mock_frame[:, band_x : band_x + band_width] = bright_band
        return mock_frame

    def _run_mock(self) -> None:
        """
        実カメラを開かず、仮の絵を連続で送り続ける。
        先頭の _ は、run() からだけ呼ぶ内部処理である印。
        """
        # frame_tick … 何枚目を送ったか。帯の位置を進めるカウンタ。
        frame_tick = 0
        while self._running:
            # mock_frame … この刻み用に新しく作った仮画像。
            mock_frame = self._make_mock_frame(frame_tick)
            # emit … Signal のメソッド。UI 側へ1枚渡す。
            self.frame_ready.emit(mock_frame)
            frame_tick += 1
            # msleep … ミリ秒スリープ。実カメラ側と同じ休止の仕組みを使う。
            self.msleep(self._current_grab_interval_ms())
        self._running = False

    def run(self) -> None:
        """
        スレッド開始時に自動で呼ばれる本体処理。
        カメラを開き、読めるあいだフレームをシグナルで送り続ける。
        仮カメラ番号なら、実機を開かず動く絵を送り続ける。
        """
        self._running = True

        # 仮カメラなら VideoCapture を使わず、色つきの動く絵だけ送る。
        if self._is_mock_camera():
            self._run_mock()
            return

        # cap … このワーカー専用の VideoCapture ハンドル。
        cap = cv2.VideoCapture(self.camera_index, cv2.CAP_DSHOW)

        if not cap.isOpened():
            self.error_occurred.emit(f"カメラ {self.camera_index} を開けませんでした。")
            self._running = False
            return

        # 高解像度は、非圧縮のままでは USB の転送量を超えやすい。
        # MJPG（Motion JPEG）を先に頼むと、4K を出せるカメラが多い。
        # fourcc … four character code。映像形式を 4 文字で表す記号。
        # VideoWriter_fourcc … OpenCV の関数。4 文字をカメラへ渡す数値にする。
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        # まず 4K を頼む。16:9 の画像が来なければ、FHD に戻して四角の形を保つ。
        request_frame_size(cap, CAPTURE_FRAME_WIDTH, CAPTURE_FRAME_HEIGHT)
        # probe_ok / probe_frame … 実際の縦横を見るための最初の1枚。probe は「探る」。
        probe_ok, probe_frame = cap.read()
        if probe_ok and probe_frame is not None and not frame_has_capture_aspect(probe_frame):
            request_frame_size(cap, CAPTURE_FALLBACK_WIDTH, CAPTURE_FALLBACK_HEIGHT)

        while self._running:
            # ret … 読み取り成功フラグ。frame … 取得できた BGR 画像。
            # 【慣習】OpenCV の read() は (成功フラグ, 画像) のタプルを返す。
            ret, frame = cap.read()

            if not ret or frame is None:
                self.error_occurred.emit(
                    f"カメラ {self.camera_index} から映像を読めませんでした。"
                )
                break

            # ratio_frame … 16:9 に揃えたフレーム。すでに 16:9 なら frame と同じ配列。
            # 引き伸ばさず、余った辺だけを中央基準で削る。
            ratio_frame = crop_center_to_aspect(
                frame,
                CAPTURE_ASPECT_WIDTH,
                CAPTURE_ASPECT_HEIGHT,
            )
            # UI 側へ最新フレームを渡す（コピーしてメモリ共有の事故を防ぐ）。
            # 切り出し済みなら、その配列はもう連続コピーなので、もう一度コピーしない。
            if ratio_frame is frame:
                self.frame_ready.emit(frame.copy())
            else:
                self.frame_ready.emit(ratio_frame)

            # おおよそ grab 間隔に近い時間だけ休む。
            # msleep … ミリ秒スリープ。UI スレッドではなくこのワーカー側で待つ。
            # 読む時間は休止に含まれないので、実際の枚数はこの間隔より少し少ない。
            self.msleep(self._current_grab_interval_ms())

        # ループを抜けたら必ずカメラを解放する（他アプリが使えるように）。
        cap.release()
        self._running = False

    def set_grab_interval_ms(self, interval_ms: int) -> None:
        """
        1枚読んだあとに休む時間を変える。
        関数名の set は「設定する」、grab は「1枚つかむ」、interval は「間隔」。

        Args:
            interval_ms (int): 休むミリ秒。ms = millisecond（1000分の1秒）。
                1未満は1にする。0だと休みがなく、CPUを占有し続けるため。

        Note:
            取り込みループの途中から呼ばれても、次の休止から反映される。
        """
        # safe_interval_ms … 0以下を防いだ休止時間。safe は「安全な範囲に揃えた」。
        safe_interval_ms = max(1, int(interval_ms))
        with self._interval_lock:
            self._grab_interval_ms = safe_interval_ms

    def _current_grab_interval_ms(self) -> int:
        """
        いま設定されている休止ミリ秒を返す。
        先頭の _ は、クラスの外から直接呼ばない印。

        Returns:
            int: 次の msleep に渡すミリ秒。
        """
        with self._interval_lock:
            return self._grab_interval_ms

    def stop(self) -> None:
        """
        外側からループを止め、スレッド終了を待つ。
        関数名 stop は「停止する」そのままの意図。
        """
        self._running = False
        # wait … スレッドが本当に終わるまで待つ（タイムアウト 2000ms）。
        self.wait(2000)
