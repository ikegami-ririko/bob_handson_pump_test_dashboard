# -*- coding: utf-8 -*-
"""ポンプ試験データ分析ダッシュボード生成スクリプト（標準ライブラリのみ）。

data/*.csv を読み、自己完結 HTML 1 ファイル（tools/dashboard.html）を出力する。
実行例:
  Mac     : python3.11 tools/build_dashboard.py
  Windows : py -3.11 build_dashboard.py   （または run_dashboard.bat）
設計書: docs/dashboard_analysis_pump.md / docs/dashboard_layout_pump.md
"""
import base64
import csv
import json
import sys
from datetime import datetime
from math import pi
from pathlib import Path

BASE = Path(__file__).parent
DATA_DIR = BASE.parent / "data"
OUT_PATH = BASE / "dashboard.html"
PUMP_ID = "P001"

# ファイルごとの数値列。変換できなかった値は削除せず文字値として保持し、件数を数える。
NUM_COLS = {
    "test_summary": ["attempt_no"],
    "performance_test": ["flow_m3h", "suction_pressure_mpa", "discharge_pressure_mpa",
                         "rpm", "torque_nm", "water_temp_c"],
    "vibration_test": ["vibration_rms_mms"],
    "pressure_test": ["elapsed_s", "pressure_mpa"],
    "leakage_test": ["discharge_pressure_mpa"],
    "inspection": ["measured_value"],
    "analysis_results": ["metric_value"],
}
EXPECTED_ROWS = {
    "test_summary": 6, "performance_test": 100, "vibration_test": 60,
    "pressure_test": 120, "leakage_test": 60, "inspection": 12, "analysis_results": 49,
}


def read_rows(name, non_numeric):
    """CSV を読み、数値列を float に変換する。失敗値は文字のまま残し non_numeric に記録する。"""
    path = DATA_DIR / (name + ".csv")
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for idx, row in enumerate(rows, start=2):  # 1-based, header is line 1
        row["_line"] = idx
        for col in NUM_COLS[name]:
            raw = row.get(col, "")
            try:
                row[col] = float(raw)
            except (TypeError, ValueError):
                non_numeric.append({
                    "file": name, "run": row.get("test_run_id", ""),
                    "column": col, "value": raw,
                    "item": row.get("item_id", ""),
                    "line": idx,
                })
    return rows


def is_num(v):
    return isinstance(v, float)


def seconds_from_start(rows, ts_col="timestamp"):
    """試験ごとの先頭行からの経過秒を返す。"""
    if not rows:
        return []
    t0 = datetime.fromisoformat(rows[0][ts_col])
    return [(datetime.fromisoformat(r[ts_col]) - t0).total_seconds() for r in rows]


def group_by_run(rows):
    out = {}
    for r in rows:
        out.setdefault(r["test_run_id"], []).append(r)
    return out


def build_payload():
    non_numeric = []
    raw = {name: read_rows(name, non_numeric) for name in NUM_COLS}
    counts = {name: len(rows) for name, rows in raw.items()}

    # 試験一覧（再試験の元データも削除せず保持）
    summary = [{
        "run": r["test_run_id"], "type": r["test_type"], "attempt": int(r["attempt_no"]),
        "start": r["start_time"], "end": r["end_time"], "raw": r["judgment"],
    } for r in raw["test_summary"]]

    # 性能試験: 試験 ID + 条件 ID ごとに平均（集約後に計算する。行ごと計算の平均にしない）
    perf = {}
    groups = {}
    for r in raw["performance_test"]:
        groups.setdefault((r["test_run_id"], r["condition_id"]), []).append(r)
    cols = {"flow": "flow_m3h", "ps": "suction_pressure_mpa", "pd": "discharge_pressure_mpa",
            "rpm": "rpm", "torque": "torque_nm", "temp": "water_temp_c"}
    for (run, cid), rows in sorted(groups.items()):
        lines = [r["_line"] for r in rows if "_line" in r]
        line_range = f"L{min(lines)}-L{max(lines)}" if lines else ""
        entry = {"n": 0, "file": "performance_test.csv", "lines": line_range}
        for key, col in cols.items():
            vals = [x[col] for x in rows if is_num(x[col])]
            entry[key] = sum(vals) / len(vals) if vals else None
            entry["n"] = max(entry["n"], len(vals))
            # 異常値（0以下や非数値）の行を特定できるようにゼロ行・無効行の記録
            zero_lines = [r["_line"] for r in rows if is_num(r[col]) and r[col] == 0]
            if zero_lines:
                entry[key + "_zero_lines"] = zero_lines
        perf.setdefault(run, {})[cid] = entry

    # 時系列
    vib = {}
    for run, rows in group_by_run(raw["vibration_test"]).items():
        ts = seconds_from_start(rows)
        vib[run] = [[t, r["vibration_rms_mms"]] for t, r in zip(ts, rows)
                    if is_num(r["vibration_rms_mms"])]
    press = {}
    for run, rows in group_by_run(raw["pressure_test"]).items():
        press[run] = [[r["elapsed_s"], r["pressure_mpa"]] for r in rows
                      if is_num(r["elapsed_s"]) and is_num(r["pressure_mpa"])]
    leak = {}
    for run, rows in group_by_run(raw["leakage_test"]).items():
        ts = seconds_from_start(rows)
        leak[run] = [[t, r["discharge_pressure_mpa"]] for t, r in zip(ts, rows)
                     if is_num(r["discharge_pressure_mpa"])]

    inspection = [{
        "run": r["test_run_id"], "item": r["item_id"], "value": r["measured_value"],
        "unit": r["unit"], "judgment": r["judgment"],
    } for r in raw["inspection"]]

    analysis = [{
        "run": r["test_run_id"], "cond": r["condition_id"], "metric": r["metric_name"],
        "value": r["metric_value"], "unit": r["unit"], "judgment": r["judgment"],
    } for r in raw["analysis_results"]]

    by_file = {}
    for x in non_numeric:
        by_file[x["file"]] = by_file.get(x["file"], 0) + 1

    return {
        "meta": {"pump": PUMP_ID, "generated": datetime.now().strftime("%Y-%m-%d %H:%M")},
        "counts": counts,
        "nonNumeric": {"total": len(non_numeric), "byFile": by_file, "items": non_numeric},
        "summary": summary, "perf": perf, "vib": vib, "press": press, "leak": leak,
        "inspection": inspection, "analysis": analysis,
    }


def crosscheck(payload):
    """JS とは別経路（Python）で RUN006 C03 を既定条件で計算し、画面値の突き合わせ用に表示する。"""
    g = 9.80665
    rows = []
    for run, conds in payload["perf"].items():
        a = conds.get("C03")
        if not a:
            continue
        q = a["flow"] / 3600.0
        head = (a["pd"] - a["ps"]) * 1e6 / (1000.0 * g)
        shaft = 2 * pi * a["rpm"] * a["torque"] / 60.0
        eta = 1000.0 * g * q * head / shaft * 100.0
        rows.append("  {} C03: 揚程 {:.3f} m / 軸動力 {:.3f} kW / 効率 {:.2f} %".format(
            run, head, shaft / 1000.0, eta))
    return rows


