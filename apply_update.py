# =============================================================================
# apply_update.py — 互換用の入り口（本体は launcher/apply_update.py）
# =============================================================================
# 【このファイルの役割】
# 古い start_camera.bat が「python apply_update.py」と呼んでも動くようにする薄い橋渡し。
# 実処理は launcher.apply_update に移した。
#
# 【なぜこの作り方？】
# 更新の1回目はまだ古い bat がルートの apply_update.py を呼ぶことがあるため。
#
# 【実行タイミング】
# 手動でも: python apply_update.py
# 新しい bat は python -m launcher.apply_update を使う。
# =============================================================================

from launcher.apply_update import main  # 実際の更新処理の入口


if __name__ == "__main__":
    # main … launcher.apply_update の自作関数。終了コード付きで終わる。
    main()
