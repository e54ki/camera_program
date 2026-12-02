# =============================================================================
# apply_update.py — GitHub（origin）の更新を取り込んでからアプリ起動する前処理
# =============================================================================
# 【このファイルの役割】
# 1. git fetch で GitHub 上の最新を調べる
# 2. 自分より新しければ git pull で反映する
# 3. 更新内容を .update_notes.json に書き、main.py のポップアップ用にする
#
# 【なぜこの作り方？】
# 更新は GUI より前の bat から走らせる。失敗してもアプリ起動は止めない。
#
# 【実行タイミング】
# start_camera.bat が python apply_update.py として呼ぶ。
# 単体でも: python apply_update.py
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

from utils.constants import UPDATE_MESSAGE_LIMIT  # 更新メモに載せる件名の上限
from utils.update_info import save_update_notes  # 更新内容を JSON に残す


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


def get_short_commit(repo_dir: Path, revision: str) -> str:
    """
    コミットの短いハッシュを返す。
    関数名の get は「取得する」、short commit は「短いコミットID」。

    Args:
        repo_dir (Path): リポジトリルート。
        revision (str): "HEAD" や "origin/main" など。rev = revision。

    Returns:
        str: 7文字前後の短いハッシュ。失敗時は revision をそのまま返す。
    """
    result = run_git(["rev-parse", "--short", revision], repo_dir)
    if result.returncode != 0:
        return revision
    return (result.stdout or "").strip() or revision


def list_incoming_messages(repo_dir: Path, upstream_ref: str) -> list[str]:
    """
    まだ取り込んでいないコミットの見出し一覧を返す。
    関数名の list は「一覧する」、incoming は「これから入ってくる」。

    Args:
        repo_dir (Path): リポジトリルート。
        upstream_ref (str): 比較先。例: origin/main。

    Returns:
        list[str]: 新しい順のコミット件名。
    """
    # range_spec … 「今の HEAD より後、upstream まで」の範囲指定。
    range_spec = f"HEAD..{upstream_ref}"

    # このリポジトリは camera_program 専用なので、全コミットの件名を使う。
    whole = run_git(
        [
            "log",
            range_spec,
            f"--max-count={UPDATE_MESSAGE_LIMIT}",
            "--pretty=format:%s",
        ],
        repo_dir,
    )
    # splitlines … 文字列のメソッド。改行で行に分ける。
    return [line.strip() for line in (whole.stdout or "").splitlines() if line.strip()]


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
        int: 終了コード。アプリ起動は止めない方針なので、基本は 0。
    """
    # project_dir … このスクリプトがある camera_program。
    project_dir = Path(__file__).resolve().parent
    print(f"[update] project: {project_dir}")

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

    # from_commit … pull 前の短いハッシュ。
    from_commit = get_short_commit(repo_dir, "HEAD")
    # messages … ポップアップ用の件名一覧（pull 前に取る）。
    messages = list_incoming_messages(repo_dir, upstream_ref)

    # --ff-only … 早送りだけ許可。ローカル独自コミットで分岐しているときは失敗させる。
    # 勝手に merge して履歴を複雑にしないための安全策。
    pull_result = run_git(["pull", "--ff-only"], repo_dir)
    if pull_result.returncode != 0:
        print("[update] git pull に失敗しました。ローカルの変更がぶつかっている可能性があります。")
        if pull_result.stderr:
            print(pull_result.stderr.strip())
        print("[update] アプリは起動しますが、今回の更新は反映できていません。")
        return 0

    # to_commit … pull 後の短いハッシュ。
    to_commit = get_short_commit(repo_dir, "HEAD")
    if not messages:
        messages = ["リポジトリを最新に更新しました。"]

    # notes_path … 書いたメモの場所。
    notes_path = save_update_notes(messages, from_commit, to_commit)
    print(f"[update] 更新を反映しました: {from_commit} → {to_commit}")
    print(f"[update] メモ: {notes_path}")
    return 0


def configure_windows_console() -> None:
    """
    Windows の cmd 向けに、標準出力の文字コードを合わせる。
    関数名の configure は「設定する」、console は「黒い窓＝コンソール」。

    Note:
        bat は CP932（日本語 Windows の定番）で動かす想定。
        Python の print が UTF-8 のままだと、日本語が文字化けする。
    """
    if sys.platform != "win32":
        return
    try:
        # reconfigure … テキスト入出力のメソッド。文字コードを差し替える。
        # cp932 … 日本語 Windows の cmd がよく使う文字コード（Shift_JIS 系）。
        sys.stdout.reconfigure(encoding="cp932", errors="replace")
        sys.stderr.reconfigure(encoding="cp932", errors="replace")
    except (AttributeError, OSError, ValueError):
        # 古い Python や接続先によっては失敗するので、そのときは黙って続行する。
        pass


def main() -> None:
    """
    スクリプトの入口。更新処理を走らせて終了コードを返す。
    """
    configure_windows_console()
    # exit_code … apply_github_update の戻り値。
    exit_code = apply_github_update()
    # sys.exit … プロセスをそのコードで終了する。
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
