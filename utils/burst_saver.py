# =============================================================================
# utils/burst_saver.py — 左右ペアの連射（連続静止画）保存
# =============================================================================
# 【このファイルの役割】
# 左右カメラの最新フレームを、同じ連番で同時に JPEG 保存する。
# 枚数が左右でズレないよう、1回の保存操作で必ず左右セットを書く。
# =============================================================================

# --- 変数名の略語メモ ---
# dest … destination（デスティネーション）の略。書き込み先。
# bgr … Blue / Green / Red。OpenCV が扱う色の並び。
# fps … frames per second（1秒あたりのコマ数／枚数）。
# jpeg … Joint Photographic Experts Group。保存する画像形式。

from concurrent.futures import ThreadPoolExecutor  # 左右の JPEG を同時に書くためのスレッド置き場
from pathlib import Path  # ファイルやフォルダのパス操作を直感的に行うための標準ライブラリ

import numpy as np  # 数値配列（＝画像データ）を扱うためのライブラリ

from utils.capture import write_jpeg  # JPEG としてファイルへ書き出す
from utils.image_utils import flip_horizontal  # プレビューと同じ左右反転


class BurstPairSession:
    """
    左右セットで連射画像を保存するセッション（＝一連の連射作業）。
    Burst は「連射」、Pair は「対・ペア」、Session は「作業単位」。
    1回の save_pair で left/0001.jpg と right/0001.jpg を同じ番号で書く。
    """

    def __init__(self, session_dir: Path) -> None:
        """
        Args:
            session_dir (Path): この連射セッション用の保存フォルダ。
                session は「一連の作業単位」、dir は directory（フォルダ）。
        """
        # session_dir … この連射で使う保存先フォルダ。
        self.session_dir = session_dir

        # left_dir / right_dir … 左カメラ用・右カメラ用のサブフォルダ。
        # 同じ連射の中でも、画像は left と right に分けて置く。
        self.left_dir = session_dir / "left"
        self.right_dir = session_dir / "right"
        # mkdir … フォルダを作るメソッド。exist_ok=True なら既にあってもエラーにしない。
        self.left_dir.mkdir(parents=True, exist_ok=True)
        self.right_dir.mkdir(parents=True, exist_ok=True)

        # pair_count … 左右セットを何組保存したか。pair＝対。
        self.pair_count = 0

        # _writer_pool … 左と右の JPEG を同時に書く2本の作業スレッド。
        # pool は「置き場」。1枚ずつ順番に書くと、間隔が約2倍に伸びる。
        # 先頭の _ は「クラスの外から直接呼ばない」印。
        self._writer_pool = ThreadPoolExecutor(max_workers=2)

    def save_pair(
        self,
        left_bgr: np.ndarray,
        right_bgr: np.ndarray,
        apply_mirror: bool = True,
    ) -> int:
        """
        左右の最新フレームを同じ連番で1組保存する。
        関数名の save は「保存する」、pair は「対・セット」。

        Args:
            left_bgr (np.ndarray): 左カメラの BGR 画像。
            right_bgr (np.ndarray): 右カメラの BGR 画像。
            apply_mirror (bool): True なら保存前に左右反転する（実カメラ用）。
                False ならそのまま書く（仮カメラの目盛り・文字を読むとき）。
                apply は「適用する」、mirror は「鏡写し」。

        Returns:
            int: 保存後のセット数（左右ともこの枚数になる）。

        Note:
            片方だけ保存することはしない。必ず左右を同時に書く。
            例: captures/burst/20250928_182600/left/0001.jpg
                captures/burst/20250928_182600/right/0001.jpg
        """
        self.pair_count += 1

        # sequence_text … ゼロ埋め4桁の連番（例: 1 → "0001"）。
        # sequence＝並び・順番。zfill は左側をゼロで埋める。
        sequence_text = str(self.pair_count).zfill(4)

        # save_left / save_right … 実際にファイルへ書く画像。
        if apply_mirror:
            # flip_horizontal … プレビューと同じ左右反転。
            save_left = flip_horizontal(left_bgr)
            save_right = flip_horizontal(right_bgr)
        else:
            save_left = left_bgr
            save_right = right_bgr

        # left_path / right_path … 同じ番号の左右ファイル。dest＝行き先。
        # フォルダ名が left / right なので、ファイル名は連番だけにする。
        left_path = self.left_dir / f"{sequence_text}.jpg"
        right_path = self.right_dir / f"{sequence_text}.jpg"

        # 左右を同時に書く。終わった順ではなく、両方の完了を待ってから戻る。
        # submit … スレッド置き場のメソッド。関数を待ち行列に乗せる。
        # result … その書き出しが終わるまで待つ。失敗したら例外をそのまま上げる。
        left_write = self._writer_pool.submit(
            self._write_burst_jpeg,
            left_path,
            save_left,
        )
        right_write = self._writer_pool.submit(
            self._write_burst_jpeg,
            right_path,
            save_right,
        )
        left_write.result()
        right_write.result()

        return self.pair_count

    def _write_burst_jpeg(self, dest_path: Path, bgr_frame: np.ndarray) -> None:
        """
        連射の1枚を JPEG で書く。
        先頭の _ は、左右同時書き出しの内部処理である印。

        Args:
            dest_path (Path): 書き込み先。dest = destination（行き先）の略。
            bgr_frame (np.ndarray): 保存する BGR 画像。すでに左右反転済み。
        """
        # write_jpeg … capture.py の自作関数。配列を JPEG ファイルにする。
        write_jpeg(dest_path, bgr_frame)

    def close(self) -> None:
        """
        左右を書いていたスレッドを止める。
        関数名の close は「閉じる」。連射を終えたあとに1回呼ぶ。

        Note:
            save_pair は両方の書き出し完了を待ってから戻る。
            ここはスレッドの後片付けで、未保存の絵を捨てない。
        """
        # shutdown … ThreadPoolExecutor のメソッド。新しい仕事を受け付けず、動いている仕事の終了を待つ。
        # wait=True … 書き出し中なら、終わるまでここで待つ。
        self._writer_pool.shutdown(wait=True)
