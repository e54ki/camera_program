# =============================================================================
# utils/image_utils.py — 画像の仮画像作成と Qt 変換
# =============================================================================
# 【このファイルの役割】
# OpenCV の BGR 画像を Qt の QPixmap に変えたり、エラー時の仮画像を作ったりする。
# プレビュー用に、上下左右とも端から 45 ピクセルの位置へ線を引き、
# その枠の内側を 4 等分した位置へも、画像の端から端まで届くガイドラインを描く。
# 表示用に画像を左右反転（鏡写し）する処理もここに置く。
# =============================================================================

# --- 変数名の略語メモ ---
# bgr … Blue / Green / Red。OpenCV が扱う色の並び。
# rgb … Red / Green / Blue。Qt が表示用に期待する色の並び。

import cv2  # OpenCV。画像変換・線の描画に使うライブラリ
import numpy as np  # 数値配列（＝画像データ）を扱うためのライブラリ
from PySide6.QtCore import QSize, Qt  # サイズ型と縦横比の定数
from PySide6.QtGui import QImage, QPixmap  # 画面に出す画像・ピクセルマップを扱う
from PySide6.QtWidgets import QLabel  # プレビューを貼るラベル型

from utils.constants import (  # 仮画像サイズ・縦横比・上下トリムの下限
    CAPTURE_ASPECT_HEIGHT,
    CAPTURE_ASPECT_WIDTH,
    MIN_TRIMMED_HEIGHT_PX,
    PLACEHOLDER_HEIGHT,
    PLACEHOLDER_WIDTH,
)

# ガイドラインの色。BGR で明るいシアン（暗い映像でも目立つ）。
# 【慣習ではない】見やすさ優先の表示色。
GUIDELINE_COLOR_BGR = (255, 220, 0)

# 端から 45 ピクセルの枠の内側を、縦・横それぞれ何等分するか。
# 4 なら区切り線が 3 本ずつ入る。線そのものは画像の端まで伸ばす。
# 【慣習ではない】このアプリ用の分割数。
INNER_DIVISIONS = 4

# ガイドラインの線の太さ（ピクセル）。この太さは、下の基準幅の画像での見た目。
GUIDELINE_THICKNESS = 1

# 線の太さの基準になる横幅。この幅なら GUIDELINE_THICKNESS のまま描く。
# FHD のように基準幅より大きい画像はプレビューで縮小されるので、幅に比例して太くしないと線が消える。
# 【慣習ではない】幅 640px の画像で線が約 1px に見える、というこのアプリの基準。
GUIDELINE_THICKNESS_REFERENCE_WIDTH = 640

# 上下左右の端から、ガイドラインまでの距離（ピクセル）。四辺ともこの幅。
# 【慣習ではない】このアプリの位置合わせ用。割合ではなく固定ピクセル。
EDGE_MARGIN_PX = 45

# cv2.flip の第2引数。1 は水平方向（左右）の反転。
# 【慣習】OpenCV では 0＝上下、1＝左右、-1＝上下左右。
FLIP_CODE_HORIZONTAL = 1


def flip_horizontal(bgr_frame: np.ndarray) -> np.ndarray:
    """
    画像を左右反転（鏡に映したように）して返す。
    関数名の flip は「ひっくり返す」、horizontal は「水平方向＝左右」。

    Args:
        bgr_frame (np.ndarray): 左右反転する元の BGR 画像。

    Returns:
        np.ndarray: 左右が入れ替わった新しい BGR 画像（元配列は変更しない）。

    Note:
        カメラ映像を「鏡のように」見たいときに使う。
        ガイドラインは反転後の画像に描くので、線も正しい位置に乗る。
    """
    # flipped_frame … flip（反転）したあとのフレーム。
    # cv2.flip … OpenCV の左右／上下反転関数。
    flipped_frame = cv2.flip(bgr_frame, FLIP_CODE_HORIZONTAL)
    return flipped_frame


