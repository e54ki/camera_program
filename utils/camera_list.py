# =============================================================================
# utils/camera_list.py — USB実カメラの検出
# =============================================================================
# 【このファイルの役割】
# DirectShow / WMI でカメラ一覧を取り、仮想・IR・Webcam を除いたUSB実機だけ返す。
# =============================================================================

# --- 変数名の略語メモ ---
# pnp … Plug and Play。Windows が機器を認識する仕組みの名前。
# idx … index（インデックス）の略。カメラ番号。

import win32com.client  # Windows の COM / WMI を Python から呼ぶためのライブラリ（pywin32）
from pygrabber.dshow_graph import FilterGraph  # DirectShow のカメラ名一覧を取るライブラリ

from utils.constants import (  # 除外キーワードなどの定数
    IR_NAME_KEYWORDS,
    VIRTUAL_NAME_KEYWORDS,
    WEBCAM_NAME_KEYWORDS,
)
from utils.models import UsbCameraInfo  # USBカメラ1台分の情報箱


def list_directshow_device_names() -> list[str]:
    """
    DirectShow が認識している映像入力デバイス名を、OpenCV と同じ順番で返す。
    関数名の list は「一覧する」、directshow は Windows の古い映像API名、
    device names は機器の名前たち、という意味。

    Returns:
        list[str]: カメラ名のリスト。順番がそのまま OpenCV の CAP_DSHOW 番号になる。

    Note:
        カメラを実際に open しないので、NVIDIA 仮想カメラの長いログが出にくい。
    """
    # filter_graph … DirectShow のフィルタグラフ（機器をつなぐ仕組み）を扱うオブジェクト。
    filter_graph = FilterGraph()
    # device_names … 入力デバイス（カメラ）の表示名一覧。
    device_names = filter_graph.get_input_devices()
    return list(device_names)


def list_usb_camera_friendly_names() -> set[str]:
    """
    Windows の PnP（機器認識）から、USB接続のカメラ表示名だけを集める。
    friendly name（フレンドリーネーム）は「人が読みやすい名前」という意味。

    Returns:
        set[str]: USB\\ で始まる InstanceId を持つ Camera クラス機器の名前集合。

    Note:
        仮想カメラは多くが USB\\ ではなく ROOT\\ や SWD\\ になるため、ここで弾ける。
    """
    # wmi_service … WMI（Windows Management Instrumentation）への接続。
    # 機器一覧を問い合わせるための窓口。
    wmi_service = win32com.client.GetObject("winmgmts:")

    # query … 「Camera クラスの PnP 機器を全部ください」という問い合わせ文。
    query = "SELECT Name, DeviceID, PNPClass FROM Win32_PnPEntity WHERE PNPClass='Camera'"

    # usb_names … USB接続だと確認できたカメラ名を入れる集合（重複を自動で除く）。
    usb_names: set[str] = set()

    for device in wmi_service.ExecQuery(query):
        # device_id … 例: USB\\VID_xxxx&PID_yyyy\\... のような機器ID文字列。
        device_id = str(device.DeviceID or "")
        # friendly_name … 「4K USB Camera」のような表示名。
        friendly_name = str(device.Name or "").strip()

        # USB\\ で始まるものだけを「USB接続の実カメラ」とみなす。
        if device_id.upper().startswith("USB\\") and friendly_name:
            usb_names.add(friendly_name)

    return usb_names


def is_virtual_camera_name(device_name: str) -> bool:
    """
    デバイス名が仮想カメラっぽいかどうかを判定する。
    関数名の is_ は「〜かどうか？」を返す真偽値関数の定番接頭辞。

    Args:
        device_name (str): DirectShow が出すカメラ名。

    Returns:
        bool: 仮想カメラなら True、そうでなければ False。
    """
    # lowered_name … 大文字小文字の差を無視するため小文字にそろえた名前。
    lowered_name = device_name.lower()
    for keyword in VIRTUAL_NAME_KEYWORDS:
        if keyword in lowered_name:
            return True
    return False


def is_ir_camera_name(device_name: str) -> bool:
    """
    デバイス名が IR（赤外線）カメラかどうかを判定する。

    Args:
        device_name (str): DirectShow が出すカメラ名。

    Returns:
        bool: IRカメラなら True。
    """
    # lowered_name … 比較用に小文字化した名前。
    lowered_name = device_name.lower()
    for keyword in IR_NAME_KEYWORDS:
        if keyword in lowered_name:
            return True
    return False


def is_webcam_name(device_name: str) -> bool:
    """
    デバイス名が Webcam（多くはノートPC内蔵カメラ）かどうかを判定する。
    関数名の is_webcam_name は「Webcam という名前か？」という意味。

    Args:
        device_name (str): DirectShow が出すカメラ名。

    Returns:
        bool: Webcam 扱いで除外すべきなら True。
    """
    # lowered_name … 大文字小文字を無視するための小文字名。
    lowered_name = device_name.lower()
    for keyword in WEBCAM_NAME_KEYWORDS:
        if keyword in lowered_name:
            return True
    return False


def list_usb_cameras() -> list[UsbCameraInfo]:
    """
    外付けUSB実カメラだけを、OpenCV で開ける番号つきで返す。
    仮想カメラ・IRカメラ・Webcam（内蔵寄り）は除外する。

    Returns:
        list[UsbCameraInfo]: 使えるUSBカメラの一覧。無いときは空リスト。

    Note:
        DirectShow の並び＝OpenCV CAP_DSHOW の index、という前提で番号を付ける。
        さらに WMI 上で USB\\ の名前と一致するものだけ残す。
    """
    # dshow_names … DirectShow 順の全カメラ名（仮想含む）。
    dshow_names = list_directshow_device_names()
    # usb_friendly_names … PnP で USB と確認できた表示名の集合。
    usb_friendly_names = list_usb_camera_friendly_names()

    # usb_cameras … 最終的に UI へ渡すUSBカメラ一覧。
    usb_cameras: list[UsbCameraInfo] = []

    # name_counts … 同じ表示名が何台あるか数える辞書（重複名の区別用）。
    # counts は count（数え）の複数形。
    name_counts: dict[str, int] = {}
    for device_name in dshow_names:
        name_counts[device_name] = name_counts.get(device_name, 0) + 1

    # seen_name_counts … 「この名前は今まで何台目か」を追う辞書。
    # seen は「すでに見た」。
    seen_name_counts: dict[str, int] = {}

    for camera_index, device_name in enumerate(dshow_names):
        if is_virtual_camera_name(device_name):
            continue
        if is_ir_camera_name(device_name):
            continue
        if is_webcam_name(device_name):
            continue
        # PnP の USB 一覧に名前が無いものは、仮想や別バスの可能性が高いので除外。
        if device_name not in usb_friendly_names:
            continue

        # occurrence … 同じ名前のうち何台目か（1始まり）。occurrence＝出現。
        seen_name_counts[device_name] = seen_name_counts.get(device_name, 0) + 1
        occurrence = seen_name_counts[device_name]

        # display_name … パネル見出しに出す名前。同名が複数なら番号を付ける。
        if name_counts[device_name] >= 2:
            display_name = f"{device_name} #{occurrence}"
        else:
            display_name = device_name

        usb_cameras.append(UsbCameraInfo(index=camera_index, name=display_name))

    return usb_cameras
