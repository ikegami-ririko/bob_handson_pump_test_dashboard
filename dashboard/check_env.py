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
import tempfile
from pathlib import Path

# 動作を保証する最低 Python バージョン
MIN_VERSION = (3, 9)

# 本ダッシュボードで使ってよい標準ライブラリ（ホワイトリスト）
REQUIRED_MODULES = [
    "csv", "json", "statistics", "datetime", "html", "math",
    "pathlib", "argparse", "collections", "itertools", "webbrowser",
]

# 使わない方針のモジュール（無くても NG にしない。情報表示のみ）
INFO_MODULES = ["zoneinfo", "tkinter", "venv", "ensurepip"]

ng_count = 0


def report(ok, label, detail=""):
    """結果を1行表示し、NG なら件数を加算する。"""
    global ng_count
    if not ok:
        ng_count += 1
    line = "[{}] {}".format("OK" if ok else "NG", label)
    if detail:
        line += "  -> " + detail
    print(line)


def check_version():
    ok = sys.version_info[:2] >= MIN_VERSION
    detail = "" if ok else "need Python {}.{}+".format(*MIN_VERSION)
    report(ok, "Python version {}".format(platform.python_version()), detail)


def check_modules():
    for name in REQUIRED_MODULES:
        try:
            importlib.import_module(name)
            report(True, name)
        except Exception as e:  # ImportError 以外の失敗も NG として扱う
            report(False, name, type(e).__name__)


def check_utf8_roundtrip():
    """日本語を UTF-8(BOM付き) で書き、読み戻して一致を確認する。"""
    text = "\u30c6\u30b9\u30c8,\u63da\u7a0b,\u52b9\u7387\n"  # 日本語（ASCII表記で埋め込み）
    try:
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "utf8_check.csv"
            with open(p, "w", encoding="utf-8-sig", newline="") as f:
                f.write(text)
            with open(p, "r", encoding="utf-8-sig", newline="") as f:
                back = f.read()
        report(back == text, "UTF-8 read/write", "" if back == text else "mismatch")
    except Exception as e:
        report(False, "UTF-8 read/write", type(e).__name__)


def check_iso_timestamp():
    """CSV の timestamp 形式（ISO8601, 1秒間隔）を読めるか確認する。"""
    from datetime import datetime
    try:
        a = datetime.fromisoformat("2026-12-11T10:08:00")
        b = datetime.fromisoformat("2026-12-11T10:08:01")
        ok = (b - a).total_seconds() == 1.0
        report(ok, "datetime.fromisoformat", "" if ok else "unexpected result")
    except Exception as e:
        report(False, "datetime.fromisoformat", type(e).__name__)


def show_info_modules():
    """使用しない方針のモジュールの有無を表示する（NG 判定には影響しない）。"""
    for name in INFO_MODULES:
        try:
            importlib.import_module(name)
            state = "available (do not use)"
        except Exception:
            state = "missing (not needed)"
        print("[INFO] {}: {}".format(name, state))


def main():
    print("Python {} ({})".format(platform.python_version(), platform.platform()))
    check_version()
    check_modules()
    check_utf8_roundtrip()
    check_iso_timestamp()
    show_info_modules()
    print("RESULT: {}".format("ALL OK" if ng_count == 0 else "{} NG".format(ng_count)))
    return 0 if ng_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
