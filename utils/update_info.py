# =============================================================================
# utils/update_info.py — アップデート結果メモの読み書き
# =============================================================================
# 【このファイルの役割】
# bat → apply_update.py が GitHub（origin）から取り込んだ更新の要約をファイルに残す。
# main.py が起動直後にそれを読んでポップアップ表示し、読んだら消す。
#
# 【なぜこの作り方？】
# 更新処理はアプリ起動前（bat）で行い、GUI のポップアップは Qt 起動後に出す。
# プロセスが分かれるので、一時ファイルで「さっき更新したよ」を受け渡す。
#
# 【実行タイミング】
# apply_update.py が書いて、main.py が読んで消す。
# =============================================================================

# --- 変数名の略語メモ ---
# dest … destination（行き先）の略。書き込み先。
# json … JavaScript Object Notation。設定やメモをテキストで残す形式。

import json  # 更新メモをテキストファイルへ読み書きするための標準ライブラリ
from datetime import datetime  # いつ更新したかをメモに残すための標準ライブラリ
from pathlib import Path  # ファイルやフォルダのパス操作を直感的に行うための標準ライブラリ

from utils.constants import UPDATE_NOTES_FILE_NAME  # 更新メモのファイル名


def get_project_dir() -> Path:
    """
    camera_program フォルダ（このアプリの直下）のパスを返す。
    関数名の get は「取得する」、project は「このアプリ」、dir は directory（フォルダ）。

    Returns:
        Path: main.py や apply_update.py があるフォルダ。
    """
    # Path(__file__).resolve() … このスクリプトの絶対パス。
    # .parent … utils。もう一度 .parent で camera_program。
    return Path(__file__).resolve().parent.parent


def get_update_notes_path() -> Path:
    """
    更新メモファイルのフルパスを返す。
    関数名の get は「取得する」、update notes は「更新内容のメモ」、path は「道筋」。

    Returns:
        Path: 例: camera_program/.update_notes.json
    """
    return get_project_dir() / UPDATE_NOTES_FILE_NAME


def save_update_notes(
    messages: list[str],
    from_commit: str,
    to_commit: str,
) -> Path:
    """
    反映した更新内容を JSON ファイルへ書き出す。
    関数名の save は「保存する」、update notes は「更新内容のメモ」。

    Args:
        messages (list[str]): コミット見出しなど、ユーザーに見せる行のリスト。
        from_commit (str): 更新前のコミット短いハッシュ。
        to_commit (str): 更新後のコミット短いハッシュ。

    Returns:
        Path: 書き出したファイルのパス。
    """
    # notes_path … 書き込み先。notes は「メモ」。
    notes_path = get_update_notes_path()

    # payload … ファイルに入れる中身一式。payload は「積み荷＝送るデータ」。
    payload = {
        # isoformat … datetime のメソッド。日付時刻を国際的な文字列にする。
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "from_commit": from_commit,
        "to_commit": to_commit,
        "messages": messages,
    }

    # write_text … Path のメソッド。テキストをファイルへ書く。
    # ensure_ascii=False … 日本語を \uXXXX にせずそのまま残す。
    # indent=2 … 人が読みやすいよう字下げする。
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
    # notes_path … 読み込み元。
    notes_path = get_update_notes_path()
    # exists … Path のメソッド。ファイルがあるか。
    if not notes_path.exists():
        return None

    try:
        # read_text … Path のメソッド。ファイル全体を文字列で読む。
        # json.loads … JSON 文字列を Python の dict / list にする関数。
        payload = json.loads(notes_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    # isinstance … 組み込み関数。型を確かめる。
    if not isinstance(payload, dict):
        return None
    return payload


def clear_update_notes() -> None:
    """
    更新メモファイルを削除する。
    関数名の clear は「消して空にする」。
    ポップアップを出したあとに呼び、次回起動で再表示しないようにする。
    """
    # notes_path … 消す対象。
    notes_path = get_update_notes_path()
    if notes_path.exists():
        # unlink … Path のメソッド。ファイルを削除する。
        notes_path.unlink()


def format_update_popup_text(notes: dict) -> str:
    """
    ポップアップに出す本文を組み立てる。
    関数名の format は「整形する」、popup text は「吹き出し用の文章」。

    Args:
        notes (dict): load_update_notes が返した辞書。

    Returns:
        str: QMessageBox に渡す複数行テキスト。
    """
    # raw_messages … メモに入っている更新行。無ければ空リスト。
    raw_messages = notes.get("messages") or []
    # message_lines … 「・」を付けた表示用の行。
    message_lines = []
    for message in raw_messages:
        # strip … 文字列のメソッド。前後の空白を除く。
        cleaned = str(message).strip()
        if cleaned:
            message_lines.append(f"・{cleaned}")

    if not message_lines:
        message_lines = ["・更新内容の詳細はありません。"]

    # from_commit / to_commit … 短いハッシュ。表示用。
    from_commit = str(notes.get("from_commit") or "?")
    to_commit = str(notes.get("to_commit") or "?")

    # body_lines … ポップアップ全文の行リスト。
    body_lines = [
        "GitHub 上の新しい内容を取り込みました。",
        f"コミット: {from_commit} → {to_commit}",
        "",
        "更新内容:",
        *message_lines,
    ]
    # join … 文字列のメソッド。行を改行でつなぐ。
    return "\n".join(body_lines)
