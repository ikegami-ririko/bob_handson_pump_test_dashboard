# -*- coding: utf-8 -*-
"""ダッシュボード生成に必要な Python 環境のチェック（Windows / Mac 共通）。

標準ライブラリのみ使用。表示は ASCII のみ（コンソールの文字化け回避）。
実行例:
  Windows : py -3.11 check_env.py   （または python check_env.py）
  Mac     : python3.11 check_env.py
終了コード: 0 = すべて OK / 1 = NG あり
"""
import importlib
import platform
import sys

# 動作を保証する最低 Python バージョン
MIN_VERSION = (3, 9)

# 本ダッシュボードで使ってよい標準ライブラリ（ホワイトリスト）
REQUIRED_MODULES = [
    "csv", "json", "statistics", "datetime", "html", "math",
    "pathlib", "argparse", "collections", "itertools", "webbrowser",
]

# 使わない方針のモジュール（無くても NG にしない。情報表示のみ）
INFO_MODULES = ["zoneinfo", "tkinter", "venv", "ensurepip"]

# NG だったときの回避策（build_dashboard.py 側で代替実装に切り替える）。
# None = 代替不可（環境そのものを直す必要がある）。表示は ASCII のみ。
WORKAROUNDS = {
    "csv": None,
    "json": None,
    "datetime": None,
    "html": "Do not import html. Escape by hand: replace & < > \" ' in this order.",
    "statistics": "Do not import statistics. Use sum(v)/len(v) and sorted(v)[len(v)//2] (write own mean/median).",
    "math": "Do not import math. Use ** 0.5 for sqrt and 3.141592653589793 for pi.",
    "pathlib": "Do not import pathlib. Use os.path.join / os.path.dirname instead.",
    "argparse": "Do not import argparse. Drop CLI options and use fixed paths (dummy_csv/ and dashboard.html).",
    "collections": "Do not import collections. Use plain dict / list (dict.setdefault instead of defaultdict).",
    "itertools": "Do not import itertools. Use plain for-loops.",
    "webbrowser": "Do not import webbrowser. Skip auto-open and open dashboard.html by double-click.",
}

ng_count = 0
ng_names = []  # NG だった項目名（回避策の表示用）


def report(ok, label, detail="", key=None):
    """結果を1行表示し、NG なら件数を加算する。key は回避策の検索キー。"""
    global ng_count
    if not ok:
        ng_count += 1
        ng_names.append(key or label)
    line = "[{}] {}".format("OK" if ok else "NG", label)
    if detail:
        line += "  -> " + detail
    print(line)


def check_version():
    ok = sys.version_info[:2] >= MIN_VERSION
    detail = "" if ok else "need Python {}.{}+".format(*MIN_VERSION)
    report(ok, "Python version {}".format(platform.python_version()), detail, key="version")


def check_modules():
    for name in REQUIRED_MODULES:
        try:
            importlib.import_module(name)
            report(True, name)
        except Exception as e:  # ImportError 以外の失敗も NG として扱う
            report(False, name, type(e).__name__, key=name)


def check_utf8_roundtrip():
    """日本語を UTF-8(BOM付き) で書き、読み戻して一致を確認する。"""
    text = "\u30c6\u30b9\u30c8,\u63da\u7a0b,\u52b9\u7387\n"  # 日本語（ASCII表記で埋め込み）
    try:
        # pathlib / tempfile が無い環境でも NG 表示まで到達できるよう関数内で import する
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "utf8_check.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                f.write(text)
            with open(p, "r", encoding="utf-8-sig", newline="") as f:
                back = f.read()
        report(back == text, "UTF-8 read/write", "" if back == text else "mismatch", key="utf8")
    except Exception as e:
        report(False, "UTF-8 read/write", type(e).__name__, key="utf8")


def check_iso_timestamp():
    """CSV の timestamp 形式（ISO8601, 1秒間隔）を読めるか確認する。"""
    from datetime import datetime
    try:
        a = datetime.fromisoformat("2026-12-11T10:08:00")
        b = datetime.fromisoformat("2026-12-11T10:08:01")
        ok = (b - a).total_seconds() == 1.0
        report(ok, "datetime.fromisoformat", "" if ok else "unexpected result", key="isoformat")
    except Exception as e:
        report(False, "datetime.fromisoformat", type(e).__name__, key="isoformat")


def show_info_modules():
    """使用しない方針のモジュールの有無を表示する（NG 判定には影響しない）。"""
    for name in INFO_MODULES:
        try:
            importlib.import_module(name)
            state = "available (do not use)"
        except Exception:
            state = "missing (not needed)"
        print("[INFO] {}: {}".format(name, state))


# モジュール以外の NG の回避策
EXTRA_WORKAROUNDS = {
    "version": "Install Python 3.9+ (3.11 recommended) and run again: py -3.11 check_env.py",
    "utf8": "Set PYTHONUTF8=1 (Windows: set PYTHONUTF8=1) and always open files with encoding='utf-8-sig'.",
    "isoformat": "Parse timestamps with datetime.strptime(s, '%Y-%m-%dT%H:%M:%S') instead of fromisoformat.",
}


def show_workarounds():
    """NG 項目ごとに回避策を表示する。"""
    if not ng_names:
        return
    print("")
    print("--- Workarounds for NG items ---")
    blocked = 0
    for name in ng_names:
        hint = EXTRA_WORKAROUNDS.get(name, WORKAROUNDS.get(name))
        if hint is None:
            blocked += 1
            print("[BLOCKER] {}: no substitute. Fix the Python install (reinstall Python).".format(name))
        else:
            print("[HINT] {}: {}".format(name, hint))
    if blocked:
        print("=> {} blocker(s): the dashboard cannot be built until Python is fixed.".format(blocked))
    else:
        print("=> All NG items have a workaround. Tell Bob the NG names above;")
        print("   build_dashboard.py will be written without those modules.")


def main():
    print("Python {} ({})".format(platform.python_version(), platform.platform()))
    check_version()
    check_modules()
    check_utf8_roundtrip()
    check_iso_timestamp()
    show_info_modules()
    show_workarounds()
    print("RESULT: {}".format("ALL OK" if ng_count == 0 else "{} NG".format(ng_count)))
    return 0 if ng_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
