# =============================================================================
# utils/__init__.py — 共通部品の入り口
# =============================================================================
# 【このファイルの役割】
# 撮影アプリが使う部品を、utils パッケージからまとめて import できるようにする。
#
# 【なぜ tools と分けないのか】
# 以前は tools（カメラ操作）と utils（計算や型）に分けていた。
# カメラ一覧は utils、取り込みは tools、と境界が揃っていなかった。
# ファイル数が少ないので、共通部品は utils ひとつにまとめている。
#
# 【中にあるもの】
# camera_list.py   … USBカメラの検出
# camera_worker.py … ライブ映像の取り込み
# capture.py       … 静止画の保存先と JPEG 書き出し
# burst_saver.py   … 左右ペアの連射保存
# image_utils.py   … 反転・ガイドライン・画面表示用の変換
# models.py        … カメラ情報の箱
# constants.py     … 間隔や連射 FPS などの定数
# =============================================================================

from utils.burst_saver import BurstPairSession
from utils.camera_list import list_usb_cameras
from utils.camera_worker import CameraWorker
from utils.capture import get_captures_dir, make_session_dir, save_shot_image
from utils.image_utils import (
    bgr_to_qpixmap,
    crop_top_bottom,
    draw_guidelines,
    flip_horizontal,
    make_placeholder_bgr,
)
from utils.models import UsbCameraInfo

__all__ = [
    "UsbCameraInfo",
    "BurstPairSession",
    "CameraWorker",
    "list_usb_cameras",
    "get_captures_dir",
    "make_session_dir",
    "save_shot_image",
    "make_placeholder_bgr",
    "bgr_to_qpixmap",
    "crop_top_bottom",
    "draw_guidelines",
    "flip_horizontal",
]
