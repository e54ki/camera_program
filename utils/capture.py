# =============================================================================
# utils/capture.py — 撮影画像の保存
# =============================================================================
# 【このファイルの役割】
# 撮った画像を captures フォルダへ JPEG として保存する。
# ライブ映像の取り込み自体は camera_worker.py が担当する。
#
# 【なぜこの作り方？】
# 保存先の決め方とファイル書き出しを、画面のボタン処理から分けておく。
# 画面側は「この画像を left か right のフォルダへ保存して」と頼むだけで済む。
# =============================================================================

# --- 変数名の略語メモ ---
# dest … destination（デスティネーション）の略。書き込み先。
# bgr … Blue / Green / Red。OpenCV が扱う色の並び。
# jpeg … Joint Photographic Experts Group。保存する画像形式。

from datetime import datetime  # 撮影時刻を日時フォルダ名に入れるための標準ライブラリ
from pathlib import Path  # ファイルやフォルダのパス操作を直感的に行うための標準ライブラリ

import cv2  # OpenCV。画像配列を JPEG ファイルへ書き出すために使うライブラリ
import numpy as np  # 数値配列（＝画像データ）を扱うためのライブラリ

from utils.constants import CAPTURES_DIR_NAME, JPEG_QUALITY  # 保存先フォルダ名と JPEG の品質

# --- 保存先の形 ---
# 単射: captures/single/<日時>/left.jpg と right.jpg
# 連射: captures/burst/<日時>/left/0001.jpg … と right/0001.jpg …


def get_captures_dir() -> Path:
    """
    撮影画像の保存フォルダ（captures）のパスを返す。
    無ければ作成する。
    関数名の get は「取得する」、captures は「撮影した画像たち」、dir は directory（フォルダ）。

    Returns:
        Path: プロジェクト直下の captures フォルダへのパス。
    """
    # project_dir … このファイル（utils/capture.py）から見て親の親＝プロジェクト直下。
    # Path(__file__).resolve() … このスクリプトの絶対パス。
    # .parent … 1つ上のフォルダ（utils）。もう一度 .parent でプロジェクト直下。
    project_dir = Path(__file__).resolve().parent.parent

    # captures_dir … 撮影画像を置くフォルダ。captures = 撮影物たち。
    captures_dir = project_dir / CAPTURES_DIR_NAME

    # mkdir … Path のメソッド。フォルダを作る。
    # exist_ok=True なら既にあってもエラーにしない。
    captures_dir.mkdir(parents=True, exist_ok=True)
    return captures_dir


def make_session_dir(mode_dir_name: str) -> Path:
    """
    captures/<モード>/<日時> のフォルダを作り、そのパスを返す。
    関数名の make は「作る」、session は「1回分の撮影作業」、dir は directory（フォルダ）。

    Args:
        mode_dir_name (str): モード別フォルダの名前。
            SINGLE_DIR_NAME（"single"）か BURST_DIR_NAME（"burst"）。
            mode は「方式・モード」。

    Returns:
        Path: 作った日時フォルダのパス（例: captures/burst/20250928_182600）。
            中の left / right は作らない。作るのは呼び出し側。

    Note:
        日時は秒まで。同じ秒にもう一度撮ると同じフォルダを使い、
        同じ名前のファイルは上書きされる。
    """
    # session_stamp … この撮影の開始時刻をフォルダ名用の文字列にしたもの。
    # stamp は「刻印」。datetime.now() … datetime クラスのメソッド。いまの日時を返す。
    # .strftime(...) … 日時のメソッド。指定した形の文字列にする（str + format + time）。
    # %Y%m%d_%H%M%S … 年月日_時分秒（例: 20250928_182600）。
    session_stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # session_dir … captures/<モード>/<日時>。
    # get_captures_dir … このファイルの自作関数。captures のパスを返す。
    session_dir = get_captures_dir() / mode_dir_name / session_stamp
    # parents=True … 途中の <モード> フォルダが無ければそれも作る。
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def write_jpeg(dest_path: Path, bgr_frame: np.ndarray) -> None:
    """
    BGR 画像を JPEG ファイルとして書き出す。
    関数名の write は「書き出す」、jpeg は画像形式の名前（拡張子 .jpg）。

    Args:
        dest_path (Path): 書き込み先。dest = destination（行き先）の略。
            拡張子は .jpg にする。
        bgr_frame (np.ndarray): 保存する BGR 画像。
            bgr = Blue / Green / Red。

    Note:
        品質は JPEG_QUALITY。画素を完全には残さない（非可逆＝戻せない圧縮）。
        見た目の差は小さいが、ファイルは PNG より小さい。
    """
    # imwrite_params … cv2.imwrite に渡す品質の指定。params = parameters（設定値）。
    imwrite_params = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]
    # cv2.imwrite … OpenCV の関数。画像配列をファイルとして書き出す。
    # str(...) … Path を OpenCV が受け取れる文字列にする組み込み関数。
    cv2.imwrite(str(dest_path), bgr_frame, imwrite_params)


def save_shot_image(
    bgr_frame: np.ndarray,
    session_dir: Path,
    side_label: str,
) -> Path:
    """
    撮影した BGR 画像を、日時フォルダの直下に left.jpg か right.jpg として保存する。
    関数名の save は「保存する」、shot は「撮った1枚」、image は「画像」。

    Args:
        bgr_frame (np.ndarray): 保存する BGR 画像。
            bgr = Blue / Green / Red。
        session_dir (Path): make_session_dir で作った日時フォルダ。
            例: captures/single/20250928_180612
        side_label (str): ファイル名（拡張子なし）。"left"（左カメラ）か "right"（右カメラ）。
            side は「側」、label は「ラベル＝印」。

    Returns:
        Path: 保存先ファイルのフルパス。

    Note:
        ファイル名例: captures/single/20250928_180612/left.jpg
                      captures/single/20250928_180612/right.jpg
        単射は左右1枚ずつなので、left / right のサブフォルダは作らない。
        日時フォルダは make_session_dir が作成済み。
    """
    # dest_path … 書き込み先ファイルのパス。dest = destination（行き先）の略。
    # 日時フォルダの直下に、side_label をそのままファイル名にして置く。
    dest_path = session_dir / f"{side_label}.jpg"

    # write_jpeg … このファイルの自作関数。配列を JPEG ファイルにする。
    write_jpeg(dest_path, bgr_frame)
    return dest_path
