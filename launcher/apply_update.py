# =============================================================================
# launcher/apply_update.py — GitHub（origin）の更新を取り込む前処理
# =============================================================================
# 【このファイルの役割】
# 1. git fetch で GitHub 上の最新を調べる
# 2. 自分より新しければ git pull で反映する
# 3. 更新内容を .update_notes.json に書き、main.py のポップアップ用にする
#
# 【なぜこの作り方？】
# 更新は GUI より前の bat から走らせる。失敗してもアプリ起動は止めない。
# 起動用 Python は launcher/ にまとめ、bat だけルートに残す。
#
# 【実行タイミング】
# start_camera.bat が python -m launcher.apply_update として呼ぶ。
# 単体でも: python -m launcher.apply_update
# 互換用にルートの apply_update.py からも呼べる。
#
# 【結果】
# 更新があればワーキングツリーが origin に近づき、更新メモファイルができる。
# =============================================================================

# --- 変数名の略語メモ ---
# cwd … current working directory（いまの作業フォルダ）の略。
# repo … repository（リポジトリ＝Git の履歴置き場）の略。
# rev  … revision（リビジョン＝ある時点のコミット）の略。

import subprocess  # 外部コマンド（git）を実行するための標準ライブラリ
import sys  # 終了コードを返すための標準ライブラリ
from pathlib import Path  # パス操作用の標準ライブラリ

from utils.constants import UPDATE_NOTICE_FILE_NAME  # ユーザー向け更新説明のファイル名

from launcher.update_info import (  # 同じパッケージ内の更新メモ書き込み
    get_launcher_dir,
    get_project_dir,
    save_update_notes,
)


def run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """
    git コマンドを1回実行して結果を返す。
    関数名の run は「実行する」。

    Args:
        args (list[str]): git のあとに続く引数。例: ["fetch", "origin"]。
        cwd (Path): コマンドを実行するフォルダ。cwd = current working directory。

    Returns:
        subprocess.CompletedProcess[str]: 終了コード・標準出力・標準エラーを持つ結果。

    Note:
        check=False … 失敗しても例外にせず、呼び出し側で returncode を見る。
        text=True … 出力を文字列（str）で受け取る。
    """
    # command … 実際に打つコマンド行の部品。先頭は必ず "git"。
    command = ["git", *args]
    # subprocess.run … 標準ライブラリの関数。外部プログラムを実行して終わるまで待つ。
    return subprocess.run(
        command,
        cwd=str(cwd),
        check=False,
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


def find_git_root(start_dir: Path) -> Path | None:
    """
    start_dir から上へ辿り、Git リポジトリのルートフォルダを探す。
    関数名の find は「探す」、git root は「リポジトリの一番上」。

    Args:
        start_dir (Path): 探し始めのフォルダ（通常は camera_program）。

    Returns:
        Path | None: リポジトリルート。Git 管理外なら None。
    """
    # result … git rev-parse --show-toplevel の実行結果。
    result = run_git(["rev-parse", "--show-toplevel"], start_dir)
    if result.returncode != 0:
        return None
    # root_text … ルートパスの文字列。strip で改行を除く。
    root_text = (result.stdout or "").strip()
    if not root_text:
        return None
    return Path(root_text)


def get_upstream_ref(repo_dir: Path) -> str | None:
    """
    いまのブランチが追っている遠隔ブランチ名を返す。
    関数名の get は「取得する」、upstream は「上流＝origin 側」、ref は「参照名」。

    Args:
        repo_dir (Path): リポジトリルート。

    Returns:
        str | None: 例: "origin/main"。取れなければ None。
    """
    # result … @{u} は「upstream の略記」。設定が無いと失敗する。
    result = run_git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], repo_dir)
    if result.returncode != 0:
        return None
    # upstream_ref … 例: origin/main。
    upstream_ref = (result.stdout or "").strip()
    return upstream_ref or None


def read_update_notice(launcher_dir: Path) -> str:
    """
    ユーザー向け更新説明（UPDATE_NOTICE.txt）を読む。
    関数名の read は「読む」、update notice は「更新のお知らせ」。

    Args:
        launcher_dir (Path): launcher フォルダ。notice ファイルがある場所。

    Returns:
        str: 説明文。ファイルが無い／空なら、短い定型文を返す。
    """
    # notice_path … 説明文ファイルのパス（launcher/UPDATE_NOTICE.txt）。
    notice_path = launcher_dir / UPDATE_NOTICE_FILE_NAME
    if not notice_path.exists():
        return "アプリを最新の内容に更新しました。"

    # body … ファイルの本文。strip で前後の空白行を除く。
    body = notice_path.read_text(encoding="utf-8").strip()
    if not body:
        return "アプリを最新の内容に更新しました。"
    return body


