# =============================================================================
# main.py — USBカメラ2台の撮影画面
# =============================================================================
# 【このファイルの役割】
# 左右のライブ映像を見ながら、静止画または連射で保存する。
# 起動と同時にライブ表示を開始する。
# いまは撮影だけにする（スキャン・オーバーラップ・スティッチングテストは出さない）。
#
# 【フォルダ構成】
# utils/ … カメラ検出、ライブ取り込み、保存。画面の見た目は Qt の標準のまま。
#
# 【実行方法】
# python main.py
# =============================================================================

# --- 変数名の略語メモ ---
# ui  … user interface（ユーザーが触る画面まわり）。
# bgr … Blue / Green / Red。OpenCV がカメラから返す色の並び。

# 映像の下にある操作（撮影ボタン、ラジオ、説明文）の文字倍率。
# 1.4 は標準の 140%。下に空きがあるので、そこだけ大きくする。
# 【慣習ではない】この画面用の倍率。1.2 や 1.5 でもよい。
BOTTOM_CONTROL_FONT_SCALE = 1.4

# 左右入れ替えボタンの矢印（⇄）の文字倍率。記号が細いので、下段より大きくする。
# 2.0 は標準の 200%。
# 【慣習ではない】このボタン用の倍率。1.6 や 2.4 でもよい。
SWAP_ARROW_FONT_SCALE = 2.0

# 連射停止のとき、標準ボタンの面に載せる赤（#d64545）。形は変えない。
# 【慣習ではない】停止を目立たせるためのこのアプリ用の色。
# 並びは Red, Green, Blue。各 0〜255。
BURST_STOP_RED = (214, 69, 69)

# 連射停止中であることをボタンに書く印。Qt 標準のプロパティ名ではない。
# 【慣習ではない】このファイルの描画スタイルだけが見る名前。
BURST_STOP_PROPERTY = "burst_stop"

# カメラが割り当てられていないパネルの見出しとプレビューに出す文字。
# 【慣習ではない】この画面用の文言。
NO_CAMERA_TEXT = "未接続"

import time  # プレビュー描画を間引くための単調時計
from collections.abc import Callable  # 関数を引数として渡すときの型ヒント用
from pathlib import Path  # 連射保存フォルダのパス型に使う標準ライブラリ

import numpy as np  # 数値配列（＝画像データ）を扱うためのライブラリ
from PySide6.QtCore import QRect, QSize, Qt, QTimer, Slot  # 矩形・大きさ・整列定数・タイマー
from PySide6.QtGui import QFont, QImage, QPainter, QPixmap  # 文字・画像・描画
from PySide6.QtWidgets import (  # ウィンドウやボタンなどのUI部品
    QApplication,
    QButtonGroup,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProxyStyle,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
    QWidget,
)

from utils.burst_saver import BurstPairSession  # 左右セットの連射保存
from utils.camera_worker import CameraWorker  # ライブ取り込み用の作業スレッド
from utils.capture import (  # 保存先フォルダ・ファイル保存
    make_session_dir,
    save_shot_image,
)
from utils.camera_list import list_usb_cameras  # USB実カメラ一覧を取る関数
from utils.constants import (  # 連射 FPS、プレビュー間隔、16:9、モード別フォルダ名、仮カメラ、上下トリム
    BURST_DIR_NAME,
    CAPTURE_ASPECT_HEIGHT,
    CAPTURE_ASPECT_WIDTH,
    DEFAULT_BURST_FPS,
    DEFAULT_TRIM_BOTTOM_PX,
    DEFAULT_TRIM_TOP_PX,
    MAX_BURST_FPS,
    MAX_VERTICAL_TRIM_PX,
    MIN_BURST_FPS,
    GRAB_INTERVAL_MS,
    MOCK_CAMERA_INDEX_LEFT,
    MOCK_CAMERA_INDEX_RIGHT,
    MOCK_CAMERA_NAME_LEFT,
    MOCK_CAMERA_NAME_RIGHT,
    PREVIEW_INTERVAL_MS,
    SINGLE_DIR_NAME,
    USE_MOCK_CAMERAS,
)
from utils.image_utils import (  # 画像表示用の変換・左右反転・縮小・上下トリム
    bgr_to_qpixmap,
    crop_center_to_aspect,
    crop_top_bottom,
    draw_guidelines,
    edge_margin_for_width,
    flip_horizontal,
    make_placeholder_bgr,
    resize_bgr_to_fit,
    set_label_pixmap_fitted,
)
from utils.models import UsbCameraInfo  # USBカメラ1台分の情報箱
from launcher.update_info import (  # bat 更新の結果メモを読んでポップアップにする
    clear_update_notes,
    format_update_popup_text,
    load_update_notes,
)


def _recolor_button_face_red(face_image: QImage) -> QImage:
    """
    標準ボタンを描いた画像の色だけを赤に寄せる。
    透明な角（＝ボタンの形）と、影やハイライトの明るさの差は残す。
    関数名の recolor は「色を塗り替える」、face は「ボタンの面」。

    Args:
        face_image (QImage): 標準スタイルで描いたボタンの面。

    Returns:
        QImage: 形はそのまま、面が赤い画像。
    """
    # straight_image … 色に透明度を掛けていない画像。
    # 掛け済み（premultiplied）のままだと、赤の計算が透明度と混ざる。
    straight_image = face_image.convertToFormat(QImage.Format.Format_ARGB32)

    # pixel_width / pixel_height … 実画素の幅と高さ。
    # 高DPI（＝画面が細かい）だと、見た目のサイズより画素数が多くなる。
    pixel_width = straight_image.width()
    pixel_height = straight_image.height()
    if pixel_width <= 0 or pixel_height <= 0:
        return straight_image

    # row_stride … 1行あたりのバイト数。幅×4 より大きいことがある（端の詰め物）。
    row_stride = straight_image.bytesPerLine()
    # raw_bytes … 画像メモリを numpy の配列として見たもの。中身を書くと画像も変わる。
    raw_bytes = np.frombuffer(straight_image.bits(), dtype=np.uint8)
    # pixel_rows … 行ごとのバイト列。
    pixel_rows = raw_bytes.reshape((pixel_height, row_stride))
    # bgra_pixels … 1画素が Blue, Green, Red, Alpha の4バイト。
    # Qt の ARGB32 は、このパソコン（リトルエンディアン）ではメモリ上この順になる。
    bgra_pixels = np.array(pixel_rows[:, : pixel_width * 4]).reshape(
        (pixel_height, pixel_width, 4)
    )

    # channel_b / channel_g / channel_r / channel_a … 青・緑・赤・透明度。
    channel_b = bgra_pixels[:, :, 0].astype(np.float32)
    channel_g = bgra_pixels[:, :, 1].astype(np.float32)
    channel_r = bgra_pixels[:, :, 2].astype(np.float32)
    channel_a = bgra_pixels[:, :, 3]

    # lightness … 明るさ。(いちばん明るい成分 + いちばん暗い成分) / 2。
    # QColor.lightness と同じ考え方。影とハイライトを残すために使う。
    channel_max = np.maximum(np.maximum(channel_r, channel_g), channel_b)
    channel_min = np.minimum(np.minimum(channel_r, channel_g), channel_b)
    lightness = (channel_max + channel_min) * 0.5

    # face_mask … ボタンの面とみなす画素。
    # Windows の標準ボタンは面自体が半透明（alpha が 255 より小さい）ことがある。
    # 255 付近だけを見ると面が 0 枚になり、色を変えずに戻ってしまう。
    # 角のごく薄いアンチエイリアス（＝境界のぼかし）は、面の明るさには数えない。
    # mask は「該当する場所だけ True の型紙」。
    face_mask = channel_a >= 80
    if not np.any(face_mask):
        # visible_mask … 少しでも色がある画素。面の判定が空だったときの予備。
        face_mask = channel_a > 0
    if not np.any(face_mask):
        return straight_image

    # face_lightness … ボタン面の代表的な明るさ。面の画素の中央値。
    # median は numpy の関数で、真ん中の値。広い面の明るさに寄りやすい。
    face_lightness = float(np.median(lightness[face_mask]))
    if face_lightness < 1.0:
        face_lightness = 1.0

    # shade … 面の明るさを 1.0 とした比。影は 1 未満、ハイライトは 1 より大きい。
    shade = lightness / face_lightness
    # target_r / target_g / target_b … 面がちょうど標準の明るさのときに載せる赤。
    target_r, target_g, target_b = BURST_STOP_RED
    # clip … numpy の関数。0〜255 の範囲に収める。
    bgra_pixels[:, :, 2] = np.clip(target_r * shade, 0, 255).astype(np.uint8)
    bgra_pixels[:, :, 1] = np.clip(target_g * shade, 0, 255).astype(np.uint8)
    bgra_pixels[:, :, 0] = np.clip(target_b * shade, 0, 255).astype(np.uint8)

    # スライスはコピーなので、書き戻さないと画像は赤くならない。
    pixel_rows[:, : pixel_width * 4] = bgra_pixels.reshape((pixel_height, pixel_width * 4))
    return straight_image