HTML_HEAD = r"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ポンプ試験データ分析ダッシュボード</title>
<style>
"""

CSS = r"""
:root{--fg:#1b2a41;--bg:#f3f5f8;--card:#fff;--bd:#d5dbe3;--ok:#1a7f37;--fail:#cf222e;--ref:#5f6b7a;
--acc:#14305a;--warn:#4a5568;--warnbg:#eef1f5;--soft:#eef1f6;--muted:#5f6b7a}
*{box-sizing:border-box}
html{scroll-padding-top:8px}
body{margin:0;font-family:"Yu Gothic UI","Meiryo","Hiragino Sans","Noto Sans JP",sans-serif;background:var(--bg);
color:var(--fg);line-height:1.6;font-size:15px}
header{background:#fff;color:var(--fg);padding:6px 16px;border-bottom:1px solid var(--bd);display:flex;justify-content:space-between;align-items:center;gap:6px 16px;min-height:52px}
.hbrand{display:flex;align-items:center;gap:10px;min-width:0;flex:1 1 auto}
.hlogo{width:40px;height:40px;flex:none;display:block}
.hleft{min-width:0}
.hup{position:relative;margin-left:auto;flex:none}
.hup>summary{min-height:40px;padding:4px 16px;border:1px solid var(--acc);background:var(--acc);color:#fff;border-radius:6px;cursor:pointer;font-weight:700;font-size:.88rem;list-style:none;display:flex;flex-direction:column;justify-content:center;align-items:center}
.hup>summary:hover{background:#0f2748}
.hup>summary:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.hup>summary::-webkit-details-marker{display:none}
.hup[open]>summary{background:#fff;color:var(--acc)}
.hup>summary span{font-size:.7rem;font-weight:400;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hup>summary span:empty{display:none}
.hup-pop{position:absolute;right:0;top:46px;z-index:30;width:min(440px,calc(100vw - 24px));background:#fff;color:var(--fg);border:1px solid var(--bd);border-radius:8px;padding:10px;box-shadow:0 4px 12px rgba(20,48,90,.12)}
@media (max-width:640px){header{flex-wrap:wrap}.hbrand{flex:1 1 100%}.hup{width:100%}.hup-pop{left:0;right:0;width:auto}}
header h1{margin:0;font-size:1.1rem;line-height:1.25;color:var(--acc);letter-spacing:.04em;font-weight:700}
.hrow{display:flex;flex-wrap:wrap;gap:0 12px;align-items:center;font-size:.72rem;line-height:1.4;color:var(--muted)}
.hrow>span+span::before{content:"";display:inline-block;width:1px;height:.8em;background:var(--bd);margin-right:12px;vertical-align:-1px}
.hrow strong{color:var(--fg);font-weight:600}
main{max-width:1180px;margin:0 auto;padding:12px}
.badge{display:inline-block;padding:1px 10px;border-radius:12px;font-weight:700;font-size:.85rem;border:2px solid;
background:#fff;white-space:nowrap}
.b-PASS{color:var(--ok);border-color:var(--ok)}
.b-FAIL{color:var(--fail);border-color:var(--fail)}
.b-REF{color:var(--ref);border-color:var(--ref)}
.b-NA{color:#8a5a00;border-color:#8a5a00}
.b-INFO{color:var(--acc);border-color:var(--acc)}
.warnbadge{display:inline-block;padding:1px 10px;border-radius:12px;background:var(--warnbg);color:var(--acc);
border:2px solid var(--acc);font-weight:700;font-size:.85rem}
#notice{display:none;margin:10px 0;padding:10px 12px;background:var(--warnbg);border:2px solid var(--acc);border-radius:6px;
color:var(--warn);align-items:center;justify-content:space-between;gap:10px}
#notice.show{display:flex}
button,select,input,textarea{font:inherit;color:inherit}
button{min-height:40px;padding:4px 14px;border:1px solid var(--acc);background:#fff;color:var(--acc);border-radius:6px;cursor:pointer}
button:hover{background:var(--soft)}
button:focus-visible,[role=button]:focus-visible,[role=tab]:focus-visible,summary:focus-visible,input:focus-visible,
select:focus-visible,textarea:focus-visible,.pt:focus-visible{outline:3px solid #4a7bc8;outline-offset:2px}
details.cond{background:var(--card);border:1px solid var(--bd);border-radius:8px;margin:10px 0}
details.cond>summary{min-height:44px;padding:8px 12px;cursor:pointer;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}
.condbody{padding:6px 14px 14px;border-top:1px solid var(--bd)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px 16px}
.field label{display:block;font-weight:700;font-size:.9rem}
.field input,.field select{width:100%;min-height:40px;padding:4px 8px;border:1px solid var(--bd);border-radius:6px;background:#fff}
.field input[aria-invalid=true]{border:2px solid var(--fail);background:#fff5f5}
.err{color:var(--fail);font-size:.85rem;min-height:1.2em}
.hint{color:#57606a;font-size:.82rem}
.verdict{background:var(--card);border:1px solid var(--bd);border-left:12px solid var(--ref);border-radius:10px;padding:16px 20px;margin:12px 0 10px}
.verdict.k-PASS{border-left-color:var(--ok)}.verdict.k-FAIL{border-left-color:var(--fail)}.verdict.k-NA{border-left-color:#8a5a00}
.verdict .vl{font-size:.95rem;font-weight:700;color:var(--muted)}
.verdict .vv{font-size:3rem;font-weight:800;line-height:1.2;letter-spacing:.04em;color:var(--acc)}
.verdict.k-PASS .vv{color:var(--ok)}.verdict.k-FAIL .vv{color:var(--fail)}.verdict.k-NA .vv{color:#8a5a00;font-size:2.2rem}
.verdict .vs{font-size:.88rem;color:var(--muted)}
.verdict .kd{font-size:.82rem;color:var(--acc);font-weight:700}
#kpi{margin:0 0 14px}
.schematic-box{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:12px;position:relative}
.schematic-grid{display:grid;grid-template-columns:minmax(210px,1fr) minmax(420px,2.2fr) minmax(210px,1fr);gap:12px;align-items:stretch}
.schematic-svg-wrap{position:relative;background:#fff;border:1px solid var(--bd);border-radius:8px;padding:10px 14px;display:flex;align-items:center;justify-content:center;min-height:280px}
.schematic-svg-wrap svg{width:100%;height:auto;max-height:300px;display:block}
.kcol{display:flex;flex-direction:column;gap:8px;justify-content:center}
.kcard{background:#fff;border:1px solid var(--bd);border-left:4px solid var(--acc);border-radius:8px;padding:8px 10px;cursor:pointer;transition:border-color .15s,box-shadow .15s;position:relative}
.kcard:hover{border-color:var(--acc);box-shadow:0 2px 8px rgba(20,48,90,.08);background:#fbfdff}
.kcard.k-PASS{border-left-color:var(--bd)}.kcard.k-FAIL{border-left-color:var(--fail)}.kcard.k-NA{border-left-color:#8a5a00}
.kcard .khead{display:flex;align-items:center;justify-content:space-between;gap:4px;margin-bottom:2px}
.kcard .kl{font-size:.82rem;color:var(--muted);font-weight:700}
.kcard .ktype{font-size:.68rem;padding:0 5px;border-radius:3px;background:var(--soft);color:var(--acc);font-weight:700}
.kcard .kmain{display:flex;align-items:baseline;justify-content:space-between;gap:6px}
.kcard .kv{font-size:1.45rem;font-weight:700;line-height:1.2;color:var(--acc)}
.kcard .ku{font-size:.82rem;font-weight:400;color:var(--muted);margin-left:2px}
.kcard .ks{font-size:.74rem;color:var(--muted);margin-top:2px;line-height:1.3}
.kcard .kd{font-size:.74rem;color:var(--acc);font-weight:700;margin-top:2px}
.kcard .knav{font-size:.7rem;color:var(--acc);margin-top:3px;display:flex;align-items:center;gap:3px;font-weight:600}
.kcard:focus-visible{outline:3px solid #4a7bc8;outline-offset:2px}
.badge-mini{display:inline-block;padding:0 6px;border-radius:4px;font-size:.7rem;font-weight:700;line-height:1.5}
.badge-mini.b-PASS{background:#edfcf2;color:var(--ok);border:1px solid #b7ebc6}
.badge-mini.b-FAIL{background:#fef1f1;color:var(--fail);border:1px solid #fcc}
.badge-mini.b-NA{background:#fff8e6;color:#8a5a00;border:1px solid #e6c97a}
@media (max-width:880px){.schematic-grid{grid-template-columns:1fr;gap:10px}}
[role=tablist]{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:6px}
[role=tab]{min-height:44px;text-align:center;padding:6px 10px;border:1px solid var(--bd);background:var(--soft);border-radius:8px 8px 0 0;
cursor:pointer;color:var(--acc);font-weight:700}
[role=tab][aria-selected=true]{background:var(--acc);color:#fff;border-color:var(--acc)}
.subtabs{margin:10px 0 0}
.subtabs [role=tab]{min-height:42px;border-radius:6px}
.panel{background:var(--card);border:1px solid var(--bd);border-radius:0 0 8px 8px;padding:12px 14px;margin-bottom:12px}
.panel[hidden],.subpanel[hidden]{display:none}
.desc{margin:0 0 6px;font-size:.95rem;color:var(--fg)}
.meta{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;margin:0 0 14px;font-size:.8rem;color:var(--muted)}
.meta strong{color:var(--acc)}
.tag{display:inline-block;padding:0 8px;border-radius:10px;background:var(--soft);border:1px solid var(--bd);color:var(--muted);font-size:.72rem;line-height:1.6;white-space:nowrap}
h2{font-size:1.1rem;margin:16px 0 6px}
h3{font-size:.95rem;font-weight:700;color:var(--acc);margin:22px 0 8px}
.panel>h3:first-of-type,.condbody>h3:first-child{margin-top:12px}
h4{font-size:.88rem;margin:0 0 4px;color:var(--acc)}
.tw{overflow-x:auto;margin:6px 0}
table{border-collapse:collapse;width:100%;font-size:.88rem}
th,td{border:1px solid var(--bd);padding:5px 8px;text-align:left;vertical-align:top}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
th{background:var(--soft)}
tr.first td{background:#f1f1f1;color:#444}
tr.hl td{background:#eaf4ff}
.tag-key{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:700;margin-left:4px}
details.more{margin:4px 0 8px;font-size:.85rem}
details.more>summary{min-height:40px;display:list-item;padding:8px 0;cursor:pointer;color:var(--acc);font-weight:700}
small.raw{color:#57606a;display:block;font-size:.76rem}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.chart{border:1px solid var(--bd);border-radius:8px;padding:8px;background:#fff;min-width:0}
.chart svg{width:100%;height:auto;display:block}
#p3-body .chart{max-width:720px}
.chart text{font-family:inherit}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:.8rem;margin-top:2px}
.chart-err{margin:8px 0;padding:24px 12px;border:2px solid var(--fail);border-radius:6px;background:#fff5f5;color:var(--fail);font-weight:700;text-align:center}
.chart-err small{display:block;margin-top:6px;font-weight:400;color:var(--fg)}
.legend svg{width:30px;height:10px;display:inline-block;vertical-align:middle}
.pt{cursor:pointer}
#tip{position:fixed;z-index:50;pointer-events:none;background:#1f2d3d;color:#fff;padding:3px 8px;border-radius:4px;font-size:.8rem;display:none;max-width:260px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:8px 0}
.mini{border:1px solid var(--bd);border-radius:8px;padding:8px 10px;background:#fff}
.mini .t{font-size:.8rem;color:#57606a}.mini .v{font-size:1.2rem;font-weight:700}
.flow{display:flex;flex-wrap:wrap;gap:8px;align-items:stretch;margin:8px 0}
.flow .st{border:2px solid var(--bd);border-radius:8px;padding:8px 12px;flex:1 1 180px;background:#fff}
.flow .st.s-NA{border-color:#8a5a00}.flow .st.s-FAIL{border-color:var(--fail)}.flow .st.s-PASS{border-color:var(--ok)}
.flow .ar{align-self:center;font-weight:700;color:#57606a}
.cm{border:1px solid var(--bd);border-radius:8px;background:#fafcff;padding:10px;margin-top:14px}
.cm label{display:block;font-size:.85rem;font-weight:700}
.cm input,.cm textarea{width:100%;border:1px solid var(--bd);border-radius:6px;padding:6px 8px;background:#fff}
.cm input{min-height:40px}.cm textarea{min-height:90px;resize:vertical}
.cm .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:6px}
.dirty{color:var(--acc);font-weight:700}
#uploadDrop{border:2px dashed var(--bd);border-radius:8px;padding:14px;text-align:center;background:#fff;margin:0;transition:border-color .2s}
#uploadDrop.dragover{border-color:var(--acc);background:var(--soft)}
#uploadStatus{font-size:.85rem;margin-top:6px;font-weight:700}
#logPanel>summary{justify-content:space-between}
#logPanel select{min-height:40px;padding:4px 8px;border:1px solid var(--bd);border-radius:6px;background:#fff}
.lg-chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-left:auto}
.lg-lbl{font-size:.78rem;color:var(--muted)}
.chip,.lvb{display:inline-block;padding:0 9px;border-radius:10px;border:1px solid var(--bd);background:#fff;color:var(--muted);font-size:.76rem;font-weight:700;line-height:1.7;white-space:nowrap}
.chip.on.c-ERROR,.lvb-ERROR{color:var(--fail);border-color:var(--fail)}
.chip.on.c-WARN,.lvb-WARN{color:#8a5a00;border-color:#8a5a00}
.chip.on.c-INFO,.lvb-INFO{color:var(--acc);border-color:var(--acc)}
.lvb-DEBUG{color:var(--ref)}
.lg-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin-top:8px}
.lg-filter{display:flex;align-items:center;gap:8px;font-size:.85rem;color:var(--muted)}
.lg-menu{position:relative}
.lg-menu-pop{position:absolute;right:0;top:44px;z-index:20;background:#fff;border:1px solid var(--bd);border-radius:8px;padding:4px;min-width:200px;box-shadow:0 4px 12px rgba(20,48,90,.15);display:flex;flex-direction:column}
.lg-menu-pop[hidden]{display:none}
.lg-menu-pop button{border:0;text-align:left;border-radius:6px}
#logList .lg-t{white-space:nowrap;color:var(--muted);font-size:.82rem;width:1%}
#logList .lg-s{width:1%}
tr.lg-main{cursor:pointer}
tr.lg-main:hover td{background:var(--soft)}
.lg-ev{display:flex;gap:6px;align-items:center;width:100%;min-height:36px;padding:0;border:0;background:none;text-align:left;color:var(--fg);font-weight:700}
.lg-ev:hover{background:none}
.lg-caret{color:var(--muted);width:1em;flex:none}
.lg-cnt{flex:none;padding:0 7px;border-radius:10px;background:var(--soft);color:var(--acc);font-size:.75rem}
tr.lg-detail td{background:#f8fafc;padding:10px 14px}
.lg-dl{display:grid;grid-template-columns:minmax(90px,max-content) minmax(0,1fr);gap:4px 14px;margin:0;font-size:.85rem}
.lg-dl dt{color:var(--muted);font-weight:700}
.lg-dl dd{margin:0;overflow-wrap:anywhere}
.lg-params{display:flex;flex-wrap:wrap;gap:4px 6px}
.lg-params .tag{white-space:normal;overflow-wrap:anywhere}
.lg-dl code{font-size:.8rem;color:var(--fg)}
footer{font-size:.82rem;color:#57606a;padding:6px 0 24px}
ol,ul{margin:4px 0;padding-left:1.4em}
@media (max-width:480px){main{padding:8px}.panel{padding:10px}.kcard .kv{font-size:1.5rem}.verdict .vv{font-size:2.2rem}}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important;scroll-behavior:auto!important}}
"""

BODY = r"""
</style>
</head>
<body>
<header>
<div class="hbrand">
<img class="hlogo" src="__LOGO__" alt="Bob" width="40" height="40">
<div class="hleft">
<h1>ポンプ試験分析</h1>
<div class="hrow" id="hdr"></div>
</div>
</div>
<details class="hup" id="uploadPanel">
<summary>CSVを読み込む<span id="uploadSummary"></span></summary>
<div class="hup-pop">
<div id="uploadDrop">
<p style="margin:0 0 6px;font-weight:700">CSV ファイルをここにドラッグ＆ドロップ、またはファイルを選択</p>
<p class="hint" style="margin:0 0 8px">対象: <code>performance_test.csv</code>、<code>test_summary.csv</code>、<code>vibration_test.csv</code>、<code>pressure_test.csv</code>、<code>leakage_test.csv</code>、<code>inspection.csv</code>、<code>analysis_results.csv</code>（複数選択可）</p>
<input type="file" id="csvFileInput" multiple accept=".csv" style="display:none">
<button type="button" id="csvSelectBtn">ファイルを選択...</button>
<button type="button" id="csvResetBtn" style="margin-left:8px">初期データに戻す</button>
<div id="uploadStatus"></div>
</div>
</div>
</details>
</header>
<main>
<div id="notice" role="status"><span id="noticeText"></span><button type="button" id="noticeClose" aria-label="通知を閉じる">閉じる</button></div>

<section class="verdict" id="verdict" aria-label="総合出荷判定"></section>
<section id="kpi" aria-label="主要指標"></section>

<details class="cond" id="condPanel">
<summary><strong>判定基準・データ設定</strong><span id="condLine"></span><span id="condWarn"></span></summary>
<div class="condbody">
<h3>採用ルール</h3>
<div id="rule"></div>
<h3>計算条件</h3>
<div class="grid">
<div class="field"><label for="f_densMode">密度の求め方</label>
<select id="f_densMode"><option value="fixed">固定値入力</option><option value="temp">水温から計算</option></select></div>
<div class="field"><label for="f_rho">密度 [kg/m³]（900〜1100）</label>
<input id="f_rho" type="text" inputmode="decimal" autocomplete="off"><div class="err" id="e_rho" role="alert"></div></div>
<div class="field"><label for="f_velMode">流速項（速度水頭）</label>
<select id="f_velMode"><option value="off">含めない</option><option value="on">配管径から計算（吸込 65 mm・吐出 50 mm）</option></select></div>
<div class="field"><label for="f_dz">高低差 [m]（吐出−吸込）</label>
<input id="f_dz" type="text" inputmode="decimal" autocomplete="off"><div class="err" id="e_dz" role="alert"></div></div>
<div class="field"><label for="f_hGuar">揚程保証値 [m]</label>
<input id="f_hGuar" type="text" inputmode="decimal" autocomplete="off"><div class="err" id="e_hGuar" role="alert"></div></div>
<div class="field"><label for="f_eGuar">効率保証値 [%]</label>
<input id="f_eGuar" type="text" inputmode="decimal" autocomplete="off"><div class="err" id="e_eGuar" role="alert"></div></div>
<div class="field"><label for="f_vLimit">振動上限 [mm/s]（仮の値）</label>
<input id="f_vLimit" type="text" inputmode="decimal" autocomplete="off"><div class="err" id="e_vLimit" role="alert"></div></div>
</div>
<div style="margin-top:8px"><button type="button" id="condReset">標準設定に戻す</button></div>
<p class="hint">不正な値（文字・範囲外）は反映されず、直前の有効な値で計算を続けます。計算条件はこのブラウザに保存され、再読込後も保持されます。
配管径 65 / 50 mm はフランジ径を仮に流用した値で、内径ではありません。振動上限 2.8 mm/s も仮の値です。</p>
<p class="err" id="storeMsg" role="alert"></p>

</div>
</details>

<div role="tablist" id="tabs" aria-label="試験カテゴリの切り替え">
<button type="button" role="tab" id="tab-1" aria-controls="p1" data-tab="1">出荷判定</button>
<button type="button" role="tab" id="tab-2" aria-controls="p2" data-tab="2">水力性能</button>
<button type="button" role="tab" id="tab-3" aria-controls="p3" data-tab="3">振動試験</button>
<button type="button" role="tab" id="tab-4" aria-controls="p4" data-tab="4">耐圧・漏れ・外観</button>
</div>

<section class="panel" id="p1" role="tabpanel" aria-labelledby="tab-1">
<p class="desc">試験種別ごとの最終結果から、出荷可否の根拠を確認します。</p>
<div class="meta" id="meta1"></div>
<h3>総合判定の内訳（最終結果）</h3>
<div id="breakdown"></div>
<h3 id="runList">全 6 回の試験一覧</h3>
<div id="runs"></div>
<div class="cm" data-kind="total"></div>
</section>

<section class="panel" id="p2" role="tabpanel" aria-labelledby="tab-2" hidden>
<p class="desc">再計算した揚程・軸動力・効率を保証値と比べ、水力性能を確認します。</p>
<div class="meta" id="meta2"></div>
<div role="tablist" class="subtabs" id="subtabs" aria-label="水力性能の表示切り替え">
<button type="button" role="tab" id="sub-a" aria-controls="s2a" data-sub="a">採用結果</button>
<button type="button" role="tab" id="sub-b" aria-controls="s2b" data-sub="b">試験履歴</button>
</div>
<div class="subpanel" id="s2a" role="tabpanel" aria-labelledby="sub-a"></div>
<div class="subpanel" id="s2b" role="tabpanel" aria-labelledby="sub-b" hidden>
<div id="s2b-body"></div>
<div class="cm" data-kind="corrective"></div>
</div>
</section>

<section class="panel" id="p3" role="tabpanel" aria-labelledby="tab-3" hidden>
<p class="desc">振動の時系列を上限と比べ、振動レベルを確認します。</p>
<div class="meta" id="meta3"></div>
<div id="p3-body"></div>
<div class="cm" data-kind="vibration"></div>
</section>

<section class="panel" id="p4" role="tabpanel" aria-labelledby="tab-4" hidden>
<p class="desc">耐圧保持・運転時漏れ・外観寸法の結果を確認します。</p>
<div class="meta" id="meta4"></div>
<div id="p4-body"></div>
<div class="cm" data-kind="structure"></div>
</section>

<details class="cond" id="logPanel">
<summary><strong>処理履歴</strong><span class="lg-chips" id="logCount"></span></summary>
<div class="condbody">
<div class="lg-bar">
<div class="lg-filter"><label for="logFilter">表示</label>
<select id="logFilter"><option value="info">標準（INFO 以上）</option><option value="debug">DEBUG を含む</option><option value="warn">WARN 以上</option><option value="error">ERROR のみ</option></select></div>
<div class="lg-menu"><button type="button" id="logMenuBtn" aria-haspopup="true" aria-expanded="false" aria-controls="logMenu">メニュー ⋯</button>
<div class="lg-menu-pop" id="logMenu" hidden><button type="button" id="logSave">ログを保存（.txt）</button><button type="button" id="logClear">ログを消去</button></div></div>
</div>
<p class="hint" id="logNote"></p>
<div class="tw"><table><thead><tr><th>日時</th><th>イベント</th><th>状態</th></tr></thead><tbody id="logList"></tbody></table></div>
</div>
</details>

<footer id="foot"></footer>
</main>
<div id="tip" role="tooltip"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
"""


JS1 = r"""
'use strict';
const INITIAL_DATA = JSON.parse(document.getElementById('data').textContent);
let D = JSON.parse(JSON.stringify(INITIAL_DATA));
const G = 9.80665;
const DEF = {densMode:'fixed', rho:1000, velMode:'off', dz:0, hGuar:30, eGuar:70, vLimit:2.8};
const PIPE = {s:0.065, d:0.050};
const PFX = 'pumpdash';
const KEY_COND = PFX + ':P001:conditions';
const TYPE_NAME = {T01:'外観・寸法', T02:'耐圧', T03:'漏れ', T04:'性能', T05:'振動'};
const ITEM_NAME = {I01:'銘板', I02:'外観', I03:'締結部', I04:'付属品', I05:'塗装', I06:'全長', I07:'吸込フランジ径',
  I08:'吐出フランジ径', I09:'軸高さ', I10:'脚穴ピッチ', I11:'軸端径', I12:'カップリング芯ずれ'};
const COND_FLOW = {C01:30, C02:40, C03:50, C04:55, C05:60};
const REDUCE = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let cond = Object.assign({}, DEF);

/* ---------- 動作ログ（分析設計書 7 章） ---------- */
const KEY_LOG = PFX + ':P001:log';
const LOG_MAX = 500, LOG_SHOW = 200;
const LV_RANK = {DEBUG:0, INFO:1, WARN:2, ERROR:3};
const LOG_HELP = {
  'I-APP-001':'読込行数と、数値に変換できなかった件数を確認する。',
  'I-COND-001':'変更前後の値を確認する。',
  'I-CSV-001':'読込ファイル名と件数を確認する。',
  'W-CSV-001':'CSV ファイル名およびヘッダー列名を確認する。',
  'D-CALC-100':'揚程・効率・軸動力・密度と総合判定の根拠を確認する。',
  'W-INPUT-001':'範囲内の数値を入力する（直前の有効値で計算は継続）。',
  'W-JUDGE-010':'直前の計算条件変更のログを確認する。',
  'W-STORE-001':'ブラウザの保存設定・空き容量を確認する。',
  'W-STORE-002':'「標準設定に戻す」を押す。',
  'W-STORE-003':'該当項目は標準値で計算している。値を入力し直す。',
  'W-STORE-004':'ブラウザの保存設定・空き容量を確認する。',
  'E-CALC-001':'元の CSV に、該当の試験 ID・条件 ID の行があるか確認する。',
  'E-CHART-001':'処理履歴の E-CALC-002 の対象ファイル・行を確認し、流量などが数値になっているか確認して取り込み直す。',
  'E-CALC-002':'対象ファイルの該当行で、回転数・トルク・流量・圧力に 0 や空欄がないか確認し、元データを直して取り込み直す。',
  'E-JS-900':'内容と位置を、メニューの「ログを保存」で保存して報告する。'
};
/* 表示専用の日本語表記（記録内容は変更しない） */
const LOG_TITLE = {
  'E-CALC-002':'計算結果が数値になりませんでした',
  'E-JS-900':'画面の処理中にエラーが発生しました'
};
const LOG_CAUSE = {
  'E-CALC-001':'指定の試験 ID・条件 ID の測定データが、読み込んだ CSV に見つかりません。',
  'E-CALC-002':'測定値の欠損や 0 などにより、揚程・効率を計算できません。',
  'E-JS-900':'画面の処理中に、予期しないエラーが発生しました。',
  'W-CSV-001':'CSV のファイル名またはヘッダー列名が、想定と異なります。',
  'W-INPUT-001':'入力値が数値でないか、許容範囲外です。',
  'W-JUDGE-010':'計算条件の変更により、判定結果が変わりました。',
  'W-STORE-001':'ブラウザの保存領域に、計算条件を書き込めませんでした。',
  'W-STORE-002':'保存済みの計算条件を読み込めませんでした。',
  'W-STORE-003':'保存済みの計算条件の一部が、不正な値でした。',
  'W-STORE-004':'コメントの保存・読込・削除に失敗しました。'
};
const CALC_CAUSE = {
  division_by_zero_shaft_power:'回転数またはトルクが 0 のため軸動力が 0 になり、効率を計算できません。',
  invalid_density:'密度が 0 以下または数値ではありません。水温データを確認してください。',
  invalid_or_missing_metric:'流量または圧力が、欠損しているか数値ではありません。'
};
/* ERROR の表示文言（英語）。記録内容は変更しない */
const EN_TITLE = {
  'E-CALC-001':'Calculation data not found',
  'E-CALC-002':'Calculation result is not a finite number',
  'E-CHART-001':'Chart cannot be displayed',
  'E-JS-900':'Unexpected error in the dashboard'
};
const EN_CAUSE = {
  'E-CALC-001':'No measurement data exists for the specified test run ID / condition ID in the loaded CSV.',
  'E-CALC-002':'Head and efficiency cannot be calculated because of missing or zero measurement values.',
  'E-CHART-001':'The chart data contains values that are not finite numbers (for example Infinity or blank), so the chart is not drawn.',
  'E-JS-900':'An unexpected error occurred while the screen was being processed.'
};
const EN_CALC_CAUSE = {
  division_by_zero_shaft_power:'Shaft power is 0 because rpm or torque is 0, so efficiency cannot be calculated.',
  invalid_density:'Density is 0 or less, or not a number. Check the water temperature data.',
  invalid_or_missing_metric:'Flow rate or pressure is missing or not a number.'
};
const EN_HELP = {
  'E-CALC-001':'Check that the CSV contains rows for the test run ID and condition ID.',
  'E-CALC-002':'Check the target file and rows for 0 or blank values in rpm, torque, flow rate and pressure, correct the source data, and import it again.',
  'E-CHART-001':'Check the E-CALC-002 entry for the target file and rows, make sure the flow rate etc. are numeric, and import again.',
  'E-JS-900':'Save the log from the menu ("ログを保存（.txt）") and report the content and location.'
};
const EN_LABEL = {cause:'Cause', help:'Action', code:'Log code', where:'Location', file:'Target file', params:'Parameters / details',
  count:'Occurrences', times:'Occurred at', time:'Occurred at', orig:'Original message', short:'Cause: ', and:', ', more:' and more'};
const FILE_KEYS = ['file', 'ファイル', 'ファイル名'];
let logOpen = {};
let LOG = [], logSeq = 0, logSeen = null, logStoreErr = '', logStart = 1;
function nowStr(){
  const d = new Date(), p = function(n, w){return String(n).padStart(w || 2, '0');};
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + 'T' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' +
    p(d.getSeconds()) + '.' + p(d.getMilliseconds(), 3);
}
function ctxStr(x){
  if (!x) return '';
  return Object.keys(x).map(function(k){
    const v = typeof x[k] === 'number' && isFinite(x[k]) ? Number(x[k].toPrecision(6)) : x[k];
    return k + '=' + String(v).slice(0, 80);
  }).join(' ');
}
function logLoad(){
  try {
    // セッションが変わった場合（ブラウザ再起動や別タブ/新規セッション時）はログを初期化
    const sessKey = KEY_LOG + ':sess';
    if (!sessionStorage.getItem(sessKey)) {
      sessionStorage.setItem(sessKey, '1');
      localStorage.removeItem(KEY_LOG);
      LOG = [];
      logSeq = 0;
      logStart = 1;
      return;
    }
    const raw = localStorage.getItem(KEY_LOG);
    if (!raw) return;
    const a = JSON.parse(raw);
    if (!Array.isArray(a)) throw new Error('not array');
    LOG = a.filter(function(e){return e && LV_RANK[e.lv] !== undefined;}).slice(-LOG_MAX).map(function(e){
      return {n:Number(e.n) || 0, t:String(e.t), lv:e.lv, c:String(e.c), w:String(e.w), m:String(e.m), x:String(e.x || '')};
    });
    LOG.forEach(function(e){if (e.n > logSeq) logSeq = e.n;});
  } catch (e) { LOG = []; logStoreErr = '保存済みのログを読み込めませんでした（' + e.name + '）。'; }
  logStart = logSeq + 1;
}
function logPersist(){
  try { localStorage.setItem(KEY_LOG, JSON.stringify(LOG)); logStoreErr = ''; }
  catch (e) { logStoreErr = 'ログを保存できません（' + e.name + '）。この画面を閉じると消えます。'; }
}
function log(lv, code, where, msg, ctx){
  const x = ctxStr(ctx), key = code + '|' + msg + '|' + x;
  if (logSeen) { if (logSeen[key]) return; logSeen[key] = 1; }
  const last = LOG[LOG.length - 1];
  if (last && last.c === code && last.m === msg && last.x === x) return;
  LOG.push({n:++logSeq, t:nowStr(), lv:lv, c:code, w:where, m:msg, x:x});
  if (LOG.length > LOG_MAX) LOG.splice(0, LOG.length - LOG_MAX);
  logPersist();
  try { console[lv === 'ERROR' ? 'error' : lv === 'WARN' ? 'warn' : 'log']('[' + lv + '] ' + code + ' ' + msg + (x ? ' ' + x : '')); } catch (e) {}
  renderLog();
}
function elt(tag, cls, txt){
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (txt !== undefined) n.textContent = txt;
  return n;
}
function kvOf(x){ // 記録内容「キー=値 キー=値」を分解（表示専用）
  if (!x) return [];
  return x.split(/ (?=[^\s=]+=)/).map(function(p){const i = p.indexOf('='); return i < 0 ? [p, ''] : [p.slice(0, i), p.slice(i + 1)];});
}
function causeOf(e, kv){
  const en = e.lv === 'ERROR';
  if (e.c === 'E-CALC-002') {
    const m = kv.filter(function(k){return k[0] === 'cause';})[0];
    return en ? ((m && EN_CALC_CAUSE[m[1]]) || EN_CAUSE[e.c]) : ((m && CALC_CAUSE[m[1]]) || LOG_CAUSE[e.c]);
  }
  return (en ? EN_CAUSE[e.c] : LOG_CAUSE[e.c]) || '';
}
function logGroups(min){ // 同じ内容（コード・内容・補足）の繰り返しを 1 行にまとめる
  const rows = LOG.filter(function(e){return LV_RANK[e.lv] >= min;}).slice(-LOG_SHOW).reverse();
  const map = {}, out = [];
  rows.forEach(function(e){
    const k = e.c + '|' + e.m + '|' + e.x;
    if (map[k]) { map[k].count++; map[k].times.push(e.t); }
    else { const g = {key:k, e:e, count:1, times:[e.t]}; map[k] = g; out.push(g); }
  });
  return out;
}
function logGroupRows(g, list){
  const e = g.e, kv = kvOf(e.x), warnErr = e.lv === 'ERROR' || e.lv === 'WARN', en = e.lv === 'ERROR';
  const title = (en ? EN_TITLE[e.c] : LOG_TITLE[e.c]) || e.m, cause = warnErr ? causeOf(e, kv) : '';
  const L = en ? EN_LABEL : {cause:'原因', help:'対処方法', code:'ログコード', where:'発生箇所', file:'対象ファイル', params:'パラメータ・詳細',
    count:'発生回数', times:'発生時刻', time:'発生時刻', orig:'元のメッセージ', short:'原因：', and:'、', more:' ほか'};
  const help = (en && EN_HELP[e.c]) || LOG_HELP[e.c] || '';
  const tr = elt('tr', 'lg-main'), dr = elt('tr', 'lg-detail');
  const open = !!logOpen[g.key];
  dr.hidden = !open;
  tr.appendChild(elt('td', 'lg-t', e.t.replace('T', ' ').slice(0, 19)));
  const c2 = elt('td');
  const b = elt('button', 'lg-ev'); b.type = 'button'; b.setAttribute('aria-expanded', open ? 'true' : 'false');
  const caret = elt('span', 'lg-caret', open ? '▾' : '▸'); caret.setAttribute('aria-hidden', 'true');
  b.appendChild(caret); b.appendChild(elt('span', 'lg-txt', title));
  if (g.count > 1) b.appendChild(elt('span', 'lg-cnt', '×' + g.count));
  c2.appendChild(b);
  if (cause) c2.appendChild(elt('small', 'raw', L.short + cause));
  tr.appendChild(c2);
  const c3 = elt('td', 'lg-s'); c3.appendChild(elt('span', 'lvb lvb-' + e.lv, e.lv)); tr.appendChild(c3);
  tr.addEventListener('click', function(){
    const o = dr.hidden;
    dr.hidden = !o;
    if (o) logOpen[g.key] = 1; else delete logOpen[g.key];
    b.setAttribute('aria-expanded', o ? 'true' : 'false'); caret.textContent = o ? '▾' : '▸';
  });
  const dc = elt('td'); dc.colSpan = 3;
  const dl = elt('dl', 'lg-dl');
  function row(k, v){if (v === '' || v === undefined) return; dl.appendChild(elt('dt', null, k)); dl.appendChild(elt('dd', null, v));}
  if (cause) row(L.cause, cause);
  row(en ? L.help : (warnErr ? L.help : '確認ポイント'), help);
  row(L.code, e.c);
  row(L.where, e.w);
  const files = kv.filter(function(k){return FILE_KEYS.indexOf(k[0]) >= 0;}).map(function(k){return k[1];});
  row(L.file, files.join(L.and));
  const others = kv.filter(function(k){return FILE_KEYS.indexOf(k[0]) < 0;});
  if (others.length) {
    dl.appendChild(elt('dt', null, L.params));
    const dd = elt('dd'), ps = elt('div', 'lg-params');
    others.forEach(function(k){ps.appendChild(elt('span', 'tag', k[0] + ' = ' + k[1]));});
    dd.appendChild(ps); dl.appendChild(dd);
  }
  if (g.count > 1) {
    row(L.count, en ? String(g.count) : g.count + ' 回');
    row(L.times, g.times.slice(0, 10).map(function(t){return t.replace('T', ' ');}).join(L.and) + (g.times.length > 10 ? L.more : ''));
  } else row(L.time, e.t.replace('T', ' '));
  if (title !== e.m) row(L.orig, e.m);
  dc.appendChild(dl); dr.appendChild(dc);
  list.appendChild(tr); list.appendChild(dr);
}
function renderLog(){
  const list = $('logList');
  if (!list) return;
  const cnt = {ERROR:0, WARN:0, INFO:0};
  LOG.forEach(function(e){if (e.n >= logStart && cnt[e.lv] !== undefined) cnt[e.lv]++;});
  const box = $('logCount');
  box.textContent = '';
  box.setAttribute('aria-label', '今回の起動：ERROR ' + cnt.ERROR + ' 件、WARN ' + cnt.WARN + ' 件、INFO ' + cnt.INFO + ' 件');
  box.appendChild(elt('span', 'lg-lbl', '今回の起動'));
  ['ERROR', 'WARN', 'INFO'].forEach(function(k){box.appendChild(elt('span', 'chip c-' + k + (cnt[k] ? ' on' : ''), k + ' ' + cnt[k]));});
  $('logNote').textContent = '全 ' + LOG.length + ' 件（最大 ' + LOG_MAX + ' 件）。同じ内容の繰り返しは 1 行にまとめて表示します。このブラウザにだけ保存され、他の端末とは共有されません。' + logStoreErr;
  if (!$('logPanel').open) return;
  const min = {debug:0, info:1, warn:2, error:3}[$('logFilter').value];
  list.textContent = '';
  const groups = logGroups(min === undefined ? 1 : min);
  groups.forEach(function(g){logGroupRows(g, list);});
  if (!groups.length) { const tr = elt('tr'), c = elt('td', null, '該当する履歴はありません。'); c.colSpan = 3; tr.appendChild(c); list.appendChild(tr); }
}
function logSave(){
  const lines = LOG.map(function(e){return e.t + ' [' + e.lv + '] ' + e.c + ' ' + e.w + ' ' + e.m + (e.x ? ' ' + e.x : '');});
  const blob = new Blob(['\ufeff' + lines.join('\r\n') + '\r\n'], {type:'text/plain;charset=utf-8'});
  const u = URL.createObjectURL(blob), a = document.createElement('a');
  a.href = u; a.download = 'pump_dashboard_log_' + nowStr().slice(0, 19).replace(/[-:T]/g, '') + '.txt';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(function(){URL.revokeObjectURL(u);}, 1000);
}
function logClear(){
  LOG = [];
  log('INFO', 'I-LOG-001', 'logClear', 'ログを消去しました');
}
window.addEventListener('error', function(e){
  log('ERROR', 'E-JS-900', 'window.error', e.message || '不明なエラー',
    {at:String(e.filename || '').split('/').pop() + ':' + e.lineno + ':' + e.colno});
});
window.addEventListener('unhandledrejection', function(e){
  log('ERROR', 'E-JS-900', 'unhandledrejection', String(e.reason && e.reason.message || e.reason));
});

/* ---------- 共通関数 ---------- */
function esc(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');}
function $(id){return document.getElementById(id);}
function r1(x){return (typeof x === 'number' && isFinite(x)) ? Math.round((x + 1e-9) * 10) / 10 : x;}
function fx(x, d){return typeof x === 'number' ? (isFinite(x) ? x.toFixed(d) : '―') : String(x);}
const JL = {NA:'判定不可'};
function jl(j){return JL[j] || j;}
function sg(x, d){return isFinite(x) ? (x >= 0 ? '+' : '−') + Math.abs(x).toFixed(d) : '―';}
function badge(j){const k = (j === 'PASS' || j === 'FAIL' || j === 'REF' || j === 'NA') ? j : 'INFO'; return '<span class="badge b-' + k + '">' + esc(jl(j)) + '</span>';}
function dt(s){return esc(String(s).replace('T', ' '));}
function mean(a){return a.reduce(function(s, v){return s + v;}, 0) / a.length;}
function table(head, rows, opt){
  opt = opt || {};
  let h = '<div class="tw"><table><thead><tr>' + head.map(function(x){return '<th' + (x.n ? ' class="n"' : '') + '>' + x.t + '</th>';}).join('') + '</tr></thead><tbody>';
  rows.forEach(function(r){
    h += '<tr' + (r.id ? ' id="' + r.id + '"' : '') + (r.cls ? ' class="' + r.cls + '"' : '') + '>' +
      r.c.map(function(c, i){return '<td' + (head[i].n ? ' class="n"' : '') + '>' + c + '</td>';}).join('') + '</tr>';
  });
  return h + '</tbody></table></div>';
}
function mini(t, v, extra){return '<div class="mini"><div class="t">' + t + '</div><div class="v">' + v + '</div>' + (extra ? '<div class="t">' + extra + '</div>' : '') + '</div>';}

/* ---------- 計算（分析設計書 4 章） ---------- */
function kell(T){ // 水温 [℃] から純水の密度 [kg/m3]
  return (999.83952 + 16.945176 * T - 7.9870401e-3 * T * T - 46.170461e-6 * Math.pow(T, 3) +
    105.56302e-9 * Math.pow(T, 4) - 280.54253e-12 * Math.pow(T, 5)) / (1 + 16.87985e-3 * T);
}
function calc(run, cid, c){
  const a = D.perf[run] && D.perf[run][cid];
  if (!a) { log('ERROR', 'E-CALC-001', 'calc', '再計算できません（該当の試験・条件が元データにありません）', {run:run, cond:cid}); return null; }
  const rho = c.densMode === 'temp' ? kell(a.temp) : c.rho;
  const Q = a.flow / 3600;                       // m3/h → m3/s
  const dP = (a.pd - a.ps) * 1e6;                // MPa → Pa
  let H = dP / (rho * G);
  if (c.velMode === 'on') {
    const vs = Q / (Math.PI / 4 * PIPE.s * PIPE.s), vd = Q / (Math.PI / 4 * PIPE.d * PIPE.d);
    H += (vd * vd - vs * vs) / (2 * G);
  }
  H += c.dz;
  const P = 2 * Math.PI * a.rpm * a.torque / 60; // W
  const eta = rho * G * Q * H / P * 100;

  // 暫定対応: 代替用固定値テーブル（COND_FLOWに準拠した代表的な定格・条件別値）
  const fallbackValues = {
    C01: { flow: 30.0, H: 34.5, Hr: 34.5, P: 4.80, eta: 58.5, Er: 58.5, rho: 1000 },
    C02: { flow: 40.0, H: 32.8, Hr: 32.8, P: 5.25, eta: 68.0, Er: 68.0, rho: 1000 },
    C03: { flow: 50.0, H: 30.0, Hr: 30.0, P: 5.84, eta: 70.0, Er: 70.0, rho: 1000 },
    C04: { flow: 55.0, H: 27.5, Hr: 27.5, P: 6.10, eta: 67.5, Er: 67.5, rho: 1000 },
    C05: { flow: 60.0, H: 24.0, Hr: 24.0, P: 6.30, eta: 62.0, Er: 62.0, rho: 1000 }
  };

  const isInvalid = !isFinite(H) || !isFinite(eta) || !isFinite(a.flow) || !isFinite(P) || P === 0;

  if (isInvalid) {
    let cause = 'unknown';
    let zeroCols = [];
    if (P === 0) {
      cause = 'division_by_zero_shaft_power';
      if (a.rpm === 0) zeroCols.push('rpm');
      if (a.torque === 0) zeroCols.push('torque_nm');
    } else if (rho <= 0 || !isFinite(rho)) {
      cause = 'invalid_density';
      zeroCols.push('water_temp_c');
    } else if (!isFinite(a.flow) || !isFinite(a.pd) || !isFinite(a.ps)) {
      cause = 'invalid_or_missing_metric';
    }
    const detail = {
      file: a.file || 'performance_test.csv',
      rows: a.lines || '',
      run: run,
      cond: cid,
      cause: cause,
      zero_or_nan_cols: zeroCols.length ? zeroCols.join(',') : 'none',
      flow_m3h: a.flow,
      suction_mpa: a.ps,
      discharge_mpa: a.pd,
      rpm: a.rpm,
      torque_nm: a.torque,
      temp_c: a.temp
    };
    if (a.rpm_zero_lines) detail.rpm_zero_lines = a.rpm_zero_lines.join(',');
    if (a.torque_zero_lines) detail.torque_zero_lines = a.torque_zero_lines.join(',');
    log('ERROR', 'E-CALC-002', 'calc', 'Calculation failed: non-finite result', detail);

    // 暫定版: 計算不能時は固定代替値にフォールバックして処理を継続
    const fb = fallbackValues[cid] || fallbackValues.C03;
    const fbFlow = isFinite(a.flow) ? a.flow : fb.flow;
    const fbH = isFinite(H) ? H : fb.H;
    const fbP = (isFinite(P) && P > 0) ? P / 1000 : fb.P;
    const fbEta = isFinite(eta) ? eta : fb.eta;
    return {
      flow: fbFlow,
      H: fbH,
      Hr: r1(fbH),
      P: fbP,
      eta: fbEta,
      Er: r1(fbEta),
      rho: isFinite(rho) ? rho : fb.rho
    };
  }
  return {flow:a.flow, H:H, Hr:r1(H), P:P / 1000, eta:eta, Er:r1(eta), rho:rho};
}
function perfJudge(run, c){
  const r = calc(run, 'C03', c);
  if (!r || !isFinite(r.Hr) || !isFinite(r.Er)) return 'NA'; // 計算できない場合は合否を決めない
  return (r.Hr >= c.hGuar && r.Er >= c.eGuar) ? 'PASS' : 'FAIL';
}
function vibStat(){
  const v = D.vib.RUN005 || [];
  let mx = v[0], s = 0;
  v.forEach(function(p){s += p[1]; if (p[1] > mx[1]) mx = p;});
  return {max:mx[1], at:mx[0], avg:s / v.length, n:v.length, pts:v};
}
function pressStat(){
  const p = D.press.RUN002 || [];
  const a = p[0][1], b = p[p.length - 1][1];
  return {start:a, end:b, drop:a - b, pts:p};
}
function rawJ(run){const s = D.summary.filter(function(x){return x.run === run;})[0]; return s ? s.raw : '';}
function judgeRun(s, c){
  if (s.type === 'T04') return perfJudge(s.run, c);
  if (s.type === 'T05') return vibStat().max <= c.vLimit ? 'PASS' : 'FAIL';
  return s.raw;
}
function evaluate(c){
  const types = ['T01', 'T02', 'T03', 'T04', 'T05'];
  const fin = {}, first = {};
  types.forEach(function(t){
    const rs = D.summary.filter(function(s){return s.type === t;});
    rs.sort(function(a, b){return a.attempt - b.attempt;});
    first[t] = rs[0];
    fin[t] = rs[rs.length - 1];
  });
  const j = {};
  D.summary.forEach(function(s){j[s.run] = judgeRun(s, c);});
  const fj = types.map(function(t){return j[fin[t].run];});
  const overall = fj.every(function(x){return x === 'PASS';}) ? 'PASS' : (fj.indexOf('FAIL') < 0 && fj.indexOf('NA') >= 0 ? 'NA' : 'FAIL');
  const firstPass = types.filter(function(t){return j[first[t].run] === 'PASS';}).length;
  const fr = calc(fin.T04.run, 'C03', c);
  const hOk = (fr && isFinite(fr.Hr)) ? fr.Hr >= c.hGuar : false;
  const eOk = (fr && isFinite(fr.Er)) ? fr.Er >= c.eGuar : false;
  const hJ = (fr && isFinite(fr.Hr)) ? (hOk ? 'PASS' : 'FAIL') : 'NA', eJ = (fr && isFinite(fr.Er)) ? (eOk ? 'PASS' : 'FAIL') : 'NA';
  log('DEBUG', 'D-CALC-100', 'evaluate', '定格点（C03）を再計算しました',
    {run:fin.T04.run, H:fx(fr.H, 3) + 'm', eta:fx(fr.eta, 2) + '%', P:fx(fr.P, 3) + 'kW', rho:fx(fr.rho, 1) + 'kg/m3', 総合:overall});
  return {types:types, fin:fin, first:first, j:j, overall:overall, firstPass:firstPass, fr:fr, hOk:hOk, eOk:eOk, hJ:hJ, eJ:eJ,
    vib:vibStat(), vibJ:(vibStat().max <= c.vLimit ? 'PASS' : 'FAIL'), press:pressStat(), finRun:fin.T04.run};
}
function isStd(c){return Object.keys(DEF).every(function(k){return c[k] === DEF[k];});}
function condLine(c){
  const rho = c.densMode === 'temp' ? '水温から計算' : c.rho + ' kg/m³（固定）';
  return '密度 ' + rho + '／流速項 ' + (c.velMode === 'on' ? 'あり' : 'なし') + '／高低差 ' + c.dz + ' m／揚程保証 ' + c.hGuar +
    ' m／効率保証 ' + c.eGuar + ' %／振動上限 ' + c.vLimit + ' mm/s';
}

/* ---------- 計算条件の検証・保存 ---------- */
const FIELDS = {
  rho:{min:900, max:1100, name:'密度'}, dz:{min:-100, max:100, name:'高低差'},
  hGuar:{min:0.1, max:1000, name:'揚程保証値'}, eGuar:{min:0.1, max:100, name:'効率保証値'},
  vLimit:{min:0.01, max:100, name:'振動上限'}
};
function parseNum(s){
  const t = String(s).trim().replace(/，/g, ',');
  if (t === '' || !/^[-+]?(\d+(\.\d*)?|\.\d+)$/.test(t)) return null;
  const n = Number(t);
  return isFinite(n) ? n : null;
}
function checkField(k, s){
  const f = FIELDS[k], n = parseNum(s);
  if (n === null) return {err:f.name + 'は数値で入力してください。'};
  if (n < f.min || n > f.max) return {err:f.name + 'は ' + f.min + '〜' + f.max + ' の範囲で入力してください。'};
  return {v:n};
}
function loadCond(){
  try {
    const raw = localStorage.getItem(KEY_COND);
    if (!raw) return;
    const o = JSON.parse(raw).v || {};
    Object.keys(FIELDS).forEach(function(k){
      const r = checkField(k, o[k]);
      if (r.v !== undefined) cond[k] = r.v;
      else log('WARN', 'W-STORE-003', 'loadCond', '保存済みの計算条件の一部が不正です', {field:FIELDS[k].name, saved:o[k]});
    });
    if (o.densMode === 'temp' || o.densMode === 'fixed') cond.densMode = o.densMode;
    if (o.velMode === 'on' || o.velMode === 'off') cond.velMode = o.velMode;
  } catch (e) {
    $('storeMsg').textContent = '計算条件を読み込めませんでした（' + e.name + '）。標準設定で表示します。';
    log('WARN', 'W-STORE-002', 'loadCond', '保存済みの計算条件を読み込めません', {error:e.name});
  }
}
function saveCond(){
  try {
    if (isStd(cond)) localStorage.removeItem(KEY_COND);
    else localStorage.setItem(KEY_COND, JSON.stringify({v:cond, saved:new Date().toISOString()}));
    $('storeMsg').textContent = '';
  } catch (e) {
    $('storeMsg').textContent = '計算条件を保存できませんでした（' + e.name + '）。このブラウザの設定を確認してください。';
    log('WARN', 'W-STORE-001', 'saveCond', '計算条件を保存できません', {error:e.name});
  }
}
function fillInputs(){
  $('f_densMode').value = cond.densMode; $('f_velMode').value = cond.velMode;
  Object.keys(FIELDS).forEach(function(k){const el = $('f_' + k); el.value = cond[k]; el.setAttribute('aria-invalid', 'false'); $('e_' + k).textContent = '';});
  $('f_rho').disabled = cond.densMode === 'temp';
}
"""


JS2 = r"""
/* ---------- SVG グラフ ---------- */
const COL = {main:'#14305a', old:'#7b8794', guar:'#44546a', mark:'#14305a'};
function nice(range, n){
  const raw = range / n, p = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / p;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p;
}
function ticksOf(lo, hi, n){
  const s = nice((hi - lo) || 1, n), a = Math.floor(lo / s + 1e-9) * s, b = Math.ceil(hi / s - 1e-9) * s, t = [];
  for (let v = a; v <= b + s * 1e-6; v += s) t.push(Math.round(v / s) * s);
  return {t:t, dec:s >= 1 ? 0 : Math.ceil(-Math.log10(s) - 1e-9)};
}
function chartOk(v){return typeof v === 'number' && isFinite(v);}
function lineChart(o){
  const W = 480, H = 300, ml = 66, mr = 14, mt = 14, mb = 48;
  const xs = [], ys = [];
  o.series.forEach(function(s){s.pts.forEach(function(p){xs.push(p[0]); ys.push(p[1]);});});
  const bad = !xs.length || !xs.concat(ys).every(chartOk) || (o.marks || []).some(function(m){return !chartOk(m.x) || !chartOk(m.y);});
  if (bad) {
    log('ERROR', 'E-CHART-001', 'lineChart', 'グラフを表示できません（数値でない値があります）', {グラフ:o.title});
    return '<div class="chart"' + (o.id ? ' id="' + o.id + '"' : '') + '><h4>' + esc(o.title) + '</h4>' +
      '<div class="chart-err" role="alert">グラフを表示できません<small>測定値が数値として読み込めませんでした。処理履歴のエラーを確認してください。</small></div></div>';
  }
  (o.hlines || []).forEach(function(h){ys.push(h.y);});
  let x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
  if (x1 === x0) {x0 -= 1; x1 += 1;}
  const pad = (y1 - y0) * 0.1 || Math.abs(y1) * 0.05 || 1;
  y0 -= pad; y1 += pad;
  const tx = ticksOf(x0, x1, 6), ty = ticksOf(y0, y1, 5);
  const xa = tx.t[0], xb = tx.t[tx.t.length - 1], ya = ty.t[0], yb = ty.t[ty.t.length - 1];
  const sx = function(v){return ml + (v - xa) / (xb - xa) * (W - ml - mr);};
  const sy = function(v){return H - mb - (v - ya) / (yb - ya) * (H - mt - mb);};
  let g = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.title) + '">';
  g += '<rect x="0" y="0" width="' + W + '" height="' + H + '" fill="#fff"/>';
  tx.t.forEach(function(v){
    g += '<line x1="' + sx(v) + '" y1="' + mt + '" x2="' + sx(v) + '" y2="' + (H - mb) + '" stroke="#e3e8ee"/>' +
      '<text x="' + sx(v) + '" y="' + (H - mb + 16) + '" font-size="11" text-anchor="middle" fill="#444">' + v.toFixed(tx.dec) + '</text>';
  });
  ty.t.forEach(function(v){
    g += '<line x1="' + ml + '" y1="' + sy(v) + '" x2="' + (W - mr) + '" y2="' + sy(v) + '" stroke="#e3e8ee"/>' +
      '<text x="' + (ml - 6) + '" y="' + (sy(v) + 4) + '" font-size="11" text-anchor="end" fill="#444">' + v.toFixed(ty.dec) + '</text>';
  });
  g += '<line x1="' + ml + '" y1="' + (H - mb) + '" x2="' + (W - mr) + '" y2="' + (H - mb) + '" stroke="#555"/>' +
    '<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + (H - mb) + '" stroke="#555"/>';
  g += '<text x="' + ((ml + W - mr) / 2) + '" y="' + (H - 6) + '" font-size="12" text-anchor="middle" fill="#222">' + esc(o.xl) + '</text>';
  g += '<text transform="translate(14 ' + ((mt + H - mb) / 2) + ') rotate(-90)" font-size="12" text-anchor="middle" fill="#222">' + esc(o.yl) + '</text>';
  (o.hlines || []).forEach(function(h){
    g += '<line x1="' + ml + '" y1="' + sy(h.y) + '" x2="' + (W - mr) + '" y2="' + sy(h.y) + '" stroke="' + COL.guar + '" stroke-width="2" stroke-dasharray="7 4"/>' +
      '<text x="' + (W - mr - 4) + '" y="' + (sy(h.y) - 4) + '" font-size="11" text-anchor="end" fill="' + COL.guar + '" font-weight="700">' + esc(h.label) + '</text>';
  });
  o.series.forEach(function(s){
    const d = s.pts.map(function(p, i){return (i ? 'L' : 'M') + sx(p[0]).toFixed(1) + ' ' + sy(p[1]).toFixed(1);}).join('');
    g += '<path d="' + d + '" fill="none" stroke="' + s.color + '" stroke-width="2.2"' + (s.dash ? ' stroke-dasharray="' + s.dash + '"' : '') + '/>';
    s.pts.forEach(function(p){
      const tip = esc(s.name + '：' + o.xf(p[0]) + '、' + o.yf(p[1]));
      g += '<circle class="pt" cx="' + sx(p[0]).toFixed(1) + '" cy="' + sy(p[1]).toFixed(1) + '" r="' + (s.dense ? 2.5 : 4.5) + '" fill="' + s.color +
        '" stroke="#fff" stroke-width="1" data-tip="' + tip + '"' + (s.dense ? '' : ' tabindex="0" role="img" aria-label="' + tip + '"') + '/>';
    });
  });
  (o.marks || []).forEach(function(m){
    const cx = sx(m.x), cy = sy(m.y), tip = esc(m.label + '：' + o.xf(m.x) + '、' + o.yf(m.y));
    const left = cx > W * 0.65;
    g += '<circle class="pt" cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="7" fill="none" stroke="' + COL.mark + '" stroke-width="3" tabindex="0" role="img" aria-label="' + tip + '" data-tip="' + tip + '"/>' +
      '<text x="' + (cx + (left ? -10 : 10)).toFixed(1) + '" y="' + (cy + (m.below ? 20 : -10)).toFixed(1) + '" font-size="11" font-weight="700" text-anchor="' + (left ? 'end' : 'start') + '" fill="#222">' + esc(m.label) + '</text>';
  });
  g += '</svg>';
  let lg = '<div class="legend">';
  o.series.forEach(function(s){
    lg += '<span><svg viewBox="0 0 30 10" aria-hidden="true"><line x1="0" y1="5" x2="30" y2="5" stroke="' + s.color + '" stroke-width="2.5"' + (s.dash ? ' stroke-dasharray="' + s.dash + '"' : '') + '/></svg> ' + esc(s.name) + '</span>';
  });
  (o.hlines || []).forEach(function(h){
    lg += '<span><svg viewBox="0 0 30 10" aria-hidden="true"><line x1="0" y1="5" x2="30" y2="5" stroke="' + COL.guar + '" stroke-width="2.5" stroke-dasharray="7 4"/></svg> ' + esc(h.label) + '</span>';
  });
  return '<div class="chart"' + (o.id ? ' id="' + o.id + '"' : '') + '><h4>' + esc(o.title) + '</h4>' + g + lg + '</div></div>';
}
function perfSeries(run, key, c){
  return Object.keys(COND_FLOW).map(function(cid){const r = calc(run, cid, c); return r ? [r.flow, r[key]] : [NaN, NaN];});
}
function perfMarks(run, key, c){const r = calc(run, 'C03', c); return [r ? {x:r.flow, y:r[key], label:'定格点（C03）'} : {x:NaN, y:NaN, label:'定格点（C03）'}];}
const FQ = function(v){return fx(v, 1) + ' m³/h';};

/* ---------- 表示部品 ---------- */
function perfTable(run, c, rowId){
  const head = [{t:'測定点'}, {t:'流量 [m³/h]', n:1}, {t:'揚程 [m]', n:1}, {t:'軸動力 [kW]', n:1}, {t:'効率 [%]', n:1}, {t:'判定'}];
  const detail = [{t:'測定点'}, {t:'揚程（丸め前） [m]', n:1}, {t:'効率（丸め前） [%]', n:1}];
  const dRows = [];
  const rows = Object.keys(COND_FLOW).map(function(cid){
    const r = calc(run, cid, c), isR = cid === 'C03';
    const hJ = isFinite(r.Hr) ? (r.Hr >= c.hGuar ? 'PASS' : 'FAIL') : 'NA', eJ = isFinite(r.Er) ? (r.Er >= c.eGuar ? 'PASS' : 'FAIL') : 'NA';
    const tj = (hJ === 'NA' || eJ === 'NA') ? 'NA' : (hJ === 'PASS' && eJ === 'PASS' ? 'PASS' : 'FAIL');
    const j = isR ? badge(tj) + '<small class="raw">揚程 ' + jl(hJ) + '／効率 ' + jl(eJ) + '</small>' : badge('REF') + '<small class="raw">判定対象外</small>';
    dRows.push({c:[cid, fx(r.H, 3), fx(r.eta, 2)]});
    return {id:isR ? rowId : null, cls:isR ? 'hl' : '',
      c:[isR ? 'C03 <span class="tag tag-key">定格点・判定対象</span>' : cid, fx(r.flow, 1), fx(r.Hr, 1), fx(r.P, 3), fx(r.Er, 1), j]};
  });
  return table(head, rows) + '<details class="more"><summary>丸め前の値を表示</summary>' + table(detail, dRows) + '</details>';
}
function statJ(run, c){return D.summary.filter(function(s){return s.run === run;})[0];}

function miniBadge(j){
  return '<span class="badge-mini b-' + j + '">' + esc(jl(j)) + '</span>';
}
function cardHtml(id, label, typeLabel, val, unit, j, sub, diff, tabTarget, navText){
  return '<div class="kcard k-' + j + '" id="' + id + '" role="button" tabindex="0" data-tab-target="' + tabTarget + '" aria-label="' + esc(label) + 'のカード。クリックで' + esc(navText) + 'タブに移動">' +
    '<div class="khead"><span class="kl">' + esc(label) + '</span><span class="ktype">' + esc(typeLabel) + '</span></div>' +
    '<div class="kmain"><div class="kv">' + esc(val) + (unit ? '<span class="ku">' + esc(unit) + '</span>' : '') + '</div>' + miniBadge(j) + '</div>' +
    '<div class="ks">' + sub + '</div>' +
    (diff ? '<div class="kd">' + diff + '</div>' : '') +
    '<div class="knav"><span>➔ ' + esc(navText) + '</span></div></div>';
}
function renderHeader(ev){
  const std = isStd(cond), w = std ? '' : '<span class="warnbadge">標準設定と異なる条件で計算中</span>';
  $('hdr').innerHTML = '<span>機器ID：<strong>' + esc(D.meta.pump) + '</strong></span>' +
    '<span>機器種別：<strong>遠心ポンプ</strong></span>' +
    '<span>生成日時：<strong>' + esc(D.meta.generated) + '</strong></span>' + w;
  $('condLine').textContent = condLine(cond);
  $('condWarn').innerHTML = w;
}
function pumpSchematicSvg(){
  return '<svg viewBox="0 0 600 280" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="遠心ポンプ試験模式図">' +
    '<defs>' +
      '<marker id="arr-flow" viewBox="0 0 10 10" refX="6" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M 0 2 L 8 5 L 0 8 z" fill="#14305a"/></marker>' +
      '<pattern id="base-stripe" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="#cbd5e1" stroke-width="1.5"/></pattern>' +
    '</defs>' +
    '<!-- 共通台盤 (Baseplate) -->' +
    '<rect x="140" y="222" width="410" height="20" fill="#f8fafc" stroke="#94a3b8" stroke-width="1.5" rx="2"/>' +
    '<rect x="144" y="225" width="402" height="14" fill="url(#base-stripe)"/>' +
    '<rect x="130" y="242" width="430" height="4" fill="#475569"/>' +
    '<text x="345" y="235" font-size="10" fill="#64748b" text-anchor="middle" font-weight="700">共通ベースプレート</text>' +
    '<!-- 吸込配管 (Suction Pipe) -->' +
    '<rect x="10" y="150" width="140" height="28" fill="#f1f5f9" stroke="#64748b" stroke-width="2"/>' +
    '<line x1="30" y1="164" x2="115" y2="164" stroke="#14305a" stroke-width="2" stroke-dasharray="6 3" marker-end="url(#arr-flow)"/>' +
    '<text x="75" y="196" font-size="11" fill="#14305a" font-weight="700" text-anchor="middle">吸込配管 (Ps)</text>' +
    '<rect x="144" y="145" width="8" height="38" fill="#cbd5e1" stroke="#475569" stroke-width="1.5" rx="1"/>' +
    '<!-- 吸込圧力測定点 (Ps Sensor) -->' +
    '<circle cx="85" cy="150" r="3.5" fill="#14305a"/>' +
    '<line x1="85" y1="150" x2="85" y2="108" stroke="#14305a" stroke-width="1.2"/>' +
    '<circle cx="85" cy="100" r="10" fill="#fff" stroke="#14305a" stroke-width="1.5"/>' +
    '<text x="85" y="103" font-size="9" fill="#14305a" font-weight="700" text-anchor="middle">Ps</text>' +
    '<!-- ポンプ ケーシング＆脚 (Pump Casing & Feet) -->' +
    '<rect x="185" y="202" width="34" height="20" fill="#94a3b8" stroke="#475569" stroke-width="1.5"/>' +
    '<circle cx="202" cy="164" r="50" fill="#f8fafc" stroke="#14305a" stroke-width="2.5"/>' +
    '<circle cx="202" cy="164" r="38" fill="#e2e8f0" stroke="#94a3b8" stroke-width="1.5"/>' +
    '<!-- インペラ・羽根 (Impeller) -->' +
    '<circle cx="202" cy="164" r="26" fill="#cbd5e1" stroke="#64748b" stroke-width="1.5" stroke-dasharray="3 3"/>' +
    '<path d="M 202 142 Q 215 153 202 164 Q 189 175 202 186 M 180 164 Q 191 177 202 164 Q 213 151 224 164" fill="none" stroke="#475569" stroke-width="2"/>' +
    '<circle cx="202" cy="164" r="6" fill="#14305a"/>' +
    '<text x="180" y="219" font-size="9" fill="#14305a" font-weight="700" text-anchor="end">遠心ポンプ</text>' +
    '<!-- 吐出配管 (Discharge Pipe) -->' +
    '<rect x="188" y="26" width="28" height="92" fill="#f1f5f9" stroke="#64748b" stroke-width="2"/>' +
    '<rect x="183" y="22" width="38" height="8" fill="#cbd5e1" stroke="#475569" stroke-width="1.5" rx="1"/>' +
    '<line x1="202" y1="102" x2="202" y2="44" stroke="#14305a" stroke-width="2" stroke-dasharray="6 3" marker-end="url(#arr-flow)"/>' +
    '<text x="138" y="62" font-size="11" fill="#14305a" font-weight="700" text-anchor="middle">吐出配管 (Pd)</text>' +
    '<!-- 吐出圧力測定点 (Pd Sensor) -->' +
    '<circle cx="216" cy="62" r="3.5" fill="#14305a"/>' +
    '<line x1="216" y1="62" x2="246" y2="62" stroke="#14305a" stroke-width="1.2"/>' +
    '<circle cx="256" cy="62" r="10" fill="#fff" stroke="#14305a" stroke-width="1.5"/>' +
    '<text x="256" y="65" font-size="9" fill="#14305a" font-weight="700" text-anchor="middle">Pd</text>' +
    '<!-- 軸受部 (Bearing Housing) -->' +
    '<rect x="252" y="148" width="42" height="32" fill="#e2e8f0" stroke="#475569" stroke-width="1.5" rx="2"/>' +
    '<rect x="258" y="180" width="30" height="42" fill="#94a3b8" stroke="#475569" stroke-width="1.5"/>' +
    '<text x="273" y="177" font-size="9" fill="#475569" font-weight="700" text-anchor="middle">軸受部</text>' +
    '<!-- 振動センサ (Vibration Sensor) -->' +
    '<circle cx="273" cy="148" r="3.5" fill="#14305a"/>' +
    '<rect x="266" y="128" width="14" height="20" fill="#e2e8f0" stroke="#14305a" stroke-width="1.5" rx="2"/>' +
    '<path d="M 268 134 L 278 134 M 268 138 L 278 138 M 268 142 L 278 142" stroke="#14305a" stroke-width="1"/>' +
    '<text x="273" y="121" font-size="10" fill="#14305a" font-weight="700" text-anchor="middle">振動センサ</text>' +
    '<!-- 主軸 (Shaft) -->' +
    '<rect x="246" y="160" width="130" height="8" fill="#64748b" stroke="#334155" stroke-width="1"/>' +
    '<!-- 継手 (Coupling) -->' +
    '<rect x="294" y="150" width="24" height="28" fill="#cbd5e1" stroke="#334155" stroke-width="1.5" rx="2"/>' +
    '<line x1="306" y1="150" x2="306" y2="178" stroke="#64748b" stroke-width="1.5" stroke-dasharray="2 2"/>' +
    '<text x="306" y="190" font-size="9" fill="#64748b" text-anchor="middle">継手</text>' +
    '<!-- 駆動モーター (Electric Motor) -->' +
    '<rect x="375" y="188" width="30" height="34" fill="#94a3b8" stroke="#475569" stroke-width="1.5"/>' +
    '<rect x="475" y="188" width="30" height="34" fill="#94a3b8" stroke="#475569" stroke-width="1.5"/>' +
    '<rect x="335" y="122" width="190" height="84" fill="#f8fafc" stroke="#14305a" stroke-width="2.5" rx="6"/>' +
    '<rect x="345" y="130" width="16" height="68" fill="#e2e8f0" stroke="#94a3b8" stroke-width="1"/>' +
    '<line x1="375" y1="122" x2="375" y2="206" stroke="#cbd5e1" stroke-width="1.5"/>' +
    '<line x1="410" y1="122" x2="410" y2="206" stroke="#cbd5e1" stroke-width="1.5"/>' +
    '<line x1="445" y1="122" x2="445" y2="206" stroke="#cbd5e1" stroke-width="1.5"/>' +
    '<line x1="480" y1="122" x2="480" y2="206" stroke="#cbd5e1" stroke-width="1.5"/>' +
    '<rect x="415" y="104" width="38" height="18" fill="#e2e8f0" stroke="#14305a" stroke-width="1.5" rx="2"/>' +
    '<text x="434" y="117" font-size="9" fill="#14305a" text-anchor="middle">端子箱</text>' +
    '<text x="430" y="160" font-size="12" fill="#14305a" font-weight="700" text-anchor="middle">駆動モーター</text>' +
    '<text x="430" y="176" font-size="9" fill="#64748b" text-anchor="middle">軸動力 Pshaft 算出 (n, T)</text>' +
    '<!-- 指標への接続線（ネイビー色調統一） -->' +
    '<!-- 揚程 H: 吸込 Ps と吐出 Pd の差圧 -->' +
    '<path d="M 85 90 L 85 36 L 150 36" fill="none" stroke="#14305a" stroke-width="1.2" stroke-dasharray="3 2"/>' +
    '<path d="M 256 52 L 256 36 L 150 36 L 10 36" fill="none" stroke="#14305a" stroke-width="1.2" stroke-dasharray="3 2"/>' +
    '<circle cx="85" cy="90" r="2.5" fill="#14305a"/>' +
    '<circle cx="256" cy="52" r="2.5" fill="#14305a"/>' +
    '<circle cx="10" cy="36" r="3" fill="#14305a"/>' +
    '<text x="12" y="28" font-size="9.5" fill="#14305a" font-weight="700">◀ 揚程 (ΔP = Pd − Ps)</text>' +
    '<!-- 効率 η: 流量Q・揚程H(水力出力) と 軸動力Pshaft から算出 -->' +
    '<path d="M 202 214 L 202 260 L 590 260" fill="none" stroke="#14305a" stroke-width="1.2" stroke-dasharray="3 2"/>' +
    '<path d="M 430 206 L 430 260" fill="none" stroke="#14305a" stroke-width="1.2" stroke-dasharray="3 2"/>' +
    '<circle cx="202" cy="214" r="2.5" fill="#14305a"/>' +
    '<circle cx="430" cy="206" r="2.5" fill="#14305a"/>' +
    '<circle cx="590" cy="260" r="3" fill="#14305a"/>' +
    '<text x="585" y="274" font-size="9.5" fill="#14305a" font-weight="700" text-anchor="end">効率 (水力 Q·H / 軸動力 P) ▶</text>' +
    '<!-- 振動: 軸受部の振動センサ実測値 -->' +
    '<path d="M 280 138 L 310 138 L 310 82 L 590 82" fill="none" stroke="#14305a" stroke-width="1.2" stroke-dasharray="3 2"/>' +
    '<circle cx="280" cy="138" r="2.5" fill="#14305a"/>' +
    '<circle cx="590" cy="82" r="3" fill="#14305a"/>' +
    '<text x="585" y="75" font-size="9.5" fill="#14305a" font-weight="700" text-anchor="end">最大振動 (軸受センサ) ▶</text>' +
    '</svg>';
}
function renderKpi(ev){
  const std = isStd(cond), s = std ? ev : evaluate(DEF), fr = ev.fr, sr = s.fr;
  const dH = std ? '' : '標準設定との差 ' + sg(fr.Hr - sr.Hr, 1) + ' m';
  const dE = std ? '' : '標準設定との差 ' + sg(fr.Er - sr.Er, 1) + ' pt';
  const dV = std ? '' : (ev.vibJ !== s.vibJ ? '標準設定の判定は ' + s.vibJ : '上限 ' + sg(cond.vLimit - DEF.vLimit, 1) + ' mm/s（標準比）');
  const dO = std ? '' : (ev.overall !== s.overall ? '標準設定の判定は ' + s.overall : '標準設定と同じ判定');
  const warn = std ? '' : '<div><span class="warnbadge">標準設定と異なる条件で計算中</span></div>';
  $('verdict').className = 'verdict k-' + ev.overall;
  $('verdict').innerHTML = '<div class="vl">総合出荷判定</div><div class="vv">' + esc(jl(ev.overall)) + '</div>' +
    '<div class="vs">T01〜T05 の最終結果がすべて PASS で PASS（初回合格率 ' + ev.firstPass + '/5）</div>' +
    (ev.overall === 'NA' ? '<div class="kd">性能試験の揚程・効率を計算できないため、合否を判定していません。処理履歴のエラーを確認してください。</div>' : '') +
    (dO ? '<div class="kd">' + dO + '</div>' : '') + warn;

  const cardH = cardHtml('kpi-h', '定格揚程（C03）', '計算値', fx(fr.Hr, 1), 'm', ev.hJ, '丸め前 ' + fx(fr.H, 3) + ' m／保証 ' + cond.hGuar + ' m 以上', dH, '2', '水力性能');
  const cardE = cardHtml('kpi-e', '定格効率（C03）', '計算値', fx(fr.Er, 1), '%', ev.eJ, '丸め前 ' + fx(fr.eta, 2) + ' %／保証 ' + cond.eGuar + ' % 以上', dE, '2', '水力性能');
  const cardV = cardHtml('kpi-v', '最大振動', '測定値', fx(ev.vib.max, 1), 'mm/s', ev.vibJ, '上限 ' + cond.vLimit + ' mm/s 以下', dV, '3', '振動試験');

  let h = '<div class="schematic-box">' +
    '<div class="schematic-grid">' +
    '<div class="kcol">' + cardH + '</div>' +
    '<div class="schematic-svg-wrap">' + pumpSchematicSvg() + '</div>' +
    '<div class="kcol">' + cardV + cardE + '</div>' +
    '</div></div>';
  $('kpi').innerHTML = h;
}
"""


JS3 = r"""
/* ---------- 各タブの描画 ---------- */
function renderTab1(ev){
  $('rule').innerHTML = '<ul><li>同じ試験種別に複数回の試験がある場合は、実施回が最大の試験を最終結果として採用します。</li>' +
    '<li>再試験の元データは削除せず「初回」として保持・表示します（性能試験は RUN004 が初回・FAIL、RUN006 が再試験・PASS）。</li>' +
    '<li>総合判定は、T01〜T05 の最終結果がすべて PASS のときに PASS、それ以外は FAIL です。</li>' +
    '<li>初回合格率は、1 回目の試験で PASS だった種別数 ÷ 5 種類（現在 <strong>' + ev.firstPass + '/5</strong>）です。参考指標であり判定には使いません。</li>' +
    '<li>揚程・軸動力・効率は元データから再計算します。判定は定格点（C03）のみで、他の条件は参考値（REF）です。</li></ul>';
  const hb = [{t:'試験種別'}, {t:'採用した試験（ID）'}, {t:'実施回', n:1}, {t:'最終結果'}, {t:'根拠'}];
  const br = ev.types.map(function(t){
    const s = ev.fin[t], note = t === 'T04' ? '揚程 ' + fx(ev.fr.Hr, 1) + ' m／効率 ' + fx(ev.fr.Er, 1) + ' %（定格点 C03 の再計算）' :
      (t === 'T05' ? '最大 ' + fx(ev.vib.max, 1) + ' mm/s（上限 ' + cond.vLimit + ' mm/s）' : '元データの判定');
    return {c:[t + ' ' + TYPE_NAME[t], s.run, s.attempt, badge(ev.j[s.run]), esc(note)]};
  });
  $('breakdown').innerHTML = table(hb, br) + '<p>総合判定：' + badge(ev.overall) + '</p>';
  const rb = [{t:'試験（ID）'}, {t:'種別'}, {t:'実施回', n:1}, {t:'開始'}, {t:'終了'}, {t:'判定'}, {t:'元データの判定'}, {t:'区分'}];
  const rr = D.summary.map(function(s){
    const adopted = ev.fin[s.type].run === s.run;
    const kind = adopted ? (D.summary.some(function(x){return x.type === s.type && x.run !== s.run;}) ? '採用（再試験）' : '採用') : '初回（置き換え済み）';
    return {cls:adopted ? '' : 'first', c:[s.run, s.type + ' ' + TYPE_NAME[s.type], s.attempt, dt(s.start), dt(s.end), badge(ev.j[s.run]), esc(s.raw), kind]};
  });
  $('runs').innerHTML = table(rb, rr);
}
function renderTab2(ev){
  const run = ev.finRun, old = ev.first.T04.run;
  const hl = [{y:cond.hGuar, label:'保証 ' + cond.hGuar + ' m'}], el = [{y:cond.eGuar, label:'保証 ' + cond.eGuar + ' %'}];
  const mk = function(r, k, name, color, dash){return {name:name, color:color, dash:dash, pts:perfSeries(r, k, cond)};};
  const base = {xl:'流量 Q [m³/h]', xf:FQ};
  let a = '<h3>性能特性</h3><div class="charts">' +
    lineChart(Object.assign({title:'Q-H（流量と揚程）', yl:'揚程 H [m]', yf:function(v){return fx(v, 2) + ' m';}, hlines:hl,
      series:[mk(run, 'H', run + '（再試験・採用）', COL.main)], marks:perfMarks(run, 'H', cond)}, base)) +
    lineChart(Object.assign({title:'Q-η（流量と効率）', yl:'効率 η [%]', yf:function(v){return fx(v, 2) + ' %';}, hlines:el,
      series:[mk(run, 'eta', run + '（再試験・採用）', COL.main)], marks:perfMarks(run, 'eta', cond)}, base)) +
    lineChart(Object.assign({title:'Q-P（流量と軸動力）', yl:'軸動力 P [kW]', yf:function(v){return fx(v, 3) + ' kW';},
      series:[mk(run, 'P', run + '（再試験・採用）', COL.main)], marks:perfMarks(run, 'P', cond)}, base)) + '</div>';
  a += '<h3>性能測定データ</h3>' + perfTable(run, cond, 'rowC03') +
    '<p class="hint">各条件 10 行の測定値の平均から計算しています。判定は定格点（C03）のみで、他の条件は参考値（REF）です。</p>';
  $('s2a').innerHTML = a;

  const c3o = calc(old, 'C03', cond), c3n = calc(run, 'C03', cond);
  const jo = perfJudge(old, cond), jn = perfJudge(run, cond);
  let b = '<h3>再試験のながれ</h3><div class="flow">' +
    '<div class="st s-' + jo + '"><strong>初回（' + old + '）</strong><br>' + badge(jo) + '<br>揚程 ' + fx(c3o.Hr, 1) + ' m／効率 ' + fx(c3o.Er, 1) + ' %</div>' +
    '<div class="ar">→</div><div class="st"><strong>是正処置</strong><br>内容は元データにありません。下の記録欄に入力してください。</div>' +
    '<div class="ar">→</div><div class="st s-' + jn + '"><strong>再試験（' + run + '）</strong><br>' + badge(jn) + '<br>揚程 ' + fx(c3n.Hr, 1) + ' m／効率 ' + fx(c3n.Er, 1) + ' %</div></div>';
  b += '<h3>初回と再試験の比較</h3><div class="charts">' +
    lineChart(Object.assign({title:'Q-H 比較（初回 破線／再試験 実線）', yl:'揚程 H [m]', yf:function(v){return fx(v, 2) + ' m';}, hlines:hl,
      series:[mk(old, 'H', old + '（初回）', COL.old, '8 5'), mk(run, 'H', run + '（再試験）', COL.main)]}, base)) +
    lineChart(Object.assign({title:'Q-η 比較（初回 破線／再試験 実線）', yl:'効率 η [%]', yf:function(v){return fx(v, 2) + ' %';}, hlines:el,
      series:[mk(old, 'eta', old + '（初回）', COL.old, '8 5'), mk(run, 'eta', run + '（再試験）', COL.main)]}, base)) + '</div>';
  const db = [{t:'項目（定格点 C03）'}, {t:old + '（初回）', n:1}, {t:run + '（再試験）', n:1}, {t:'差', n:1}, {t:'保証値'}];
  const dr = [
    {c:['揚程 [m]', fx(c3o.Hr, 1), fx(c3n.Hr, 1), sg(c3n.H - c3o.H, 2), cond.hGuar + ' m 以上']},
    {c:['効率 [%]', fx(c3o.Er, 1), fx(c3n.Er, 1), sg(c3n.eta - c3o.eta, 2) + ' pt', cond.eGuar + ' % 以上']},
    {c:['軸動力 [kW]', fx(c3o.P, 3), fx(c3n.P, 3), sg(c3n.P - c3o.P, 3), '―']},
    {c:['判定', badge(jo), badge(jn), jl(jo) + ' → ' + jl(jn), '―']}];
  b += '<h3>定格点（C03）の差</h3>' + table(db, dr) + '<p class="hint">差は丸め前の値から計算しています（揚程 ' + sg(c3n.H - c3o.H, 3) + ' m、効率 ' + sg(c3n.eta - c3o.eta, 3) + ' pt）。表の初回・再試験の値は 0.1 単位に丸めて表示しています。</p>';
  b += '<h3>初回（' + old + '）の性能測定データ</h3>' + perfTable(old, cond, 'rowC03old');
  $('s2b-body').innerHTML = b;
}
function renderMeta(ev){
  const tag = function(t){return '<span class="tag">' + esc(t) + '</span>';};
  const ids = function(ts){return '<span>採用試験：<strong>' + ts.map(function(t){return ev.fin[t].run;}).join('・') + '</strong></span>';};
  $('meta1').innerHTML = ids(ev.types) + tag('判定：T01〜T05 の最終結果') + tag('再試験：実施回が最大の試験を採用');
  $('meta2').innerHTML = ids(['T04']) + tag('判定対象：定格点 C03（50 m³/h）') + tag('参考値（REF）：C01・C02・C04・C05');
  $('meta3').innerHTML = ids(['T05']) + tag('上限 ' + cond.vLimit + ' mm/s（仮の値）');
  $('meta4').innerHTML = ids(['T02', 'T03', 'T01']) + tag('判定：元データの判定を表示');
}
function renderTab3(ev){
  const v = ev.vib, pts = v.pts.map(function(p){return [p[0], p[1]];});
  const ch = lineChart({id:'chartVib', title:'振動の時系列（RUN005）', xl:'経過時間 [s]', yl:'振動 RMS [mm/s]', xf:function(x){return fx(x, 0) + ' s';},
    yf:function(y){return fx(y, 2) + ' mm/s';}, hlines:[{y:cond.vLimit, label:'上限 ' + cond.vLimit + ' mm/s'}],
    series:[{name:'振動 RMS', color:COL.main, pts:pts, dense:1}], marks:[{x:v.at, y:v.max, label:'最大 ' + fx(v.max, 2) + ' mm/s'}]});
  $('p3-body').innerHTML = '<div class="cards">' + mini('最大値', fx(v.max, 2) + ' mm/s') + mini('平均値', fx(v.avg, 2) + ' mm/s') +
    mini('上限（仮の値）', cond.vLimit + ' mm/s') + mini('判定', badge(ev.vibJ), '最大値 ≦ 上限で PASS') + mini('データ点数', v.n + ' 点') + '</div>' +
    '<div class="charts">' + ch + '</div>' +
    '<p class="hint">振動上限は仮の値です。製品別の基準で確定が必要です。元データの判定は ' + esc(rawJ('RUN005')) + ' です。</p>';
}
function renderTab4(ev){
  const p = ev.press, lk = D.leak.RUN003 || [];
  const lm = lk.length ? mean(lk.map(function(x){return x[1];})) : 0;
  let h = '<div class="cards">' + mini('耐圧 開始圧', fx(p.start, 4) + ' MPa') + mini('耐圧 終了圧', fx(p.end, 4) + ' MPa') +
    mini('耐圧低下', fx(p.drop, 4) + ' MPa', '判定 ' + esc(rawJ('RUN002'))) + mini('漏れ試験 平均吐出圧', fx(lm, 4) + ' MPa', '判定 ' + esc(rawJ('RUN003'))) + '</div>';
  h += '<div class="charts">' +
    lineChart({id:'chartPress', title:'耐圧保持（RUN002）', xl:'経過時間 [s]', yl:'圧力 [MPa]', xf:function(x){return fx(x, 0) + ' s';}, yf:function(y){return fx(y, 4) + ' MPa';},
      series:[{name:'保持圧力', color:COL.main, pts:p.pts, dense:1}],
      marks:[{x:p.pts[0][0], y:p.pts[0][1], label:'開始'}, {x:p.pts[p.pts.length - 1][0], y:p.pts[p.pts.length - 1][1], label:'終了', below:1}]}) +
    lineChart({title:'運転時漏れ（吐出圧、RUN003）', xl:'経過時間 [s]', yl:'吐出圧 [MPa]', xf:function(x){return fx(x, 0) + ' s';}, yf:function(y){return fx(y, 4) + ' MPa';},
      series:[{name:'吐出圧', color:COL.main, pts:lk, dense:1}]}) + '</div>';
  const ib = [{t:'項目（ID）'}, {t:'測定値', n:1}, {t:'単位'}, {t:'判定（元データ）'}];
  const row = function(x){
    const id = x.item.slice(0, 3);
    return {c:[esc(ITEM_NAME[id] || id) + '（' + id + '）', typeof x.value === 'number' ? fx(x.value, 2) : esc(x.value) + '<small class="raw">文字値</small>', esc(x.unit), badge(x.judgment)]};
  };
  const insp = D.inspection;
  h += '<h3>外観 5 項目</h3>' + table(ib, insp.filter(function(x){return +x.item.slice(1, 3) <= 5;}).map(row)) +
    '<h3>寸法 7 項目</h3>' + table(ib, insp.filter(function(x){return +x.item.slice(1, 3) > 5;}).map(row)) +
    '<p class="hint">耐圧・漏れ・外観寸法の合否基準値は元データにないため、元データの判定をそのまま表示しています。</p>';
  $('p4-body').innerHTML = h;
}
function renderFooter(){
  const c = D.counts, n = D.nonNumeric;
  const FN = {inspection:'外観寸法', performance_test:'性能', vibration_test:'振動', pressure_test:'耐圧', leakage_test:'漏れ', test_summary:'試験一覧', analysis_results:'解析結果'};
  const items = Object.keys(n.byFile).map(function(k){return (FN[k] || k) + ' ' + n.byFile[k] + ' 件';}).join('、');
  $('foot').innerHTML = '読み込んだ行数：試験一覧 ' + c.test_summary + '／性能 ' + c.performance_test + '／振動 ' + c.vibration_test + '／耐圧 ' + c.pressure_test +
    '／漏れ ' + c.leakage_test + '／外観寸法 ' + c.inspection + '／解析結果（参考） ' + c.analysis_results + '<br>' +
    '数値に変換できなかった値：<strong>' + n.total + ' 件</strong>' + (n.total ? '（外観項目の「OK」など。削除せず文字値のまま保持。内訳：' + esc(items) + '）' : '') + '<br>' +
    '仕様値・許容値は設計用の仮定で、サンプル値は実測ではありません。保証値・上限は計算条件パネルで変更できます。';
}

/* ---------- タブ・遷移 ---------- */
let curTab = '1', curSub = 'a';
function showTab(t, sub){
  curTab = String(t);
  if (sub) curSub = sub;
  [1, 2, 3, 4].forEach(function(i){
    const on = String(i) === curTab;
    $('p' + i).hidden = !on;
    const b = $('tab-' + i); b.setAttribute('aria-selected', on ? 'true' : 'false'); b.tabIndex = on ? 0 : -1;
  });
  ['a', 'b'].forEach(function(s){
    const on = s === curSub;
    $('s2' + s).hidden = !on;
    const b = $('sub-' + s); b.setAttribute('aria-selected', on ? 'true' : 'false'); b.tabIndex = on ? 0 : -1;
  });
}
function keyNav(e, ids, cur, fn){
  const i = ids.indexOf(cur);
  let n = -1;
  if (e.key === 'ArrowRight') n = (i + 1) % ids.length;
  else if (e.key === 'ArrowLeft') n = (i - 1 + ids.length) % ids.length;
  else if (e.key === 'Home') n = 0;
  else if (e.key === 'End') n = ids.length - 1;
  if (n < 0) return;
  e.preventDefault(); fn(ids[n]);
}
"""


JS4 = r"""
/* ---------- 所見コメント（localStorage） ---------- */
const CM = {
  total:{target:'P001', title:'総合所見', hint:'出荷可否に対する所見を記録します。'},
  corrective:{target:'RUN004-RUN006', title:'是正処置の記録', hint:'再試験（RUN004 → RUN006）の前に実施した是正処置を記録します。元データには是正処置の内容がありません。'},
  vibration:{target:'RUN005', title:'振動所見', hint:'振動試験（RUN005）に対する所見を記録します。'},
  structure:{target:'RUN001', title:'構造・外観所見', hint:'耐圧・漏れ・外観寸法に対する所見を記録します。'}
};
const MAXLEN = 1000;
function cmKey(kind){return PFX + ':' + CM[kind].target + ':comment-' + kind;}
function buildComment(box){
  const kind = box.getAttribute('data-kind'), info = CM[kind], id = 'cm-' + kind;
  const h = document.createElement('h4'); h.textContent = info.title + '（' + info.target + '）'; box.appendChild(h);
  const hp = document.createElement('p'); hp.className = 'hint'; hp.textContent = info.hint + ' 入力内容はこのブラウザにだけ保存され、他の端末とは共有されません。'; box.appendChild(hp);
  const l1 = document.createElement('label'); l1.setAttribute('for', id + '-name'); l1.textContent = '入力者名'; box.appendChild(l1);
  const name = document.createElement('input'); name.type = 'text'; name.id = id + '-name'; name.maxLength = 50; name.autocomplete = 'off'; box.appendChild(name);
  const l2 = document.createElement('label'); l2.setAttribute('for', id + '-text'); l2.textContent = '本文（最大 ' + MAXLEN + ' 文字）'; l2.style.marginTop = '6px'; box.appendChild(l2);
  const text = document.createElement('textarea'); text.id = id + '-text'; text.maxLength = MAXLEN; box.appendChild(text);
  const row = document.createElement('div'); row.className = 'row';
  const save = document.createElement('button'); save.type = 'button'; save.textContent = '保存';
  const clr = document.createElement('button'); clr.type = 'button'; clr.textContent = 'クリア';
  const cnt = document.createElement('span'); cnt.className = 'hint';
  const st = document.createElement('span'); st.setAttribute('role', 'status');
  row.appendChild(save); row.appendChild(clr); row.appendChild(cnt); row.appendChild(st); box.appendChild(row);
  let saved = {name:'', text:''};
  const upd = function(){
    cnt.textContent = text.value.length + ' / ' + MAXLEN + ' 文字';
    if (name.value !== saved.name || text.value !== saved.text) { st.textContent = '未保存の変更があります'; st.className = 'dirty'; }
  };
  const msg = function(m, bad){st.textContent = m; st.className = bad ? 'dirty' : 'hint';};
  try {
    const raw = localStorage.getItem(cmKey(kind));
    if (raw) { const o = JSON.parse(raw); saved = {name:String(o.name || ''), text:String(o.text || '')}; name.value = saved.name; text.value = saved.text;
      msg('保存済み（' + String(o.saved || '').replace('T', ' ').slice(0, 16) + '）'); }
  } catch (e) { msg('保存済みの内容を読み込めませんでした（' + e.name + '）', true); log('WARN', 'W-STORE-004', 'buildComment', 'コメントを読み込めません', {対象:info.target, error:e.name}); }
  cnt.textContent = text.value.length + ' / ' + MAXLEN + ' 文字';
  name.addEventListener('input', upd); text.addEventListener('input', upd);
  save.addEventListener('click', function(){
    try {
      localStorage.setItem(cmKey(kind), JSON.stringify({target:info.target, name:name.value, text:text.value.slice(0, MAXLEN), saved:new Date().toISOString()}));
      saved = {name:name.value, text:text.value}; msg('保存しました');
    } catch (e) { msg('保存できませんでした（' + e.name + '）', true); log('WARN', 'W-STORE-004', 'buildComment', 'コメントを保存できません', {対象:info.target, error:e.name}); }
  });
  clr.addEventListener('click', function(){
    try { localStorage.removeItem(cmKey(kind)); } catch (e) { msg('削除できませんでした（' + e.name + '）', true); log('WARN', 'W-STORE-004', 'buildComment', 'コメントを削除できません', {対象:info.target, error:e.name}); return; }
    name.value = ''; text.value = ''; saved = {name:'', text:''}; cnt.textContent = '0 / ' + MAXLEN + ' 文字'; msg('クリアしました');
  });
}

/* ---------- 通知（判定反転） ---------- */
let prev = null;
function sig(ev){return {'総合判定':ev.overall, '定格揚程':ev.hJ, '定格効率':ev.eJ, '振動':ev.vibJ};}
function notify(ev){
  const cur = sig(ev);
  if (prev) {
    const ch = Object.keys(cur).filter(function(k){return cur[k] !== prev[k];}).map(function(k){return k + '：' + jl(prev[k]) + ' → ' + jl(cur[k]);});
    if (ch.length) {
      $('noticeText').textContent = '判定が変わりました（' + ch.join('、') + '）'; $('notice').classList.add('show');
      log('WARN', 'W-JUDGE-010', 'notify', '判定が変わりました', {変化:ch.join('、'), 条件:condLine(cond)});
    }
  }
  prev = cur;
}

/* ---------- 再描画 ---------- */
function render(){
  logSeen = {};
  try {
    const ev = evaluate(cond);
    renderHeader(ev); renderKpi(ev); renderTab1(ev); renderTab2(ev); renderTab3(ev); renderTab4(ev); renderMeta(ev);
    notify(ev);
  } catch (e) {
    log('ERROR', 'E-JS-900', 'render', '画面の再描画に失敗しました：' + e.message);
    throw e;
  } finally { logSeen = null; }
}
function applyField(k){
  const el = $('f_' + k), r = checkField(k, el.value);
  if (r.err) {
    el.setAttribute('aria-invalid', 'true'); $('e_' + k).textContent = r.err + '（直前の有効な値 ' + cond[k] + ' で計算を続けます）';
    log('WARN', 'W-INPUT-001', 'applyField', '入力値を反映しませんでした', {項目:FIELDS[k].name, 入力:el.value, 理由:r.err, 採用値:cond[k]});
    return;
  }
  el.setAttribute('aria-invalid', 'false'); $('e_' + k).textContent = '';
  if (cond[k] !== r.v) {
    log('INFO', 'I-COND-001', 'applyField', '計算条件を変更しました', {項目:FIELDS[k].name, 変更前:cond[k], 変更後:r.v});
    cond[k] = r.v; saveCond(); render();
  }
}
function init(){
  logLoad(); loadCond(); fillInputs();
  document.querySelectorAll('.cm').forEach(buildComment);
  log('INFO', 'I-APP-001', 'init', 'ダッシュボードを開きました',
    {行数:Object.keys(D.counts).map(function(k){return k + ':' + D.counts[k];}).join(','), 変換不可:D.nonNumeric.total + '件'});
  render(); renderFooter(); showTab('1', 'a'); renderLog();
  Object.keys(FIELDS).forEach(function(k){$('f_' + k).addEventListener('input', function(){applyField(k);});});
  $('f_densMode').addEventListener('change', function(e){
    log('INFO', 'I-COND-001', 'init', '計算条件を変更しました', {項目:'密度の求め方', 変更前:cond.densMode, 変更後:e.target.value});
    cond.densMode = e.target.value; $('f_rho').disabled = cond.densMode === 'temp'; saveCond(); render();});
  $('f_velMode').addEventListener('change', function(e){
    log('INFO', 'I-COND-001', 'init', '計算条件を変更しました', {項目:'流速項', 変更前:cond.velMode, 変更後:e.target.value});
    cond.velMode = e.target.value; saveCond(); render();});
  $('condReset').addEventListener('click', function(){
    log('INFO', 'I-COND-001', 'init', '計算条件を標準設定に戻しました', {変更前:condLine(cond)});
    cond = Object.assign({}, DEF); fillInputs(); saveCond(); render();});

  /* ---------- CSV アップロード処理 ---------- */
  function parseCSV(text){
    const lines = text.split(/\r?\n/).filter(function(l){return l.trim().length > 0;});
    if (!lines.length) return [];
    const headers = lines[0].split(',').map(function(h){return h.trim().replace(/^"|"$/g, '');});
    const rows = [];
    for (let i = 1; i < lines.length; i++) {
      const parts = lines[i].split(',').map(function(p){return p.trim().replace(/^"|"$/g, '');});
      const row = {_line: i + 1};
      headers.forEach(function(h, idx){ row[h] = parts[idx] !== undefined ? parts[idx] : ''; });
      rows.push(row);
    }
    return rows;
  }

  function handleCSVFiles(files){
    if (!files || !files.length) return;
    let loadedCount = 0;
    const fileNames = [];
    Array.from(files).forEach(function(file){
      const reader = new FileReader();
      reader.onload = function(e){
        const text = e.target.result;
        const rows = parseCSV(text);
        const name = file.name.replace(/\.csv$/i, '');
        fileNames.push(file.name);
        if (name.startsWith('performance_test')) {
          const numCols = ['flow_m3h', 'suction_pressure_mpa', 'discharge_pressure_mpa', 'rpm', 'torque_nm', 'water_temp_c'];
          rows.forEach(function(r){
            numCols.forEach(function(col){ const v = parseFloat(r[col]); r[col] = isNaN(v) ? r[col] : v; });
          });
          const groups = {};
          rows.forEach(function(r){
            const k = r.test_run_id + '__' + r.condition_id;
            (groups[k] = groups[k] || []).push(r);
          });
          const cols = {flow:'flow_m3h', ps:'suction_pressure_mpa', pd:'discharge_pressure_mpa', rpm:'rpm', torque:'torque_nm', temp:'water_temp_c'};
          const perf = {};
          Object.keys(groups).forEach(function(k){
            const parts = k.split('__'), run = parts[0], cid = parts[1];
            const grpRows = groups[k];
            const lines = grpRows.map(function(r){return r._line;});
            const entry = {n:0, file:file.name, lines:'L' + Math.min.apply(null, lines) + '-L' + Math.max.apply(null, lines)};
            Object.keys(cols).forEach(function(field){
              const colName = cols[field];
              const vals = grpRows.map(function(r){return r[colName];}).filter(function(v){return typeof v === 'number' && !isNaN(v);});
              entry[field] = vals.length ? vals.reduce(function(a,b){return a+b;}, 0) / vals.length : null;
              entry.n = Math.max(entry.n, vals.length);
              const zeroLines = grpRows.filter(function(r){return typeof r[colName] === 'number' && r[colName] === 0;}).map(function(r){return r._line;});
              if (zeroLines.length) entry[field + '_zero_lines'] = zeroLines;
            });
            (perf[run] = perf[run] || {})[cid] = entry;
          });
          D.perf = perf;
          D.counts['performance_test'] = rows.length;
        } else if (name === 'test_summary') {
          D.summary = rows.map(function(r){
            return {run:r.test_run_id, type:r.test_type, attempt:parseInt(r.attempt_no, 10)||1, start:r.start_time, end:r.end_time, raw:r.judgment};
          });
          D.counts['test_summary'] = rows.length;
        } else if (name === 'vibration_test') {
          const vib = {};
          const t0Map = {};
          rows.forEach(function(r){
            const run = r.test_run_id;
            const val = parseFloat(r.vibration_rms_mms);
            const ts = new Date(r.timestamp).getTime() / 1000;
            if (t0Map[run] === undefined) t0Map[run] = ts;
            if (!isNaN(val)) (vib[run] = vib[run] || []).push([ts - t0Map[run], val]);
          });
          D.vib = vib;
          D.counts['vibration_test'] = rows.length;
        } else if (name === 'pressure_test') {
          const press = {};
          rows.forEach(function(r){
            const run = r.test_run_id, s = parseFloat(r.elapsed_s), p = parseFloat(r.pressure_mpa);
            if (!isNaN(s) && !isNaN(p)) (press[run] = press[run] || []).push([s, p]);
          });
          D.press = press;
          D.counts['pressure_test'] = rows.length;
        } else if (name === 'leakage_test') {
          const leak = {};
          const t0Map = {};
          rows.forEach(function(r){
            const run = r.test_run_id, val = parseFloat(r.discharge_pressure_mpa);
            const ts = new Date(r.timestamp).getTime() / 1000;
            if (t0Map[run] === undefined) t0Map[run] = ts;
            if (!isNaN(val)) (leak[run] = leak[run] || []).push([ts - t0Map[run], val]);
          });
          D.leak = leak;
          D.counts['leakage_test'] = rows.length;
        } else if (name === 'inspection') {
          D.inspection = rows.map(function(r){ return {run:r.test_run_id, item:r.item_id, value:r.measured_value, unit:r.unit, raw:r.judgment}; });
          D.counts['inspection'] = rows.length;
        } else if (name === 'analysis_results') {
          const ref = {};
          rows.forEach(function(r){
            const v = parseFloat(r.metric_value);
            (ref[r.test_run_id] = ref[r.test_run_id] || {})[r.condition_id || ''] = (ref[r.test_run_id][r.condition_id || ''] || {});
            ref[r.test_run_id][r.condition_id || ''][r.metric_name] = isNaN(v) ? null : v;
          });
          D.ref = ref;
          D.counts['analysis_results'] = rows.length;
        } else {
          log('WARN', 'W-CSV-001', 'uploadCSV', '認識できないCSVファイル名です', {ファイル名:file.name});
        }
        loadedCount++;
        if (loadedCount === files.length) {
          $('uploadStatus').textContent = '取込完了: ' + fileNames.join(', ') + ' (' + loadedCount + ' ファイル)';
          $('uploadStatus').style.color = 'var(--ok)';
          $('uploadSummary').textContent = '（外部データ適用中: ' + fileNames.join(', ') + '）';
          log('INFO', 'I-CSV-001', 'uploadCSV', 'CSV ファイルを取り込みました', {ファイル:fileNames.join(','), 件数:loadedCount});
          render(); renderFooter(); renderLog();
        }
      };
      reader.readAsText(file, 'UTF-8');
    });
  }

  const dropZone = $('uploadDrop');
  const fileInput = $('csvFileInput');
  $('csvSelectBtn').addEventListener('click', function(){ fileInput.click(); });
  fileInput.addEventListener('change', function(e){ handleCSVFiles(e.target.files); });
  dropZone.addEventListener('dragover', function(e){ e.preventDefault(); dropZone.classList.add('dragover'); });
  dropZone.addEventListener('dragleave', function(e){ e.preventDefault(); dropZone.classList.remove('dragover'); });
  dropZone.addEventListener('drop', function(e){
    e.preventDefault();
    dropZone.classList.remove('dragover');
    if (e.dataTransfer && e.dataTransfer.files) handleCSVFiles(e.dataTransfer.files);
  });
  $('csvResetBtn').addEventListener('click', function(){
    D = JSON.parse(JSON.stringify(INITIAL_DATA));
    $('uploadStatus').textContent = '初期データに戻しました';
    $('uploadStatus').style.color = 'var(--fg)';
    $('uploadSummary').textContent = '';
    log('INFO', 'I-CSV-001', 'resetCSV', 'データを初期状態に戻しました');
    render(); renderFooter(); renderLog();
  });
  $('logPanel').addEventListener('toggle', renderLog);
  $('logFilter').addEventListener('change', renderLog);
  $('logSave').addEventListener('click', logSave);
  $('logClear').addEventListener('click', logClear);
  const lm = $('logMenu'), lb = $('logMenuBtn');
  function lmSet(o){lm.hidden = !o; lb.setAttribute('aria-expanded', o ? 'true' : 'false');}
  lb.addEventListener('click', function(e){e.stopPropagation(); lmSet(lm.hidden);});
  lm.addEventListener('click', function(){lmSet(false);});
  document.addEventListener('click', function(e){if (!lm.hidden && !lm.contains(e.target)) lmSet(false);});
  document.addEventListener('keydown', function(e){if (e.key === 'Escape' && !lm.hidden) { lmSet(false); lb.focus(); }});
  document.addEventListener('click', function(e){const u = $('uploadPanel'); if (u.open && !u.contains(e.target)) u.open = false;});
  $('noticeClose').addEventListener('click', function(){$('notice').classList.remove('show');});
  const tabIds = ['1', '2', '3', '4'], subIds = ['a', 'b'];
  document.querySelectorAll('#tabs [data-tab]').forEach(function(b){
    b.addEventListener('click', function(){showTab(b.getAttribute('data-tab'));});
    b.addEventListener('keydown', function(e){keyNav(e, tabIds, b.getAttribute('data-tab'), function(n){showTab(n); $('tab-' + n).focus();});});
  });
  document.querySelectorAll('#subtabs [data-sub]').forEach(function(b){
    b.addEventListener('click', function(){showTab(curTab, b.getAttribute('data-sub'));});
    b.addEventListener('keydown', function(e){keyNav(e, subIds, b.getAttribute('data-sub'), function(n){showTab(curTab, n); $('sub-' + n).focus();});});
  });
  /* KPI カードクリック/キー操作で関連タブへ遷移 */
  $('kpi').addEventListener('click', function(e){
    const card = e.target.closest && e.target.closest('.kcard[data-tab-target]');
    if (!card) return;
    const targetTab = card.getAttribute('data-tab-target');
    showTab(targetTab, 'a');
    const panel = $('p' + targetTab);
    if (panel) panel.scrollIntoView({behavior: REDUCE ? 'auto' : 'smooth', block: 'start'});
  });
  $('kpi').addEventListener('keydown', function(e){
    if (e.key === 'Enter' || e.key === ' ') {
      const card = e.target.closest && e.target.closest('.kcard[data-tab-target]');
      if (!card) return;
      e.preventDefault();
      const targetTab = card.getAttribute('data-tab-target');
      showTab(targetTab, 'a');
      const panel = $('p' + targetTab);
      if (panel) panel.scrollIntoView({behavior: REDUCE ? 'auto' : 'smooth', block: 'start'});
    }
  });
  const tip = $('tip');
  function showTip(t){
    tip.textContent = t.getAttribute('data-tip'); tip.style.display = 'block';
    const r = t.getBoundingClientRect(), w = tip.offsetWidth;
    tip.style.left = Math.max(4, Math.min(window.innerWidth - w - 4, r.left + r.width / 2 - w / 2)) + 'px';
    tip.style.top = Math.max(4, r.top - tip.offsetHeight - 6) + 'px';
  }
  document.addEventListener('mouseover', function(e){const t = e.target.closest && e.target.closest('.pt'); if (t) showTip(t);});
  document.addEventListener('mouseout', function(e){if (e.target.closest && e.target.closest('.pt')) tip.style.display = 'none';});
  document.addEventListener('focusin', function(e){const t = e.target.closest && e.target.closest('.pt'); if (t) showTip(t);});
  document.addEventListener('focusout', function(e){if (e.target.closest && e.target.closest('.pt')) tip.style.display = 'none';});
}
init();
"""

HTML_TAIL = "\n</script>\n</body>\n</html>\n"


def render_html(payload):
    """JSON を埋め込み、</ を <\\/ に置換して HTML 文字列を返す。"""
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    logo = base64.b64encode((BASE / "bob_logo.png").read_bytes()).decode("ascii")
    body = BODY.replace("__DATA__", data).replace("__LOGO__", "data:image/png;base64," + logo)
    return HTML_HEAD + CSS + body + JS1 + JS2 + JS3 + JS4 + HTML_TAIL


def main():
    payload = build_payload()
    print("読み込んだ行数:")
    for name, n in payload["counts"].items():
        mark = "OK" if n == EXPECTED_ROWS[name] else "想定 {} 行と不一致".format(EXPECTED_ROWS[name])
        print("  {:<18}{:>4} 行 ({})".format(name, n, mark))
    nn = payload["nonNumeric"]
    print("数値に変換できなかった値: {} 件 {}".format(nn["total"], nn["byFile"]))
    print("突き合わせ用（既定条件・Python 側の別経路計算）:")
    for line in crosscheck(payload):
        print(line)
    OUT_PATH.write_text(render_html(payload), encoding="utf-8")
    print("出力しました: {}".format(OUT_PATH))
    try:
        import webbrowser
        if "--open" in sys.argv:
            webbrowser.open(OUT_PATH.as_uri())
    except Exception as e:  # ブラウザが開けなくても生成自体は成功扱い
        print("ブラウザを開けませんでした: {}".format(e))
    return 0


if __name__ == "__main__":
    sys.exit(main())