def crop_center_to_aspect(
    bgr_frame: np.ndarray,
    aspect_width: int = CAPTURE_ASPECT_WIDTH,
    aspect_height: int = CAPTURE_ASPECT_HEIGHT,
) -> np.ndarray:
    """
    画像の中央を残し、指定した縦横比にする。引き伸ばさない。
    関数名の crop は「切り出す」、center は「中央」、aspect は「縦横比」。

    Args:
        bgr_frame (np.ndarray): 切り出す元の BGR 画像。
        aspect_width (int): 縦横比の横。16:9 なら 16。
        aspect_height (int): 縦横比の縦。16:9 なら 9。

    Returns:
        np.ndarray: 指定比の BGR 画像。もともとその比なら、元の配列をそのまま返す。

    Note:
        横が余るときは左右を、縦が余るときは上下を、同じ幅だけ削る。
    """
    # frame_height / frame_width … 元画像の縦・横ピクセル数。
    frame_height, frame_width = bgr_frame.shape[:2]
    if frame_height <= 0 or frame_width <= 0 or aspect_height <= 0 or aspect_width <= 0:
        return bgr_frame

    # target_aspect … 欲しい横÷縦。16:9 なら約 1.778。
    target_aspect = aspect_width / aspect_height
    # current_aspect … いまの画像の横÷縦。
    current_aspect = frame_width / frame_height
    # すでに同じ比なら切り出さない。0.01 は、1% 以内の差を「同じ」とみなす幅。
    if abs(current_aspect - target_aspect) < 0.01:
        return bgr_frame

    if current_aspect > target_aspect:
        # cropped_width … 残す横幅。縦はそのままで、16:9 になる幅。
        cropped_width = int(round(frame_height * target_aspect))
        cropped_width = max(1, min(cropped_width, frame_width))
        # origin_x … 残す範囲の左端。左右を同じだけ削って中央を残す。
        origin_x = (frame_width - cropped_width) // 2
        cropped_frame = bgr_frame[:, origin_x:origin_x + cropped_width]
    else:
        # cropped_height … 残す縦幅。横はそのままで、16:9 になる高さ。
        cropped_height = int(round(frame_width / target_aspect))
        cropped_height = max(1, min(cropped_height, frame_height))
        # origin_y … 残す範囲の上端。上下を同じだけ削って中央を残す。
        origin_y = (frame_height - cropped_height) // 2
        cropped_frame = bgr_frame[origin_y:origin_y + cropped_height, :]

    # ascontiguousarray … numpy の関数。メモリが飛び飛びなら連続した配列にコピーする。
    # 横を削った切り出しは飛び飛びになり、OpenCV の保存が失敗することがある。
    return np.ascontiguousarray(cropped_frame)


def crop_top_bottom(
    bgr_frame: np.ndarray,
    top_px: int,
    bottom_px: int,
) -> np.ndarray:
    """
    画像の上端と下端だけを指定ピクセル数だけ削る。左右は触らない。
    関数名の crop は「切り出す」、top は「上」、bottom は「下」。

    Args:
        bgr_frame (np.ndarray): 切り出す元の BGR 画像。
        top_px (int): 上から削る量（ピクセル）。px = pixel。0 以下なら上は削らない。
        bottom_px (int): 下から削る量（ピクセル）。0 以下なら下は削らない。

    Returns:
        np.ndarray: 上下を削った BGR 画像。削る量 0 なら元の配列をそのまま返す。

    Note:
        上＋下が大きすぎて残りが MIN_TRIMMED_HEIGHT_PX を下回るときは、
        残る高さをその下限に合わせて、上下の削る量を同じ割合で減らす。
        16:9 用の定数は変えず、このあと縦横比は横長寄りになることがある。
    """
    # frame_height / frame_width … 元画像の縦・横ピクセル数。
    frame_height, frame_width = bgr_frame.shape[:2]
    if frame_height <= 0 or frame_width <= 0:
        return bgr_frame

    # safe_top_px / safe_bottom_px … 0 未満を 0 にした削る量。safe は「安全な範囲」。
    # max / int … 組み込み関数。下限を 0 にし、整数にする。
    safe_top_px = max(0, int(top_px))
    safe_bottom_px = max(0, int(bottom_px))
    if safe_top_px == 0 and safe_bottom_px == 0:
        return bgr_frame

    # requested_trim … 上下あわせて削りたい量。requested は「要求された」。
    requested_trim = safe_top_px + safe_bottom_px
    # max_trim … 下限の高さを残したときに削れる最大量。
    max_trim = max(0, frame_height - MIN_TRIMMED_HEIGHT_PX)
    if max_trim <= 0:
        return bgr_frame

    if requested_trim > max_trim:
        # scale … 削りすぎ防止の縮小率。scale は「倍率」。
        scale = max_trim / float(requested_trim)
        # round … 組み込み関数。四捨五入して整数にする。
        safe_top_px = int(round(safe_top_px * scale))
        safe_bottom_px = int(round(safe_bottom_px * scale))
        # 四捨五入のズレで下限を割らないよう、もう一度抑える。
        if safe_top_px + safe_bottom_px > max_trim:
            safe_bottom_px = max(0, max_trim - safe_top_px)

    # end_y … 残す範囲の下端（この行は含まない）。Python のスライスは終端 exclusive。
    end_y = frame_height - safe_bottom_px
    if end_y <= safe_top_px:
        return bgr_frame

    # cropped_frame … 上下だけ削った画像。左右の列はそのまま。
    cropped_frame = bgr_frame[safe_top_px:end_y, :]
    # ascontiguousarray … 保存や OpenCV 用に、メモリを連続した配列へそろえる。
    return np.ascontiguousarray(cropped_frame)