class BurstStopTintStyle(QProxyStyle):
    """
    連射停止のときだけ、標準ボタンの形を保ったまま面を赤くする描画スタイル。
    Tint は「色をかぶせる」。Proxy は「代わりに受け取って、必要なら本家に渡す」スタイル。

    Note:
        スタイルシートで背景色を指定すると、Windows の丸いボタンを捨てて四角に描き直す。
        ここでは標準のボタンを一度描き、色だけ赤に替える。
    """

    def __init__(self) -> None:
        """
        アプリの標準スタイルを土台にする。
        引数なしの QProxyStyle は、土台の所有権を奪わない。
        """
        super().__init__()

    def drawControl(self, element, option, painter, widget=None) -> None:
        """
        ボタンの描画を受け取って、連射停止中なら赤くしてから描く。
        関数名の draw は「描く」、control は「ボタンなどの部品」。

        Args:
            element: 何を描くかの種類（ボタン全体、枠、文字など）。
            option: 位置・状態（押している、マウスが上にある、など）。
            painter (QPainter): 実際に線や面を描く係。
            widget: 描画対象の部品。撮影ボタン以外は None のこともある。
        """
        # burst_stop … このボタンが「連射停止」表示のとき True。
        burst_stop = (
            element == QStyle.ControlElement.CE_PushButton
            and widget is not None
            and bool(widget.property(BURST_STOP_PROPERTY))
        )
        if not burst_stop:
            # 通常時は標準スタイルにそのまま描かせる。
            super().drawControl(element, option, painter, widget)
            return

        self._draw_native_shape_in_red(option, painter, widget)

    def _draw_native_shape_in_red(self, option, painter, widget) -> None:
        """
        標準のボタン形を描き、面だけ赤くしてから文字を重ねる。
        native は「OS／Qt 標準の」、shape は「形」。

        Args:
            option: ボタンの位置と状態。
            painter (QPainter): 画面へ描く係。
            widget: 撮影ボタン。
        """
        # button_rect … ボタンが占める矩形（＝四角い範囲）。角の丸みはこの中に描かれる。
        button_rect = option.rect
        if button_rect.width() <= 0 or button_rect.height() <= 0:
            return

        # paint_device … 描き先（画面や画像）。devicePixelRatio を知るために使う。
        paint_device = painter.device()
        # pixel_ratio … 1論理ピクセルが何実画素か。通常ディスプレイは 1、高DPIは 1.25 など。
        pixel_ratio = paint_device.devicePixelRatioF() if paint_device is not None else 1.0

        # face_image … 標準ボタンの面だけを一旦描く透明な画像。
        face_image = QImage(
            max(1, int(round(button_rect.width() * pixel_ratio))),
            max(1, int(round(button_rect.height() * pixel_ratio))),
            QImage.Format.Format_ARGB32_Premultiplied,
        )
        # setDevicePixelRatio … 画像の実画素と、ボタンの見た目サイズを対応させるメソッド。
        face_image.setDevicePixelRatio(pixel_ratio)
        # fill … 最初は完全に透明。角の外側は透明のまま残す。
        face_image.fill(Qt.GlobalColor.transparent)

        # local_option … 画像の左上を (0, 0) にしたボタン情報。元の option は画面上の位置。
        local_option = QStyleOptionButton(option)
        local_option.rect = QRect(0, 0, button_rect.width(), button_rect.height())

        # face_painter … face_image にだけ描く係。
        face_painter = QPainter(face_image)
        # baseStyle() … 土台の標準スタイル。メソッド。
        # CE_PushButtonBevel … ボタンの面（文字を含まない形）。
        self.baseStyle().drawControl(
            QStyle.ControlElement.CE_PushButtonBevel,
            local_option,
            face_painter,
            widget,
        )
        # end … 描き終えないと、次の色替えで画像を安全に読めない。
        face_painter.end()

        # red_face … 形は同じで、面だけ赤い画像。
        red_face = _recolor_button_face_red(face_image)
        # drawImage … 赤い面を、元のボタン位置へ描くメソッド。
        painter.drawImage(button_rect.topLeft(), red_face)

        # CE_PushButtonLabel … ボタンの文字。色は標準のまま（面だけ赤くする）。
        self.baseStyle().drawControl(
            QStyle.ControlElement.CE_PushButtonLabel,
            option,
            painter,
            widget,
        )


class RatioPreviewHost(QWidget):
    """
    プレビュー映像を置く土台。枠の縦横を 16:9 に保つ。
    Ratio は「比」、Preview は「確認用表示」、Host は「入れ物」。
    画面の余り高さに合わせて枠を伸ばすと、映像が 4:3 のように縦長に見える。
    """

    def __init__(self, parent=None) -> None:
        """
        Args:
            parent: Qt の親ウィジェット。省略可。
        """
        super().__init__(parent)
        # aspect_policy … 幅は余白いっぱいに広げ、高さは 16:9 から求める、という方針。
        # policy は「方針」。heightForWidth は「幅から高さを決める」。
        aspect_policy = QSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        aspect_policy.setHeightForWidth(True)
        self.setSizePolicy(aspect_policy)
        # 320 は小さすぎない下限の幅。高さは heightForWidth が 16:9 で決める。
        self.setMinimumWidth(320)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 — Qt のメソッド名に合わせる
        """
        幅が決まったら、高さを自分で計算すると Qt に伝える。

        Returns:
            bool: 常に True。この土台は 16:9 なので、高さは幅から決まる。
        """
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 — Qt のメソッド名に合わせる
        """
        渡された幅に対する、16:9 の高さを返す。

        Args:
            width (int): レイアウトが割り当てた幅（ピクセル）。

        Returns:
            int: 幅 × 9 / 16。最低 1。
        """
        # aspect_height … 16:9 のときの高さ。横 16 に対して縦 9。
        aspect_height = int(round(width * CAPTURE_ASPECT_HEIGHT / CAPTURE_ASPECT_WIDTH))
        return max(1, aspect_height)

    def sizeHint(self) -> QSize:  # noqa: N802 — Qt のメソッド名に合わせる
        """
        レイアウトが最初に参照する、希望の大きさ。

        Returns:
            QSize: 幅 640、高さはその 16:9。
        """
        # hint_width … 希望幅。640 は画面半分に置きやすい目安。個数ではない。
        hint_width = 640
        return QSize(hint_width, self.heightForWidth(hint_width))


