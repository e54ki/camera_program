# =============================================================================
# launcher/update_info.py — アップデート結果メモの読み書き
# =============================================================================
# 【このファイルの役割】
# bat → launcher.apply_update が取り込んだ更新の「ユーザー向け説明」を一時ファイルに残す。
# main.py が起動直後にそれを読んでポップアップ表示し、読んだら消す。
#
# 【なぜこの作り方？】
# 更新処理はアプリ起動前（bat）で行い、GUI のポップアップは Qt 起動後に出す。
# プロセスが分かれるので、一時ファイルで「さっき更新したよ」を受け渡す。
#
# 【実行タイミング】
# launcher.apply_update が書いて、main.py が読んで消す。
# =============================================================================

# --- 変数名の略語メモ ---
# json … JavaScript Object Notation。メモをテキストで残す形式。

import json  # 更新メモをテキストファイルへ読み書きするための標準ライブラリ
from datetime import datetime  # いつ更新したかをメモに残すための標準ライブラリ
from pathlib import Path  # ファイルやフォルダのパス操作を直感的に行うための標準ライブラリ

from utils.constants import UPDATE_NOTES_FILE_NAME  # 更新メモのファイル名


def get_project_dir() -> Path:
    """
    camera_program フォルダ（このアプリの直下）のパスを返す。
    関数名の get は「取得する」、project は「このアプリ」、dir は directory（フォルダ）。

    Returns:
        Path: main.py や start_camera.bat があるフォルダ。
    """
    # Path(__file__).resolve().parent … このファイルがある launcher/。
    # .parent をもう一度 … camera_program（プロジェクト直下）。
    return Path(__file__).resolve().parent.parent


def get_launcher_dir() -> Path:
    """
    launcher フォルダのパスを返す。
    関数名の get は「取得する」、launcher は「起動用部品の置き場」。

    Returns:
        Path: UPDATE_NOTICE.txt など起動用ファイルがあるフォルダ。
    """
    return Path(__file__).resolve().parent


def get_update_notes_path() -> Path:
    """
    更新メモファイルのフルパスを返す。
    関数名の get は「取得する」、update notes は「更新内容のメモ」、path は「道筋」。

    Returns:
        Path: 例: camera_program/.update_notes.json（プロジェクト直下）。
    """
    return get_project_dir() / UPDATE_NOTES_FILE_NAME


def save_update_notes(body: str) -> Path:
    """
    ユーザー向けの更新説明文を JSON ファイルへ書き出す。
    関数名の save は「保存する」、update notes は「更新内容のメモ」。

    Args:
        body (str): ポップアップに出す本文。変更の前後が分かる短い説明。
            body は「本文」。

    Returns:
        Path: 書き出したファイルのパス。
    """
    # notes_path … 書き込み先。notes は「メモ」。
    notes_path = get_update_notes_path()

    # payload … ファイルに入れる中身一式。payload は「積み荷＝送るデータ」。
    payload = {
        # isoformat … datetime のメソッド。日付時刻を国際的な文字列にする。
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "body": body,
    }

    # write_text … Path のメソッド。テキストをファイルへ書く。
    notes_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return notes_path


def load_update_notes() -> dict | None:
    """
    更新メモファイルを読んで辞書にする。無ければ None。
    関数名の load は「読み込む」。

    Returns:
        dict | None: メモの中身。ファイルが無い／壊れているときは None。
    """
    notes_path = get_update_notes_path()
    if not notes_path.exists():
        return None

    try:
        payload = json.loads(notes_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(payload, dict):
        return None
    return payload


def clear_update_notes() -> None:
    """
    更新メモファイルを削除する。
    関数名の clear は「消して空にする」。
    ポップアップを出したあとに呼び、次回起動で再表示しないようにする。
    """
    notes_path = get_update_notes_path()
    if notes_path.exists():
        notes_path.unlink()


def format_update_popup_text(notes: dict) -> str:
    """
    ポップアップに出す本文を返す。
    関数名の format は「整形する」、popup text は「吹き出し用の文章」。

    Args:
        notes (dict): load_update_notes が返した辞書。

    Returns:
        str: QMessageBox に渡すテキスト。更新説明だけ（履歴名などは出さない）。
    """
    # body … ユーザー向けの説明文。
    body = str(notes.get("body") or "").strip()
    if body:
        return body
    return "アプリを最新の内容に更新しました。"