def count_incoming_commits(repo_dir: Path, upstream_ref: str) -> int:
    """
    まだ取り込んでいないコミット数を返す。
    関数名の count は「数える」、incoming commits は「未取り込みのコミット」。

    Args:
        repo_dir (Path): リポジトリルート。
        upstream_ref (str): 比較先。例: origin/main。

    Returns:
        int: 未取り込み件数。調べられないときは 0。
    """
    result = run_git(["rev-list", "--count", f"HEAD..{upstream_ref}"], repo_dir)
    if result.returncode != 0:
        return 0
    # count_text … 数字の文字列。
    count_text = (result.stdout or "").strip()
    try:
        # int … 組み込み関数。文字列を整数にする。
        return int(count_text)
    except ValueError:
        return 0


def apply_github_update() -> int:
    """
    GitHub の更新確認〜取り込み〜メモ保存までを行う。
    関数名の apply は「反映する」。

    Returns:
        int: 終了コード。
            0 … 更新なし／スキップ／失敗（アプリ起動は続ける想定）。
            2 … 更新を取り込めた。start_camera.bat は新しい版でやり直す合図。
            【慣習ではない】2 はこのプロジェクト独自の合図（一般的な成功=0 とは別用途）。
    """
    # project_dir … camera_program（main.py / start_camera.bat がある場所）。
    # get_project_dir … launcher.update_info の自作関数。
    project_dir = get_project_dir()
    print(f"[update] project: {project_dir}")

    # launcher_dir … このパッケージのフォルダ。UPDATE_NOTICE.txt がある。
    # get_launcher_dir … launcher.update_info の自作関数。
    launcher_dir = get_launcher_dir()

    # repo_dir … fujips など、Git のルート。
    repo_dir = find_git_root(project_dir)
    if repo_dir is None:
        print("[update] Git リポジトリではないため、更新チェックをスキップします。")
        return 0
    print(f"[update] git root: {repo_dir}")

    # fetch … 遠隔の最新情報だけ取る（まだファイルは書き換えない）。
    fetch_result = run_git(["fetch", "origin"], repo_dir)
    if fetch_result.returncode != 0:
        print("[update] git fetch に失敗しました。ネットまたは認証を確認してください。")
        if fetch_result.stderr:
            print(fetch_result.stderr.strip())
        return 0

    # upstream_ref … 追従先。無ければ origin/main を仮に使う。
    upstream_ref = get_upstream_ref(repo_dir) or "origin/main"
    print(f"[update] upstream: {upstream_ref}")

    # incoming_count … まだ持っていないコミット数。
    incoming_count = count_incoming_commits(repo_dir, upstream_ref)
    if incoming_count <= 0:
        print("[update] 新しい更新はありません。")
        return 0

    print(f"[update] {incoming_count} 件の更新が見つかりました。取り込みます…")

    # --ff-only … 早送りだけ許可。ローカル独自コミットで分岐しているときは失敗させる。
    # 勝手に merge して履歴を複雑にしないための安全策。
    pull_result = run_git(["pull", "--ff-only"], repo_dir)
    if pull_result.returncode != 0:
        print("[update] git pull に失敗しました。ローカルの変更がぶつかっている可能性があります。")
        if pull_result.stderr:
            print(pull_result.stderr.strip())
        print("[update] アプリは起動しますが、今回の更新は反映できていません。")
        return 0

    # notice_body … pull 後の launcher/UPDATE_NOTICE.txt（ユーザー向けの変更説明）。
    # read_update_notice … このファイル内の自作関数。
    notice_body = read_update_notice(launcher_dir)

    # notes_path … 起動直後ポップアップ用に書いたメモの場所。
    # save_update_notes … launcher.update_info の自作関数。
    notes_path = save_update_notes(notice_body)
    print("[update] 更新を反映しました。")
    print(f"[update] メモ: {notes_path}")
    # 2 … bat 側への「自分をやり直して」合図。起動失敗ではない。
    return 2


def configure_windows_console() -> None:
    """
    Windows の cmd 向けに、標準出力の文字コードを合わせる。
    関数名の configure は「設定する」、console は「黒い窓＝コンソール」。

    Note:
        start_camera.bat は chcp 932（日本語 Windows の定番）で起動する想定。
        Python の print も CP932 にそろえる。
    """
    if sys.platform != "win32":
        return
    try:
        # reconfigure … テキスト入出力のメソッド。文字コードを差し替える。
        # cp932 … 日本語 Windows の cmd がよく使う文字コード。
        sys.stdout.reconfigure(encoding="cp932", errors="replace")
        sys.stderr.reconfigure(encoding="cp932", errors="replace")
    except (AttributeError, OSError, ValueError):
        # 古い Python や接続先によっては失敗するので、そのときは黙って続行する。
        pass


def main() -> None:
    """
    スクリプトの入口。更新処理を走らせて終了コードを返す。
    0=続行、2=更新済みなので bat にやり直しを伝える。
    """
    configure_windows_console()
    # exit_code … apply_github_update の戻り値（0 または 2）。
    exit_code = apply_github_update()
    # sys.exit … プロセスをそのコードで終了する。
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