class CameraPanel(QWidget):
    """
    1台分のカメラ名表示とプレビューをまとめたパネル。
    Panel（パネル）は「画面上のひとまとまりの区画」という意味。
    カメラ選択コンボは持たず、割り当てられた1台だけを表示する。
    """

    def __init__(
        self,
        side_title: str,
        camera_info: UsbCameraInfo | None,
        parent=None,
    ) -> None:
        """
        Args:
            side_title (str): 「左」「右」など、画面上の位置を示す見出し。
                side は「側」、title は「題名」。
            camera_info (UsbCameraInfo | None): このパネルに割り当てるUSBカメラ情報。
                カメラが見つからなかった側は None（＝未接続）。
            parent: Qt の親ウィジェット。省略可。
        """
        super().__init__(parent)

        # side_title … 「左」「右」などの位置ラベル文を保持する。
        self.side_title = side_title
        # camera_info … いまこのパネルが担当するカメラ（入れ替えで変わる）。未接続なら None。
        self.camera_info = camera_info

        # title_label … 「左: 4K USB Camera #1」のような見出し。
        self.title_label = QLabel(self._build_title_text())
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # preview_label … 映像を貼り付けるラベル（枠サイズ＝映像サイズ）。
        # レイアウトに引き伸ばされると 4:3 に見えるので、大きさは画像側で固定する。
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setScaledContents(False)
        self.preview_label.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Fixed,
        )
        self.preview_label.setText("停止中")

        # preview_host … 16:9 を保つ土台。映像ラベルは中央に置く。
        # host は「ホスト＝入れ物」。
        self.preview_host = RatioPreviewHost()
        # host_layout … ホスト内でプレビューを中央寄せする縦レイアウト。
        host_layout = QVBoxLayout(self.preview_host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.addWidget(
            self.preview_label,
            alignment=Qt.AlignmentFlag.AlignCenter,
        )

        # layout … このパネル内の縦並びレイアウト（見出し＋プレビュー土台）。
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        layout.addWidget(self.title_label)
        layout.addWidget(self.preview_host, stretch=1)

        # worker … このパネル専用の CameraWorker。起動前は None。
        self.worker: CameraWorker | None = None

        # guidelines_visible … 端から 45 ピクセルの枠と、内側 4 等分のガイドラインを重ねるか。visible＝見える。
        # 起動時は表示 ON。チェックボックスで切り替えられる。
        self.guidelines_visible = True

        # trim_top_px / trim_bottom_px … 16:9 のあとに、上端・下端からさらに削る量（ピクセル）。
        # trim は「切りそろえる」。左右は削らない。プレビューと保存の両方に使う。
        self.trim_top_px = DEFAULT_TRIM_TOP_PX
        self.trim_bottom_px = DEFAULT_TRIM_BOTTOM_PX

        # last_bgr_frame … 16:9 まで揃えた直近フレーム（上下トリム前）。
        # スライダー変更時に、同じコマをトリムし直して再描画するために保持する。
        self.last_bgr_frame: np.ndarray | None = None

        # last_apply_mirror … 直近表示で左右反転したか。オーバーラップ結果（文字あり）は False。
        # apply は「適用する」、mirror は「鏡写し」。
        self.last_apply_mirror = True

        # frame_hook … 毎フレーム呼ばれる差し込み処理（連射保存用）。
        # hook は「フック＝引っかけて差し込む」。未設定時は None。
        self.frame_hook: Callable[[np.ndarray], None] | None = None

        # show_placeholder … True のあいだは「撮影中」などの文字を優先し、残った映像で上書きしない。
        # placeholder は「仮の表示」。
        self.show_placeholder = False

        # _last_preview_at … 前回プレビューを描いた時刻（秒）。先頭の _ は内部用の印。
        # 連射でカメラが速くなっても、画面の描き直しは PREVIEW_INTERVAL_MS までに抑える。
        # 0.0 は「まだ1度も描いていない」。
        self._last_preview_at = 0.0

        # _pending_frame … まだ描いていない、いちばん新しいフレーム。古いものは上書きして捨てる。
        # 4K を届いた順に全部描くと、描き終わる前に次が溜まり、見ている映像が遅れる。
        self._pending_frame = None
        # _preview_post_queued … 描画の予約がすでに待っているか。queued は「予約済み」。
        self._preview_post_queued = False

    def _build_title_text(self) -> str:
        """
        見出し用の文字列を組み立てる。
        例: 「左: 4K USB Camera #1」、未接続なら「左: 未接続」

        Returns:
            str: パネル上部に出す見出し文。
        """
        # camera_name … このクラスのメソッド。未接続なら NO_CAMERA_TEXT を返す。
        return f"{self.side_title}: {self.camera_name()}"

    def assign_camera(self, camera_info: UsbCameraInfo | None) -> None:
        """
        このパネルに割り当てるカメラを差し替える。
        関数名の assign は「割り当てる」という意味。

        Args:
            camera_info (UsbCameraInfo | None): 新しく担当させるカメラ情報。
                未接続の側と入れ替えたときは None。
        """
        self.camera_info = camera_info
        self.title_label.setText(self._build_title_text())

    def has_camera(self) -> bool:
        """
        このパネルにカメラが割り当てられているかを返す。
        関数名の has は「持っている」。

        Returns:
            bool: カメラありなら True、未接続（None）なら False。
        """
        return self.camera_info is not None

    def uses_mirror_preview(self) -> bool:
        """
        プレビューと保存で左右反転（鏡目線）するかを返す。
        関数名の uses は「使う」、mirror preview は「鏡のような確認表示」。

        Returns:
            bool: 実カメラなら True。仮カメラ（モック）なら False。

        Note:
            仮カメラには TOP／BOTTOM や目盛りを焼き込んでいる。
            反転すると文字と目盛りが鏡文字になり、トリム確認の邪魔になる。
        """
        if not self.has_camera():
            return False
        return self.camera_info.index not in (
            MOCK_CAMERA_INDEX_LEFT,
            MOCK_CAMERA_INDEX_RIGHT,
        )

    def camera_index(self) -> int:
        """
        このパネルに割り当てられたカメラ番号を返す。

        Returns:
            int: OpenCV で開くカメラ番号。

        Note:
            未接続（camera_info が None）のときに呼ぶとエラーになる。
            先に has_camera() で確かめてから呼ぶ。
        """
        return self.camera_info.index

    def camera_name(self) -> str:
        """
        このパネルに割り当てられたカメラ名を返す。

        Returns:
            str: 表示用のカメラ名。未接続なら NO_CAMERA_TEXT（"未接続"）。
        """
        if not self.has_camera():
            return NO_CAMERA_TEXT
        return self.camera_info.name

    def set_guidelines_visible(self, visible: bool) -> None:
        """
        ガイドラインの表示／非表示を切り替える。
        関数名の set は「設定する」、visible は「見えるかどうか」。

        Args:
            visible (bool): True なら表示、False なら非表示。
        """
        self.guidelines_visible = visible
        # いま持っている最新フレームがあれば、すぐに反映し直す。
        if self.last_bgr_frame is not None:
            self.update_frame(
                self.last_bgr_frame,
                apply_mirror=self.last_apply_mirror,
                force_preview=True,
            )

    def set_vertical_trim(self, top_px: int, bottom_px: int) -> None:
        """
        上下トリム量を更新し、最新フレームがあればプレビューへすぐ反映する。
        関数名の set は「設定する」、vertical は「縦方向」、trim は「切りそろえる」。

        Args:
            top_px (int): 上から削るピクセル数。px = pixel。
            bottom_px (int): 下から削るピクセル数。
        """
        self.trim_top_px = max(0, int(top_px))
        self.trim_bottom_px = max(0, int(bottom_px))
        if self.last_bgr_frame is not None:
            self.update_frame(
                self.last_bgr_frame,
                apply_mirror=self.last_apply_mirror,
                force_preview=True,
            )

    def get_trimmed_frame(self) -> np.ndarray | None:
        """
        16:9 のあとに上下トリムをかけた、保存用の最新フレームを返す。
        関数名の get は「取得する」、trimmed は「切りそろした」、frame は「1コマ」。

        Returns:
            np.ndarray | None: トリム後の BGR 画像。まだ1枚も無いときは None。

        Note:
            last_bgr_frame 自体はトリム前のまま残す。
            スライダーを戻したときに、同じコマからやり直せるようにするため。
        """
        if self.last_bgr_frame is None:
            return None
        # crop_top_bottom … utils/image_utils.py の自作関数。上下だけ削る。
        return crop_top_bottom(
            self.last_bgr_frame,
            self.trim_top_px,
            self.trim_bottom_px,
        )

    @Slot(object)
    @Slot(object)
    def _enqueue_preview_frame(self, bgr_frame: object) -> None:
        """
        届いたフレームは最新1枚だけ残し、描画は1回だけ予約する。
        先頭の _ は、カメラ受信だけが使う内部処理である印。
        enqueue は「待ち行列に入れる」。ここでは溜めず、新しいもので上書きする。

        Args:
            bgr_frame (object): ワーカーが渡した BGR 画像。
        """
        # 描画が遅れているあいだに次が来ても、古い絵は捨てて最新だけ残す。
        self._pending_frame = bgr_frame
        if self._preview_post_queued:
            return
        self._preview_post_queued = True
        # singleShot(0) … いま届いている分を先に受け取ってから、1回だけ描く。
        QTimer.singleShot(0, self._present_pending_frame)

    @Slot()
    def _present_pending_frame(self) -> None:
        """
        予約してあった最新フレームを1枚だけ画面に出す。
        present は「出す」、pending は「まだ出していない」。
        """
        # newest_frame … 描き始める瞬間の最新。これより前のフレームはもう持っていない。
        newest_frame = self._pending_frame
        self._pending_frame = None
        self._preview_post_queued = False
        if newest_frame is not None:
            self.update_frame(newest_frame)
        # 描いているあいだに新しいフレームが来ていたら、もう1回だけ予約する。
        if self._pending_frame is not None and not self._preview_post_queued:
            self._preview_post_queued = True
            QTimer.singleShot(0, self._present_pending_frame)

    def update_frame(
        self,
        bgr_frame: object,
        apply_mirror: bool = True,
        force_preview: bool = False,
    ) -> None:
        """
        ワーカーから届いたフレームをプレビューに反映する。

        Args:
            bgr_frame (object): numpy の BGR 画像。Signal(object) 経由のため object。
            apply_mirror (bool): True なら左右反転して表示する。
                オーバーラップ結果のように画像内に文字がある場合は False にする
                （反転すると文字が鏡写しになって読めなくなるため）。
                apply は「適用する」、mirror は「鏡写し」。
            force_preview (bool): True なら間隔を待たず、すぐ画面を描き直す。
                force は「強制する」。ガイドライン切替やサイズ変更で使う。
        """
        # typed_frame … 型チェック用に受け直した BGR フレーム。
        typed_frame = bgr_frame
        if not isinstance(typed_frame, np.ndarray):
            return

        # カメラが 4:3 などで返しても、表示と保存は中央を残した 16:9 にする。
        # crop_center_to_aspect … 自作関数。引き伸ばさず、余った辺だけ削る。
        typed_frame = crop_center_to_aspect(typed_frame)

        # 文言表示中に遅れて届いたフレームでは、文字を消さない。
        if self.show_placeholder:
            return

        # 連射保存など、表示以外の処理を差し込めるようにする。
        if self.frame_hook is not None:
            self.frame_hook(typed_frame)

        # effective_mirror … 実際に左右反転するか。仮カメラは目盛りが読めるよう False。
        # uses_mirror_preview … このクラスのメソッド。
        effective_mirror = apply_mirror and self.uses_mirror_preview()

        # 切替用に、ガイドラインなしの元画像と、反転したかを覚えておく。
        # 画面を間引いても、連射が読む最新フレームは毎回更新する。
        # ここは上下トリム前。トリムは表示と get_trimmed_frame 側でかける。
        self.last_bgr_frame = typed_frame
        self.last_apply_mirror = effective_mirror

        # now_sec … いまの単調時計（秒）。monotonic は、時刻合わせで巻き戻らない時計。
        now_sec = time.monotonic()
        # preview_elapsed_ms … 前回画面を描いてからの経過ミリ秒。elapsed は「経過した」。
        preview_elapsed_ms = (now_sec - self._last_preview_at) * 1000.0
        # 連射で取り込みが速くなっても、プレビュー描画は約15fpsまでに抑える。
        if (
            not force_preview
            and self._last_preview_at > 0.0
            and preview_elapsed_ms < PREVIEW_INTERVAL_MS
        ):
            return
        self._last_preview_at = now_sec

        # trimmed_frame … 上・下を削った表示／保存と同じ切り出し結果。
        # crop_top_bottom … 自作関数。左右は触らず上下だけ削る。
        trimmed_frame = crop_top_bottom(
            typed_frame,
            self.trim_top_px,
            self.trim_bottom_px,
        )

        # host_size … プレビューを置ける領域。4K のまま線や色変換をすると画面が重くなる。
        host_size = self.preview_host.size()
        # fit_width … 縮小先の幅。まだレイアウト前で 0 のときは最小幅を使う。
        fit_width = max(host_size.width(), self.preview_host.minimumWidth(), 1)
        # fit_height … 幅から求めた 16:9 の高さ。土台が縦に余っていても、ここより高くしない。
        fit_height = max(
            1,
            int(round(fit_width * CAPTURE_ASPECT_HEIGHT / CAPTURE_ASPECT_WIDTH)),
        )
        # preview_source … 表示枠に収めた小さい画像。保存用のフルサイズは get_trimmed_frame 側。
        preview_source = resize_bgr_to_fit(
            trimmed_frame,
            fit_width,
            fit_height,
            fast_preview=True,
        )
        if effective_mirror:
            # flip_horizontal … 自作関数。実カメラのプレビューを鏡目線にする。
            preview_source = flip_horizontal(preview_source)

        # display_frame … 実際に画面へ出す画像（ガイドライン有無で分岐）。
        if self.guidelines_visible:
            # source_width … 縮小前の幅。余白 45 ピクセルを、この幅との比で縮める。
            # トリム後の幅を基準にする（左右は削っていないので typed_frame と同じ）。
            source_width = int(trimmed_frame.shape[1])
            preview_width = int(preview_source.shape[1])
            display_frame = draw_guidelines(
                preview_source,
                margin_px=edge_margin_for_width(source_width, preview_width),
            )
        else:
            display_frame = preview_source

        # pixmap … Qt が表示できる形式に変換した画像。
        pixmap = bgr_to_qpixmap(display_frame)

        # 文言用に大きくした文字サイズを、映像表示の前に戻す。
        self.preview_label.setFont(self.font())

        # 16:9 の枠へ収める。土台が縦に余っていても、ラベルを 4:3 にはしない。
        set_label_pixmap_fitted(
            self.preview_label,
            pixmap,
            QSize(fit_width, fit_height),
        )

    def resizeEvent(self, event) -> None:  # noqa: N802 — Qt のメソッド名に合わせる
        """
        パネルサイズが変わったとき、最新フレームを枠に合わせて描き直す。
        resizeEvent は Qt の「大きさ変更時」フック（＝差し込みポイント）。
        """
        super().resizeEvent(event)
        # 文言表示中は、サイズ変更で直前の映像を描き直さない。
        if self.show_placeholder:
            return
        if self.last_bgr_frame is not None:
            self.update_frame(
                self.last_bgr_frame,
                apply_mirror=self.last_apply_mirror,
                force_preview=True,
            )

    @Slot(str)
    def show_error(self, message: str) -> None:
        """
        エラー内容をプレースホルダ画像に出す。

        Args:
            message (str): ユーザー向けの短いエラー文。
        """
        # placeholder … エラー説明を描いた仮画像（文字があるので左右反転しない）。
        placeholder = make_placeholder_bgr(message)
        self.update_frame(placeholder, apply_mirror=False, force_preview=True)

    def start_capture(self) -> bool:
        """
        割り当て済みカメラで取り込みを開始する。

        Returns:
            bool: 開始できたかどうか。未接続なら False。
        """
        self.stop_capture()

        # 未接続の側は取り込みを始めず、プレビューに「未接続」と出したままにする。
        # show_preview_message … このクラスのメソッド。映像の代わりに文字を出す。
        if not self.has_camera():
            self.show_preview_message(NO_CAMERA_TEXT)
            return False

        # ライブ再開なので、停止時の文言表示はここで解除する。
        self.show_placeholder = False

        # worker … このパネル用の新規ワーカー。index を渡して生成する。
        self.worker = CameraWorker(self.camera_index())
        self.worker.frame_ready.connect(self._enqueue_preview_frame)
        self.worker.error_occurred.connect(self.show_error)
        self.worker.start()
        return True

    def show_still_frame(
        self,
        bgr_frame: np.ndarray,
        apply_mirror: bool = True,
    ) -> None:
        """
        ライブではなく、撮影した静止画1枚をプレビューに表示する。
        関数名の still は「静止した」、frame は「1コマ」という意味。

        Args:
            bgr_frame (np.ndarray): 表示する BGR 画像。
            apply_mirror (bool): True なら左右反転して表示。
                画像内に文字があるオーバーラップ結果では False を渡す。
        """
        self.show_placeholder = False
        self.update_frame(
            bgr_frame,
            apply_mirror=apply_mirror,
            force_preview=True,
        )

    def show_preview_message(self, placeholder_text: str) -> None:
        """
        プレビューの映像を消し、代わりに短い文言を左右で見える大きさに出す。
        関数名の show は「見せる」、preview は「確認用表示」、message は「文言」。

        Args:
            placeholder_text (str): 映像の代わりに出す文字。
                placeholder は「仮の表示」。例: 「撮影中」「停止中」。

        Note:
            ラベルの大きさは今の映像枠のままにする。
            ここで枠を広げると、もう片方のプレビューが押し潰される。
        """
        # 遅れて届くフレームや、サイズ変更時の再描画で文字が消えないようにする。
        self.show_placeholder = True
        # 止めたあとに、溜まっていた4Kを描かない。
        self._pending_frame = None

        # label_size … いま映像が乗っているラベルの幅と高さ。
        label_size = self.preview_label.size()
        if label_size.width() < 40 or label_size.height() < 40:
            # fallback_width … まだ映像が無いときの幅。高さは 16:9。
            fallback_width = max(320, self.preview_host.minimumWidth())
            label_size = QSize(
                fallback_width,
                self.preview_host.heightForWidth(fallback_width),
            )

        # clear … ラベルのメソッド。画像と文字をいったん空にする。
        self.preview_label.clear()
        self.preview_label.setFixedSize(label_size)

        # notice_font … 「撮影中」などを大きく出すための文字設定。notice は「知らせ」。
        notice_font = QFont(self.font())
        notice_font.setPointSize(28)
        notice_font.setBold(True)
        self.preview_label.setFont(notice_font)
        self.preview_label.setText(placeholder_text)
        # repaint … イベント待ちをせず、このラベルだけすぐ描き直す。
        self.preview_label.repaint()

    def stop_worker(self) -> None:
        """
        ライブ取り込みスレッドだけを止める。
        関数名の stop は「止める」、worker は「裏方スレッド」。

        Note:
            停止待ちは時間がかかることがある。
            文言は先に show_preview_message で出してから呼ぶ。
        """
        if self.worker is None:
            return

        # ending_worker … いま止めようとしているスレッド。先に参照を外す。
        ending_worker = self.worker
        self.worker = None
        # disconnect … シグナルの接続を外す。止めたあとのフレームで文字を上書きしない。
        ending_worker.frame_ready.disconnect(self._enqueue_preview_frame)
        ending_worker.stop()

    def stop_capture(self, placeholder_text: str = "停止中") -> None:
        """
        取り込みを止め、プレビューに短い文言を出す。

        Args:
            placeholder_text (str): 映像の代わりに出す文字。
                placeholder は「仮の表示」。通常は「停止中」。
                静止画撮影の待ち時間は「撮影中」を渡す。
        """
        # 文字を出してからスレッドを止める。逆だと片側だけ先に切り替わる。
        self.show_preview_message(placeholder_text)
        self.stop_worker()


class ShootWindow(QMainWindow):
    """
    左右カメラのライブを見ながら撮影するウィンドウ。
    Shoot（シュート）は「撮る」、Window は窓＝ウィンドウ。
    「1枚で撮影」か「連射で撮影」を選び、左右カメラを保存する。
    """

    def __init__(
        self,
        left_camera: UsbCameraInfo | None,
        right_camera: UsbCameraInfo | None,
        on_closed: Callable[[], None] | None = None,
    ) -> None:
        """
        Args:
            left_camera (UsbCameraInfo | None): 左パネルに割り当てるUSBカメラ。無ければ None。
            right_camera (UsbCameraInfo | None): 右パネルに割り当てるUSBカメラ。無ければ None。
            on_closed (Callable[[], None] | None): ウィンドウを閉じたあとに呼ぶ関数。
                Callable は「呼び出し可能なもの＝関数」。省略可。
        """
        super().__init__()
        # ウィンドウタイトル。更新取り込みの確認でも見分けやすい文言にする。
        self.setWindowTitle("USBカメラ 撮影")
        self.resize(1280, 720)

        # on_closed … 閉じたあとに呼ぶコールバック（＝呼び返し関数）。無いときは None。
        self.on_closed = on_closed

        # is_bursting … いま連射中かどうか。burst は「連射・バースト」。
        self.is_bursting = False

        # burst_session … 左右セット保存用のセッション。未使用時は None。
        self.burst_session: BurstPairSession | None = None

        # burst_session_dir … いまの連射で使っている保存フォルダ。未使用時は None。
        # session は「一連の作業単位」、dir は directory（フォルダ）。
        self.burst_session_dir: Path | None = None

        # burst_timer … 左右を同じタイミングで保存するための共通タイマー。
        # 片方ずつ時計を持たないと枚数がズレるので、1本のタイマーで両方書く。
        self.burst_timer = QTimer(self)
        # PreciseTimer … 指定したミリ秒に近づける種類。
        # 【慣習】Qt の既定は CoarseTimer。Windows では十数ミリ秒ずれることがある。
        self.burst_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.burst_timer.timeout.connect(self._on_burst_tick)

        # left_panel / right_panel … 撮影用の左右プレビュー区画。
        self.left_panel = CameraPanel("左", left_camera)
        self.right_panel = CameraPanel("右", right_camera)

        # swap_button … 左右プレビューのあいだに置く入れ替えボタン（見た目は ⇄）。
        # swap は「取り替える・入れ替える」という意味。
        self.swap_button = QPushButton("⇄")
        self.swap_button.setToolTip("左右のカメラを入れ替え")
        self._style_swap_button()

        # image_mode_radio … 「1枚で撮影」を選ぶラジオボタン。
        # 連射も画像なので、「画像」ではなく枚数が1枚だと分かる文言にする。
        # radio は「どれか1つだけ選ぶ丸いスイッチ」。
        self.image_mode_radio = QRadioButton("1枚で撮影")
        # burst_mode_radio … 「連射で撮影」を選ぶラジオボタン。
        self.burst_mode_radio = QRadioButton("連射で撮影")
        self.image_mode_radio.setChecked(True)

        # mode_group … 画像／連射のどちらか一方だけ選べるようにまとめるグループ。
        self.mode_group = QButtonGroup(self)
        self.mode_group.addButton(self.image_mode_radio)
        self.mode_group.addButton(self.burst_mode_radio)

        # fps_label … 「連射 FPS」と書く説明ラベル。fps＝1秒あたりの枚数。
        self.fps_label = QLabel("連射 FPS:")

        # fps_spin … 連射の保存速度を数字で選ぶスピンボックス（＝上下矢印付き入力）。
        # spin は「くるくる回す」イメージのUI部品名。
        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(MIN_BURST_FPS, MAX_BURST_FPS)
        self.fps_spin.setValue(DEFAULT_BURST_FPS)
        # 数字と ▲▼ が潰れないよう、幅を少し広めに固定する。
        # 文字を 1.4 倍にするので、幅も同じ割合で広げる（88 × 1.4）。
        # round … 組み込み関数。四捨五入して整数にする。
        self.fps_spin.setFixedWidth(int(round(88 * BOTTOM_CONTROL_FONT_SCALE)))
        # スピンボックスにマウスを乗せたときも、上限が分かるようにする。
        self.fps_spin.setToolTip(
            f"連射 FPS は {MIN_BURST_FPS}〜{MAX_BURST_FPS} です。最大は {MAX_BURST_FPS} です。"
        )
        # fps_notice_label … 連射 FPS の設定範囲を常に見せる案内。notice は「知らせ」。
        self.fps_notice_label = QLabel(
            f"設定範囲は {MIN_BURST_FPS}〜{MAX_BURST_FPS} です（最大 {MAX_BURST_FPS}）"
        )
        # 画像モード中は連射 FPS を触らないので最初は無効化しておく。
        self.fps_label.setEnabled(False)
        self.fps_spin.setEnabled(False)

        # shoot_button … 画像なら1枚撮影、連射なら開始／停止するボタン。
        self.shoot_button = QPushButton("撮影")
        self._enlarge_shoot_button()

        # guideline_checkbox … ガイドラインの表示／非表示スイッチ。
        self.guideline_checkbox = QCheckBox("ガイドライン表示")
        self.guideline_checkbox.setChecked(True)

        # trim_top_label … 「上トリム」の説明。trim は「切りそろえる」。
        self.trim_top_label = QLabel("上トリム")
        # trim_top_slider … 上から削る量をざっくり動かすスライダー。
        self.trim_top_slider = QSlider(Qt.Orientation.Horizontal)
        self.trim_top_slider.setRange(0, MAX_VERTICAL_TRIM_PX)
        self.trim_top_slider.setValue(DEFAULT_TRIM_TOP_PX)
        # setSingleStep(1) … 矢印キーで 1px ずつ動かす。
        self.trim_top_slider.setSingleStep(1)
        # setPageStep(10) … PageUp / PageDown やクリック空きで 10px 動かす。
        self.trim_top_slider.setPageStep(10)
        # 横幅を確保して、つまみが押しつぶされないようにする。
        self.trim_top_slider.setMinimumWidth(120)
        # trim_top_spin … 上トリムを 1px 単位で直接入れるスピンボックス。
        # spin は「上下矢印付きの数字入力」。キーボードでもちょうど 1px を指定できる。
        self.trim_top_spin = QSpinBox()
        self.trim_top_spin.setRange(0, MAX_VERTICAL_TRIM_PX)
        self.trim_top_spin.setSingleStep(1)
        self.trim_top_spin.setValue(DEFAULT_TRIM_TOP_PX)
        # setSuffix … 数字の右に付ける単位表示。
        self.trim_top_spin.setSuffix(" px")
        # 文字 1.4 倍でも数字が潰れないよう、幅を少し広めにする。
        self.trim_top_spin.setFixedWidth(int(round(96 * BOTTOM_CONTROL_FONT_SCALE)))

        # trim_bottom_label … 「下トリム」の説明。
        self.trim_bottom_label = QLabel("下トリム")
        # trim_bottom_slider … 下から削る量をざっくり動かすスライダー。
        self.trim_bottom_slider = QSlider(Qt.Orientation.Horizontal)
        self.trim_bottom_slider.setRange(0, MAX_VERTICAL_TRIM_PX)
        self.trim_bottom_slider.setValue(DEFAULT_TRIM_BOTTOM_PX)
        self.trim_bottom_slider.setSingleStep(1)
        self.trim_bottom_slider.setPageStep(10)
        self.trim_bottom_slider.setMinimumWidth(120)
        # trim_bottom_spin … 下トリムを 1px 単位で直接入れるスピンボックス。
        self.trim_bottom_spin = QSpinBox()
        self.trim_bottom_spin.setRange(0, MAX_VERTICAL_TRIM_PX)
        self.trim_bottom_spin.setSingleStep(1)
        self.trim_bottom_spin.setValue(DEFAULT_TRIM_BOTTOM_PX)
        self.trim_bottom_spin.setSuffix(" px")
        self.trim_bottom_spin.setFixedWidth(int(round(96 * BOTTOM_CONTROL_FONT_SCALE)))

        # status_label … 撮影中／完了などの短い状態表示。
        self.status_label = QLabel(
            "1枚モード: 撮影ボタンで左右を1枚ずつ保存します。"
        )
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.image_mode_radio.toggled.connect(self._on_mode_changed)
        self.shoot_button.clicked.connect(self.on_shoot_button_clicked)
        self.guideline_checkbox.toggled.connect(self.toggle_guidelines)
        # valueChanged … 値が変わるたびに呼ばれるシグナル。
        # スライダーとスピンを互いに同期し、どちらからでも 1px 単位で変えられるようにする。
        self.trim_top_slider.valueChanged.connect(self._on_trim_top_slider_changed)
        self.trim_top_spin.valueChanged.connect(self._on_trim_top_spin_changed)
        self.trim_bottom_slider.valueChanged.connect(self._on_trim_bottom_slider_changed)
        self.trim_bottom_spin.valueChanged.connect(self._on_trim_bottom_spin_changed)
        self.swap_button.clicked.connect(self.swap_cameras)

        # camera_row … 左プレビュー → 入れ替え → 右プレビュー。
        camera_row = QHBoxLayout()
        camera_row.setSpacing(12)
        camera_row.addWidget(self.left_panel, stretch=1)
        camera_row.addWidget(
            self.swap_button,
            alignment=Qt.AlignmentFlag.AlignVCenter,
        )
        camera_row.addWidget(self.right_panel, stretch=1)

        # capture_mode_label … 「撮影の種類」グループの小さな見出し。
        capture_mode_label = QLabel("撮影の種類")
        self._enlarge_bottom_controls(capture_mode_label)

        # mode_row … 画像／連射の選択と FPS 設定を横に並べるレイアウト。
        # 左右の addStretch で、操作のまとまりをウィンドウの中央に置く。
        # stretch は「余った幅を引き伸ばす割合」。左右とも 1 なので、空きは等分される。
        mode_row = QHBoxLayout()
        mode_row.setSpacing(10)
        mode_row.addStretch(1)
        mode_row.addWidget(capture_mode_label)
        mode_row.addWidget(self.image_mode_radio)
        mode_row.addWidget(self.burst_mode_radio)
        mode_row.addWidget(self.fps_label)
        mode_row.addWidget(self.fps_spin)
        mode_row.addWidget(self.fps_notice_label)
        mode_row.addStretch(1)

        # trim_row … 上下トリムのスライダーを横に並べるレイアウト。
        trim_row = QHBoxLayout()
        trim_row.setSpacing(10)
        trim_row.addStretch(1)
        trim_row.addWidget(self.trim_top_label)
        trim_row.addWidget(self.trim_top_slider)
        trim_row.addWidget(self.trim_top_spin)
        trim_row.addWidget(self.trim_bottom_label)
        trim_row.addWidget(self.trim_bottom_slider)
        trim_row.addWidget(self.trim_bottom_spin)
        trim_row.addStretch(1)

        # button_row … 操作ボタンを横に並べるレイアウト。こちらも中央に置く。
        button_row = QHBoxLayout()
        button_row.setSpacing(10)
        button_row.addStretch(1)
        button_row.addWidget(self.shoot_button)
        button_row.addWidget(self.guideline_checkbox)
        button_row.addStretch(1)
        # central_widget … QMainWindow の中央に置く土台ウィジェット。
        central_widget = QWidget()
        # root_layout … 映像→モード→トリム→ボタン→状態の縦レイアウト。
        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(12)
        root_layout.addLayout(camera_row, stretch=1)
        root_layout.addLayout(mode_row)
        root_layout.addLayout(trim_row)
        root_layout.addLayout(button_row)
        # 撮影ボタンの列と、その下のモード説明のあいだだけ広くする。
        # 行どうしの間隔は 12px。ここに上側 20px を足すので、見た目の空きはおよそ 32px。
        # setContentsMargins … 部品の内側の余白（左、上、右、下）を決めるメソッド。
        self.status_label.setContentsMargins(0, 20, 0, 0)
        root_layout.addWidget(self.status_label)
        self.setCentralWidget(central_widget)

        # 撮影ウィンドウを開いた瞬間からライブ表示を始める。
        self._start_live()
        # カメラが2台そろっていなければ、撮影ボタンを押せなくする。
        self._apply_camera_availability()

    def _has_both_cameras(self) -> bool:
        """
        左右の両方にカメラが割り当てられているかを返す。
        has は「持っている」、both は「両方」。

        Returns:
            bool: 左右ともカメラありなら True。どちらかが未接続なら False。
        """
        # has_camera … CameraPanel のメソッド。そのパネルにカメラがあるか。
        return self.left_panel.has_camera() and self.right_panel.has_camera()

    def _apply_camera_availability(self) -> None:
        """
        カメラが2台そろっていないとき、撮影ボタンを無効にして理由を表示する。
        apply は「当てはめる」、availability は「使えるかどうか」。

        Note:
            保存は必ず左右1組で行うので、片方だけでは撮影させない。
            2台そろっているときは何もしない（ボタンや文言は通常のまま）。
        """
        if self._has_both_cameras():
            return
        self.shoot_button.setEnabled(False)
        self.status_label.setText(
            "カメラが2台そろっていないため撮影できません。"
            "USBカメラを2台つないでから起動し直してください。"
        )

    def _start_live(self) -> None:
        """
        左右パネルのライブ取り込みを開始する。
        """
        self.left_panel.start_capture()
        self.right_panel.start_capture()

    def _stop_live(self, placeholder_text: str = "停止中") -> None:
        """
        左右パネルのライブ取り込みを止める。

        Args:
            placeholder_text (str): 左右プレビューに出す文字。既定は「停止中」。

        Note:
            先に左右両方へ文言を出してからスレッドを止める。
            左の停止待ちのあいだ、右だけ映像のまま残らないようにする。
        """
        self.left_panel.show_preview_message(placeholder_text)
        self.right_panel.show_preview_message(placeholder_text)
        # processEvents … 両方の「撮影中」を画面に描いてから、停止待ちに入る。
        QApplication.processEvents()
        self.left_panel.stop_worker()
        self.right_panel.stop_worker()

    def _is_image_mode(self) -> bool:
        """
        いま「1枚で撮影」が選ばれているかを返す。

        Returns:
            bool: 1枚モードなら True、連射モードなら False。
        """
        return self.image_mode_radio.isChecked()

    def _style_swap_button(self) -> None:
        """
        左右入れ替えボタンの矢印を、太く大きくして見やすくする。
        関数名の style は「見た目を整える」、swap button は「入れ替えボタン」。

        Note:
            矢印の文字に合わせてボタンの下限サイズを決める。
            小さい正方形に押し込むと、記号が細くて見えにくい。
        """
        # arrow_font … 矢印用の文字設定。元はウィンドウの標準フォント。
        arrow_font = self.font()
        # setBold … 文字を太字にするメソッド。細い記号を見やすくする。
        arrow_font.setBold(True)
        # point_size … ポイント単位の文字サイズ。ポイント指定でないときは -1。
        point_size = arrow_font.pointSizeF()
        if point_size > 0:
            # setPointSizeF … 小数のポイントサイズを指定するメソッド。
            arrow_font.setPointSizeF(point_size * SWAP_ARROW_FONT_SCALE)
        else:
            # pixel_size … ピクセル単位の文字サイズ。ポイントが無いときの代替。
            pixel_size = arrow_font.pixelSize()
            if pixel_size > 0:
                # setPixelSize … ピクセル単位で文字サイズを指定するメソッド。
                # round … 組み込み関数。四捨五入して整数にする。
                arrow_font.setPixelSize(int(round(pixel_size * SWAP_ARROW_FONT_SCALE)))
        # setFont … ボタンの文字設定を差し替えるメソッド。
        self.swap_button.setFont(arrow_font)

        # arrow_hint … 大きくした矢印が収まる、Qt が勧めるボタンサイズ。hint は「目安」。
        arrow_hint = self.swap_button.sizeHint()
        # setMinimumWidth / Height … レイアウトがこれより縮めない下限。
        self.swap_button.setMinimumWidth(arrow_hint.width())
        self.swap_button.setMinimumHeight(arrow_hint.height())

    def _bottom_control_font(self) -> QFont:
        """
        映像より下の操作に使う、標準の 1.4 倍の文字設定を返す。
        関数名の bottom は「下」、control は「操作部品」、font は「文字」。

        Returns:
            QFont: ウィンドウ標準の文字を BOTTOM_CONTROL_FONT_SCALE 倍した設定。
        """
        # control_font … 下段用に大きくする文字設定。元はウィンドウの標準フォント。
        control_font = self.font()
        # point_size … ポイント単位の文字サイズ。ポイント指定でないときは -1。
        point_size = control_font.pointSizeF()
        if point_size > 0:
            # setPointSizeF … 小数のポイントサイズを指定するメソッド。
            control_font.setPointSizeF(point_size * BOTTOM_CONTROL_FONT_SCALE)
        else:
            # pixel_size … ピクセル単位の文字サイズ。ポイントが無いときの代替。
            pixel_size = control_font.pixelSize()
            if pixel_size > 0:
                # setPixelSize … ピクセル単位で文字サイズを指定するメソッド。
                # round … 組み込み関数。四捨五入して整数にする。
                control_font.setPixelSize(int(round(pixel_size * BOTTOM_CONTROL_FONT_SCALE)))
        return control_font

    def _enlarge_bottom_controls(self, capture_mode_label: QLabel) -> None:
        """
        映像の下にある操作の文字を、標準の約 1.4 倍にする。
        関数名の enlarge は「大きくする」、bottom controls は「下段の操作部品」。

        Args:
            capture_mode_label (QLabel): 「撮影の種類」と書く見出し。
                この関数の外で作ったラベルなので、引数で受け取る。

        Note:
            左右の入れ替えボタンは映像のあいだにあるので、ここには含めない。
            撮影ボタンも、ほかの下段と同じ 1.4 倍にする。
        """
        # control_font … 下段で共有する大きい文字。
        control_font = self._bottom_control_font()
        # bottom_controls … 文字を大きくする部品の一覧。
        bottom_controls = (
            capture_mode_label,
            self.image_mode_radio,
            self.burst_mode_radio,
            self.fps_label,
            self.fps_spin,
            self.fps_notice_label,
            self.trim_top_label,
            self.trim_top_spin,
            self.trim_bottom_label,
            self.trim_bottom_spin,
            self.shoot_button,
            self.guideline_checkbox,
            self.status_label,
        )
        for control in bottom_controls:
            # setFont … その部品の文字設定を差し替えるメソッド。
            control.setFont(control_font)

        # 文字を大きくしたあとの推奨サイズで、撮影ボタンの下限を取り直す。
        # sizeHint … その文字が収まる、Qt が勧める大きさ。メソッド。
        enlarged_hint = self.shoot_button.sizeHint()
        self.shoot_button.setMinimumWidth(enlarged_hint.width())
        self.shoot_button.setMinimumHeight(enlarged_hint.height())

    def _enlarge_shoot_button(self) -> None:
        """
        撮影ボタンの枠を、大きくした文字に合わせて広げる。
        関数名の enlarge は「大きくする」、shoot button は「撮影ボタン」。

        Note:
            文字サイズ自体は _enlarge_bottom_controls が 1.4 倍にする。
            ここでは、その文字が収まるようボタンの下限サイズを決める。
            色はここでは変えない。
        """
        # enlarged_hint … ボタンの文字が収まる、Qt が勧める大きさ。
        # hint は「目安」、enlarged は「拡大した」。
        enlarged_hint = self.shoot_button.sizeHint()
        # setMinimumWidth / Height … レイアウトがこれより縮めない下限。
        self.shoot_button.setMinimumWidth(enlarged_hint.width())
        self.shoot_button.setMinimumHeight(enlarged_hint.height())

        # 標準の形を保ったまま、連射停止のときだけ赤くする描き方をボタンに載せる。
        # スタイルシートは使わない（使うと角が四角くなる）。
        self._shoot_button_style = BurstStopTintStyle()
        self.shoot_button.setStyle(self._shoot_button_style)

    def _apply_shoot_button_color(self, stopping_burst: bool) -> None:
        """
        連射停止のときだけ撮影ボタンの面を赤くし、それ以外は標準の色に戻す。
        ボタンの形はどちらも標準のまま。
        関数名の apply は「適用する」、color は「色」。

        Args:
            stopping_burst (bool): True なら連射停止中（面が赤）。
                False なら「撮影」または「連射開始」（標準色）。
                stopping は「止めている最中」、burst は「連射」。
        """
        # setProperty … ボタンに印を付けるメソッド。描画スタイルがこれを見て色を決める。
        self.shoot_button.setProperty(BURST_STOP_PROPERTY, stopping_burst)
        # update … 再描画を予約するメソッド。色の切り替えをすぐ画面に出す。
        self.shoot_button.update()

    @Slot(bool)
    def _on_mode_changed(self, _checked: bool) -> None:
        """
        画像／連射の切替に合わせて、ボタン文言・FPS入力・説明文を更新する。

        Args:
            _checked (bool): トグルシグナルの値（ここでは使わないので先頭 _）。
        """
        # 連射中はモード変更させない（ラジオは disable 済みの想定）。
        if self.is_bursting:
            return

        # use_burst … 連射モードが選ばれているか。use＝使う。
        use_burst = not self._is_image_mode()
        # 連射のときだけ FPS スピンを触れるようにする。
        self.fps_label.setEnabled(use_burst)
        self.fps_spin.setEnabled(use_burst)

        if self._is_image_mode():
            self.shoot_button.setText("撮影")
            self._apply_shoot_button_color(stopping_burst=False)
            self.status_label.setText(
                "1枚モード: 撮影ボタンで左右を1枚ずつ保存します。"
            )
        else:
            # selected_fps … スピンボックスで選ばれている連射 FPS。
            selected_fps = self.fps_spin.value()
            self.shoot_button.setText("連射開始")
            self._apply_shoot_button_color(stopping_burst=False)
            self.status_label.setText(
                f"連射モード: {selected_fps} FPS で JPEG を連続保存します。"
                f"最大は {MAX_BURST_FPS} FPS です。"
            )
        # モード説明で上書きされた文言を、カメラ不足の案内に戻す。
        self._apply_camera_availability()

    @Slot(bool)
    def toggle_guidelines(self, checked: bool) -> None:
        """
        左右パネルのガイドライン表示をまとめて切り替える。

        Args:
            checked (bool): チェックボックスが ON なら True（表示する）。
        """
        self.left_panel.set_guidelines_visible(checked)
        self.right_panel.set_guidelines_visible(checked)

    def _apply_vertical_trim(self) -> None:
        """
        スピンボックスの上下トリム量を、左右パネルへ渡してプレビューへ反映する。
        関数名の apply は「当てはめる」、vertical trim は「縦方向の切りそろえ」。

        Note:
            正確な値の本体はスピンボックス側とする（1px 単位の入力元）。
            スライダーは同じ値へ同期済みの前提で呼ぶ。
        """
        # top_px / bottom_px … いま指定されている削る量（ピクセル）。
        top_px = self.trim_top_spin.value()
        bottom_px = self.trim_bottom_spin.value()
        # set_vertical_trim … CameraPanel のメソッド。量を覚え、プレビューを描き直す。
        self.left_panel.set_vertical_trim(top_px, bottom_px)
        self.right_panel.set_vertical_trim(top_px, bottom_px)

    @Slot(int)
    def _on_trim_top_slider_changed(self, value: int) -> None:
        """
        上トリムのスライダーが動いたとき、スピンを同じ値にしてから反映する。

        Args:
            value (int): スライダーの新しい値（ピクセル）。
        """
        # blockSignals(True) … スピンの valueChanged が再帰で飛ばないように一時停止。
        self.trim_top_spin.blockSignals(True)
        self.trim_top_spin.setValue(value)
        self.trim_top_spin.blockSignals(False)
        self._apply_vertical_trim()

    @Slot(int)
    def _on_trim_top_spin_changed(self, value: int) -> None:
        """
        上トリムのスピンが 1px 単位で変わったとき、スライダーを合わせてから反映する。

        Args:
            value (int): スピンの新しい値（ピクセル）。
        """
        self.trim_top_slider.blockSignals(True)
        self.trim_top_slider.setValue(value)
        self.trim_top_slider.blockSignals(False)
        self._apply_vertical_trim()

    @Slot(int)
    def _on_trim_bottom_slider_changed(self, value: int) -> None:
        """
        下トリムのスライダーが動いたとき、スピンを同じ値にしてから反映する。

        Args:
            value (int): スライダーの新しい値（ピクセル）。
        """
        self.trim_bottom_spin.blockSignals(True)
        self.trim_bottom_spin.setValue(value)
        self.trim_bottom_spin.blockSignals(False)
        self._apply_vertical_trim()

    @Slot(int)
    def _on_trim_bottom_spin_changed(self, value: int) -> None:
        """
        下トリムのスピンが 1px 単位で変わったとき、スライダーを合わせてから反映する。

        Args:
            value (int): スピンの新しい値（ピクセル）。
        """
        self.trim_bottom_slider.blockSignals(True)
        self.trim_bottom_slider.setValue(value)
        self.trim_bottom_slider.blockSignals(False)
        self._apply_vertical_trim()

    @Slot()
    def on_shoot_button_clicked(self) -> None:
        """
        撮影ボタンが押されたときの振り分け。
        画像モードなら静止画1枚、連射モードなら連射の開始／停止。
        """
        if self._is_image_mode():
            self.shoot_still_images()
        elif self.is_bursting:
            self.stop_burst_shooting()
        else:
            self.start_burst_shooting()

    def shoot_still_images(self) -> None:
        """
        左右カメラの最新フレームを同じタイミングで1枚ずつ保存する。
        関数名の shoot は「撮る」、still images は「静止画たち」。

        Note:
            左を撮り終えてから右を開くと時刻がずれる。
            ライブ中の左右フレームを先にコピーしてから保存する。
            保存画像はプレビューと同じく左右反転したものを書き出す。
        """
        # left_source / right_source … 16:9 済み・上下トリム前の最新フレーム。
        # プレビュー表示は show_still_frame → update_frame がトリムを1回かける。
        left_source = self.left_panel.last_bgr_frame
        right_source = self.right_panel.last_bgr_frame
        # left_live / right_live … 上下トリム済み（プレビューと同じ切り出し）。保存用。
        # get_trimmed_frame … CameraPanel のメソッド。
        left_live = self.left_panel.get_trimmed_frame()
        right_live = self.right_panel.get_trimmed_frame()
        if (
            left_source is None
            or right_source is None
            or left_live is None
            or right_live is None
        ):
            QMessageBox.warning(
                self,
                "撮影失敗",
                "左右の映像がまだ揃っていません。少し待ってからもう一度撮影してください。",
            )
            return

        # left_frame / right_frame … その瞬間の左右画像の複製（トリム済み）。
        # ライブが次のフレームで上書きしても、保存する中身は変わらない。
        left_frame = left_live.copy()
        right_frame = right_live.copy()
        # left_preview / right_preview … 表示用のトリム前コピー。
        # update_frame 側でもう一度トリムするので、ここでは削らない。
        left_preview = left_source.copy()
        right_preview = right_source.copy()

        self._stop_live("撮影中")
        self.shoot_button.setEnabled(False)
        self.swap_button.setEnabled(False)
        self.image_mode_radio.setEnabled(False)
        self.burst_mode_radio.setEnabled(False)
        self.fps_spin.setEnabled(False)
        self.status_label.setText("撮影中… 左右同時")
        QApplication.processEvents()

        self.left_panel.show_still_frame(left_preview)
        self.right_panel.show_still_frame(right_preview)
        QApplication.processEvents()

        # save_left / save_right … プレビューと同じ向きの保存用画像。
        # 実カメラは鏡反転、仮カメラはそのまま（目盛り・文字を読めるように）。
        if self.left_panel.uses_mirror_preview():
            save_left = flip_horizontal(left_frame)
        else:
            save_left = left_frame
        if self.right_panel.uses_mirror_preview():
            save_right = flip_horizontal(right_frame)
        else:
            save_right = right_frame

        # shot_dir … この1回の撮影の日時フォルダ。例: captures/single/20250928_180612
        # 左右で同じフォルダを使うので、先に1回だけ作る。
        # make_session_dir … utils/capture.py の自作関数。
        shot_dir = make_session_dir(SINGLE_DIR_NAME)

        # left_path / right_path … 保存したファイルのパス。
        left_path = save_shot_image(save_left, shot_dir, "left")
        right_path = save_shot_image(save_right, shot_dir, "right")

        self.status_label.setText(
            f"撮影完了: {left_path.parent.name}/{left_path.name}"
            f" / {right_path.parent.name}/{right_path.name}"
        )
        QMessageBox.information(
            self,
            "撮影完了",
            (
                "左右の画像を同時に撮影して保存しました。\n\n"
                f"左: {left_path}\n"
                f"右: {right_path}"
            ),
        )
        self._restore_after_still_shot()

    def _restore_after_still_shot(self) -> None:
        """
        静止画撮影のあと、ボタン類を戻してライブ表示を再開する。
        restore は「元に戻す」、after は「〜のあと」、still shot は「静止画撮影」。
        """
        self.shoot_button.setEnabled(True)
        self.swap_button.setEnabled(True)
        self.image_mode_radio.setEnabled(True)
        self.burst_mode_radio.setEnabled(True)
        # 画像モードに戻るので FPS は再び無効。連射なら _on_mode_changed 相当で有効化。
        self.fps_label.setEnabled(not self._is_image_mode())
        self.fps_spin.setEnabled(not self._is_image_mode())
        self._start_live()

    def start_burst_shooting(self) -> None:
        """
        設定 FPS の共通タイマーで、左右を同じ枚数・同じ連番で保存し始める。
        関数名の start は「始める」、burst shooting は「連射撮影」。
        """
        # selected_fps … UI で選ばれた連射 FPS（1秒あたりの保存セット数）。
        selected_fps = self.fps_spin.value()

        # session_dir … この連射の日時フォルダ。例: captures/burst/20250928_182600
        # その中に left/ と right/ を作り、カメラごとに分ける（BurstPairSession が作る）。
        session_dir = make_session_dir(BURST_DIR_NAME)
        self.burst_session_dir = session_dir

        # burst_session … 左右セットを同じ連番で書く保存セッション。
        self.burst_session = BurstPairSession(session_dir)

        # interval_ms … タイマー間隔（ミリ秒）。1000 ÷ FPS を四捨五入。
        # 例: 10fps → 100ms ごとに1セット保存。
        interval_ms = max(1, int(round(1000.0 / float(selected_fps))))
        self.burst_timer.setInterval(interval_ms)
        # 連射がプレビューより速いときだけ、カメラの休止を短くする。
        # 1fps のような遅い連射では、ライブ映像まで遅くしない。
        # grab_interval_ms … カメラが1枚読んだあとに休むミリ秒。
        # 連射中も取り込みは遅らせない。保存間隔と、画面に出す間隔は別。
        self._set_live_grab_interval(GRAB_INTERVAL_MS)
        self.burst_timer.start()

        self.is_bursting = True
        self.shoot_button.setText("連射停止")
        self._apply_shoot_button_color(stopping_burst=True)
        self.swap_button.setEnabled(False)
        self.image_mode_radio.setEnabled(False)
        self.burst_mode_radio.setEnabled(False)
        # 連射中に FPS を変えると間隔が狂うのでロックする。
        self.fps_spin.setEnabled(False)
        self.status_label.setText(
            f"連射中… {selected_fps} FPS（左右同期） / 保存先: {session_dir.name}"
            "（もう一度ボタンで停止）"
        )

    @Slot()
    def _on_burst_tick(self) -> None:
        """
        連射タイマーが鳴くたびに呼ばれる。
        左右パネルの最新フレームを1セットとして同時保存する。
        tick は「時計の刻み・定期処理」。
        """
        if self.burst_session is None:
            return

        # left_frame / right_frame … 上下トリム済みの最新フレーム（プレビューと同じ切り出し）。
        left_frame = self.left_panel.get_trimmed_frame()
        right_frame = self.right_panel.get_trimmed_frame()

        # どちらかがまだ届いていなければ、この刻みはスキップ（枚数を無理に増やさない）。
        if left_frame is None or right_frame is None:
            return

        # pair_count … 保存後のセット数（左右とも同じ枚数）。
        # apply_mirror … 左右どちらかが実カメラなら鏡反転する（両方モックならしない）。
        apply_mirror = (
            self.left_panel.uses_mirror_preview()
            or self.right_panel.uses_mirror_preview()
        )
        pair_count = self.burst_session.save_pair(
            left_frame,
            right_frame,
            apply_mirror=apply_mirror,
        )
        # selected_fps … この連射を始めたときに選ばれていた FPS。表示用。
        selected_fps = self.fps_spin.value()
        self.status_label.setText(
            f"連射中… {selected_fps} FPS / 左右各 {pair_count} 枚（同期保存）"
        )

    def stop_burst_shooting(self, show_message: bool = True) -> None:
        """
        連射タイマーを止め、必要なら枚数と保存先を通知する。
        関数名の stop は「止める」、burst shooting は「連射撮影」。

        Args:
            show_message (bool): True なら完了ダイアログを出す。
                ウィンドウを閉じるときは False にして静かに止める。
        """
        # まずタイマーを止めて、これ以上 save_pair が走らないようにする。
        self.burst_timer.stop()
        # ライブ映像の休止を、プレビュー用の間隔へ戻す。
        self._set_live_grab_interval(GRAB_INTERVAL_MS)
        if self.burst_session is not None:
            # close … 左右を同時に書いていたスレッドを片付ける。
            self.burst_session.close()

        # saved_pairs … 左右セットで保存できた組数（＝左右それぞれの枚数）。
        saved_pairs = self.burst_session.pair_count if self.burst_session else 0

        # session_dir … 通知用に退避した保存フォルダ。
        session_dir = self.burst_session_dir

        self.burst_session = None
        self.burst_session_dir = None
        self.is_bursting = False

        self.shoot_button.setText("連射開始")
        self._apply_shoot_button_color(stopping_burst=False)
        self.swap_button.setEnabled(True)
        self.image_mode_radio.setEnabled(True)
        self.burst_mode_radio.setEnabled(True)
        # 連射モードのままなので FPS 入力を再び有効にする。
        self.fps_label.setEnabled(True)
        self.fps_spin.setEnabled(True)

        # selected_fps … 今回使った（いま表示されている）FPS。メッセージ用。
        selected_fps = self.fps_spin.value()
        self.status_label.setText(
            f"連射完了: 左右各 {saved_pairs} 枚（{selected_fps} FPS・同期）"
        )
        if show_message and session_dir is not None:
            QMessageBox.information(
                self,
                "連射完了",
                (
                    "左右を同じタイミング・同じ枚数で保存しました。\n\n"
                    f"設定 FPS: {selected_fps}\n"
                    f"左右各: {saved_pairs} 枚\n"
                    f"フォルダ: {session_dir}"
                ),
            )

    def _set_live_grab_interval(self, interval_ms: int) -> None:
        """
        動いている左右カメラの、1枚読んだあとの休止時間を揃える。
        先頭の _ は、連射の開始と停止だけが使う内部処理である印。

        Args:
            interval_ms (int): 休むミリ秒。ms = millisecond（1000分の1秒）。
        """
        # panel … 左または右のプレビュー。どちらかのカメラが止まっていれば worker は None。
        for panel in (self.left_panel, self.right_panel):
            if panel.worker is not None:
                # set_grab_interval_ms … CameraWorker のメソッド。次の休止から反映する。
                panel.worker.set_grab_interval_ms(interval_ms)

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt のメソッド名に合わせる
        """
        撮影ウィンドウを閉じるとき、連射中なら止め、カメラを解放してメインへ知らせる。

        Args:
            event: Qt の閉じるイベント。accept() で閉じることを許可する。
        """
        # 連射中に閉じられたら、ダイアログなしでフックを外して保存を止める。
        if self.is_bursting:
            self.stop_burst_shooting(show_message=False)

        self._stop_live()
        if self.on_closed is not None:
            self.on_closed()
        event.accept()

    @Slot()
    def swap_cameras(self) -> None:
        """
        左右に割り当てたカメラを入れ替える。
        一度ライブを止めてから入れ替え、すぐに再開する。
        関数名の swap は「取り替える」。
        """
        self._stop_live()

        # left_camera / right_camera … 入れ替え前の割り当てを一時退避。
        left_camera = self.left_panel.camera_info
        right_camera = self.right_panel.camera_info

        # 左右の担当カメラを交換する。
        self.left_panel.assign_camera(right_camera)
        self.right_panel.assign_camera(left_camera)

        self._start_live()



def main() -> None:
    """
    アプリの入口。USB実カメラを調べてからウィンドウを開く。
    関数名 main は「メイン処理」という Python の定番名。

    Note:
        USE_MOCK_CAMERAS が True なら、実機を探さず仮カメラ2台で開く。
        False のとき、カメラが0台・1台でもウィンドウは開く。
        足りない側は「未接続」と表示し、撮影ボタンは押せなくなる。
    """
    # app … Qt アプリケーション本体。ウィンドウより先に必ず1つ作る。
    app = QApplication([])

    if USE_MOCK_CAMERAS:
        # left_camera / right_camera … 実機の代わりの仮カメラ2台。
        # UsbCameraInfo … utils/models.py の箱。番号と表示名だけ持つ。
        left_camera = UsbCameraInfo(
            MOCK_CAMERA_INDEX_LEFT,
            MOCK_CAMERA_NAME_LEFT,
        )
        right_camera = UsbCameraInfo(
            MOCK_CAMERA_INDEX_RIGHT,
            MOCK_CAMERA_NAME_RIGHT,
        )
    else:
        # camera_choices … 仮想カメラ・Webcam を除いたUSB実カメラの一覧。
        camera_choices = list_usb_cameras()

        # left_camera / right_camera … 検出順の1台目・2台目を左右に割り当てる。
        # 見つかった台数が足りない側は None（＝未接続）にする。
        # len(...) … 組み込み関数。リストの要素数を返す。
        left_camera = camera_choices[0] if len(camera_choices) >= 1 else None
        right_camera = camera_choices[1] if len(camera_choices) >= 2 else None

    # window … メインウィンドウ。左右のカメラを渡す。
    window = ShootWindow(left_camera, right_camera)
    # 仮カメラ中だと分かるよう、タイトルに印を足す。
    if USE_MOCK_CAMERAS:
        # 更新確認用に、モック時のタイトルへ日付印を付けて見分けやすくする。
        window.setWindowTitle("USBカメラ 撮影（モック・更新確認 03/26）")
    window.show()

    # bat 経由で更新していたら、起動直後に内容をポップアップ表示する。
    # show_pending_update_popup … このファイルの自作関数。
    show_pending_update_popup(window)

    # exec() … イベントループ（＝クリックや描画待ちの永久ループ）を開始する。
    app.exec()


def show_pending_update_popup(parent: QWidget) -> None:
    """
    起動前アップデートのメモがあれば内容を出し、メモファイルを消す。
    関数名の show は「見せる」、pending は「まだ出していない」、update popup は「更新の吹き出し」。

    Args:
        parent (QWidget): 親ウィンドウ。ダイアログの位置合わせに使う。
    """
    # notes … launcher.apply_update が残した更新メモ。無ければ None。
    # load_update_notes … launcher/update_info.py の自作関数。
    notes = load_update_notes()
    if notes is None:
        return

    # popup_text … ユーザーに見せる本文。
    # format_update_popup_text … メモ辞書を読みやすい文章にする自作関数。
    popup_text = format_update_popup_text(notes)
    # タイトルは「更新内容」。履歴名やサービス名は出さない。
    QMessageBox.information(parent, "更新内容", popup_text)
    # clear_update_notes … 同じ内容を次回起動で再表示しないようファイルを消す。
    clear_update_notes()


if __name__ == "__main__":
    # このファイルを直接実行したときだけ main() を呼ぶ定番パターン。
    main()