def resize_bgr_to_fit(
    bgr_frame: np.ndarray,
    max_width: int,
    max_height: int,
    fast_preview: bool = False,
) -> np.ndarray:
    """
    縦横比を保ったまま、指定した枠に収まる大きさへ縮小する。
    関数名の resize は「大きさを変える」、fit は「枠に収める」。

    Args:
        bgr_frame (np.ndarray): 縮小する元の BGR 画像。
        max_width (int): 収めてよい最大の幅（ピクセル）。
        max_height (int): 収めてよい最大の高さ（ピクセル）。
        fast_preview (bool): True なら速さ優先の縮小。プレビューの遅れを減らす。
            fast は「速い」、preview は「確認用表示」。

    Returns:
        np.ndarray: 枠に収まった BGR 画像。元がすでに小さいときは、元の配列をそのまま返す。

    Note:
        プレビュー用。保存する JPEG は、この縮小前の画像を使う。
    """
    # frame_height / frame_width … 元画像の縦・横。
    frame_height, frame_width = bgr_frame.shape[:2]
    # fit_width / fit_height … 1 未満だと割れないので、最低 1 にする。fit は「収める枠」。
    fit_width = max(1, int(max_width))
    fit_height = max(1, int(max_height))
    if frame_height <= 0 or frame_width <= 0:
        return bgr_frame

    # shrink_scale … 幅と高さのどちらも枠に入る、小さい方の縮小率。1 以上なら縮小しない。
    shrink_scale = min(fit_width / frame_width, fit_height / frame_height)
    if shrink_scale >= 1.0:
        return bgr_frame

    # fitted_width / fitted_height … 縮小後の横・縦。比は元のまま。
    fitted_width = max(1, int(round(frame_width * shrink_scale)))
    fitted_height = max(1, int(round(frame_height * shrink_scale)))
    # resize_interpolation … 縮小の仕方。INTER_LINEAR は速い。INTER_AREA はきれいだが 4K だと遅い。
    # interpolation は「補間＝間の画素の作り方」。
    if fast_preview:
        resize_interpolation = cv2.INTER_LINEAR
    else:
        resize_interpolation = cv2.INTER_AREA
    # cv2.resize … OpenCV の関数。大きさを変えた新しい画像を返す。
    return cv2.resize(
        bgr_frame,
        (fitted_width, fitted_height),
        interpolation=resize_interpolation,
    )


def edge_margin_for_width(source_width: int, drawn_width: int) -> int:
    """
    元画像での端からの 45 ピクセルを、縮小後の幅に合わせたピクセル数にする。
    関数名の edge は「端」、margin は「余白」、width は「幅」。

    Args:
        source_width (int): 縮小前の画像の幅。source は「元」。
        drawn_width (int): 線を描く画像の幅。drawn は「描く対象」。

    Returns:
        int: 縮小画像上での余白ピクセル。最低 1。
    """
    if source_width <= 0 or drawn_width <= 0:
        return EDGE_MARGIN_PX
    # scaled_margin … 幅の比を掛けた余白。縮小しても、元画像の 45 ピクセルと同じ位置になる。
    scaled_margin = int(round(EDGE_MARGIN_PX * drawn_width / source_width))
    return max(1, scaled_margin)


def draw_guidelines(
    bgr_frame: np.ndarray,
    margin_px: int | None = None,
) -> np.ndarray:
    """
    上下左右とも、端から 45 ピクセルの位置に線を引く。
    その枠の内側を 4 等分した位置にも、端から端までの線を描く。
    関数名の draw は「描く」、guidelines は「ガイドライン＝位置合わせの目安線」。

    線の位置は「端から 45 ピクセルの枠」と「その内側の 4 等分」。
    どの線も画像の端から端まで伸ばす（枠の内側で止めない）。

    Args:
        bgr_frame (np.ndarray): ガイドラインを重ねる元の BGR 画像。
        margin_px (int | None): 端から線までのピクセル。省略すると EDGE_MARGIN_PX（45）。
            縮小プレビューでは、元画像の 45 ピクセル相当の短い値を渡す。

    Returns:
        np.ndarray: 端から端までのガイドラインを描いた新しい BGR 画像（元画像は変更しない）。
    """
    # guided_frame … ガイドラインを描くためのコピー。guidelines を略して guided。
    guided_frame = bgr_frame.copy()

    # frame_height / frame_width … 画像の縦・横ピクセル数。
    frame_height, frame_width = guided_frame.shape[:2]

    # margin_x … 左端・右端から内側へ入る横方向のピクセル数。margin は「余白」。
    # 省略時は 45。プレビューでは縮小後の幅に合わせた値を受け取る。
    if margin_px is None:
        margin_x = EDGE_MARGIN_PX
    else:
        margin_x = max(0, int(margin_px))
    # 線が画像の外に出ないよう、幅の内側に収める。
    margin_x = min(margin_x, max(0, (frame_width // 2) - 1))
    # margin_y … 上端・下端から内側へ入る縦方向のピクセル数。左右と同じ。
    margin_y = min(margin_x, max(0, (frame_height // 2) - 1))

    # inner_left / inner_right … 端から 45 ピクセルの左端・右端。このあいだを 4 等分する。
    inner_left = margin_x
    inner_right = (frame_width - 1) - margin_x
    # inner_top / inner_bottom … 左右と同じ 45 ピクセルだけ入った上端・下端。
    inner_top = margin_y
    inner_bottom = (frame_height - 1) - margin_y

    # line_thickness … この画像に描く線の太さ（ピクセル）。
    # 幅が基準より大きいほど太くし、縮小プレビューでも線が残るようにする。
    # round … 組み込み関数。四捨五入して整数にする。max … 組み込み関数。大きい方を返す。
    line_thickness = max(
        GUIDELINE_THICKNESS,
        int(round(frame_width * GUIDELINE_THICKNESS / GUIDELINE_THICKNESS_REFERENCE_WIDTH)),
    )

    # --- 端から 45 ピクセルの枠（左右の縦線・上下の横線）。画面の端まで引く ---
    for line_x in (inner_left, inner_right):
        cv2.line(
            guided_frame,
            (line_x, 0),
            (line_x, frame_height - 1),
            GUIDELINE_COLOR_BGR,
            line_thickness,
            cv2.LINE_AA,
        )
    for line_y in (inner_top, inner_bottom):
        cv2.line(
            guided_frame,
            (0, line_y),
            (frame_width - 1, line_y),
            GUIDELINE_COLOR_BGR,
            line_thickness,
            cv2.LINE_AA,
        )

    # inner_width / inner_height … 端から 45 ピクセルの枠の内側の幅・高さ。
    inner_width = inner_right - inner_left
    inner_height = inner_bottom - inner_top

    # --- 中の線: 枠の内側を INNER_DIVISIONS 等分した位置。線は端から端まで ---
    # division_index … 何本目の区切りか（1, 2, 3。4 等分なので線は 3 本）。
    for division_index in range(1, INNER_DIVISIONS):
        # line_x … 内側の左端から、幅を等分した位置。
        line_x = inner_left + (inner_width * division_index) // INNER_DIVISIONS
        # 縦線は上端 (y=0) から下端まで。枠の内側では止めない。
        cv2.line(
            guided_frame,
            (line_x, 0),
            (line_x, frame_height - 1),
            GUIDELINE_COLOR_BGR,
            line_thickness,
            cv2.LINE_AA,
        )
        # line_y … 内側の上端から、高さを等分した位置。
        line_y = inner_top + (inner_height * division_index) // INNER_DIVISIONS
        # 横線は左端 (x=0) から右端まで。
        cv2.line(
            guided_frame,
            (0, line_y),
            (frame_width - 1, line_y),
            GUIDELINE_COLOR_BGR,
            line_thickness,
            cv2.LINE_AA,
        )

    return guided_frame


def make_placeholder_bgr(message: str) -> np.ndarray:
    """
    カメラが使えないとき表示する仮画像（BGR）を作る。
    関数名の placeholder（プレースホルダ）は「仮置きの枠」という意味。
    bgr は Blue/Green/Red の色順（OpenCV 標準）。

    Args:
        message (str): 画像の中央付近に書く短い説明文。

    Returns:
        np.ndarray: 形状 (高さ, 幅, 3) の BGR 画像。
    """
    # 「仮置き用（placeholder）」＋「画像（image）」。暗い灰色のキャンバス。
    placeholder_image = np.zeros((PLACEHOLDER_HEIGHT, PLACEHOLDER_WIDTH, 3), dtype=np.uint8)
    placeholder_image[:] = (40, 40, 40)  # BGR で暗いグレー一色に塗る

    # putText … 画像に文字を描く OpenCV 関数。
    # 座標 (40, 240) は左寄せ・だいたい中央の高さ。
    cv2.putText(
        placeholder_image,
        message,
        (40, 240),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (200, 200, 200),
        2,
        cv2.LINE_AA,
    )
    return placeholder_image


def bgr_to_qpixmap(bgr_frame: np.ndarray) -> QPixmap:
    """
    OpenCV の BGR 画像を、Qt が表示できる QPixmap に変換する。
    関数名は「BGR → QPixmap」の変換であることが一目で分かるようにした。

    Args:
        bgr_frame (np.ndarray): OpenCV が返す BGR 並びの画像配列。

    Returns:
        QPixmap: QLabel などにそのまま setPixmap できる画像。

    Note:
        Qt は RGB 順を期待するため、必ず cvtColor で並びを入れ替える。
    """
    # rgb_frame … BGR から RGB に並べ替えた表示用フレーム。
    rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)

    # frame_height / frame_width … 画像の縦・横のピクセル数。
    # shape は (高さ, 幅, チャンネル数) の順。
    frame_height, frame_width, _ = rgb_frame.shape

    # bytes_per_line … 1行あたりのバイト数。幅 × 色3チャネル。
    bytes_per_line = frame_width * 3

    # QImage … Qt の生画像。copy() してから QPixmap にしないと、
    # numpy 配列が消えた瞬間に表示が壊れることがある。
    q_image = QImage(
        rgb_frame.data,
        frame_width,
        frame_height,
        bytes_per_line,
        QImage.Format.Format_RGB888,
    ).copy()

    return QPixmap.fromImage(q_image)


def set_label_pixmap_fitted(
    label: QLabel,
    pixmap: QPixmap,
    max_size: QSize,
) -> None:
    """
    画像を max_size に収まるよう縮小し、ラベル枠をその画像サイズに合わせる。
    関数名の fitted は「ぴったり合わせた」。
    ラベルより画像の方が小さいときの余白（黒縁・白縁）を出さないために使う。

    Args:
        label (QLabel): 映像を貼るラベル。
        pixmap (QPixmap): 表示する元画像。
        max_size (QSize): 収めてよい最大サイズ（ホスト領域など）。
            max は「最大」、size は「大きさ」。
    """
    # usable_width / usable_height … 実際に使える幅・高さ（1未満は描画できない）。
    usable_width = max(1, max_size.width())
    usable_height = max(1, max_size.height())

    # すでに枠へ収まる大きさなら、Qt でもう一度なめらか縮小しない（CPU を使わない）。
    if (
        pixmap.width() <= usable_width
        and pixmap.height() <= usable_height
        and (pixmap.width() == usable_width or pixmap.height() == usable_height)
    ):
        label.setFixedSize(pixmap.size())
        label.setPixmap(pixmap)
        label.setText("")
        return

    # scaled_pixmap … 縦横比を保ったまま usable 領域に収めた画像。
    scaled_pixmap = pixmap.scaled(
        usable_width,
        usable_height,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

    # ラベル自体を画像と同じ大きさにし、余白がラベル内に出ないようにする。
    label.setFixedSize(scaled_pixmap.size())
    label.setPixmap(scaled_pixmap)
    label.setText("")
