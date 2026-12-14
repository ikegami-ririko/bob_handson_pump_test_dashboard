# AGENTS.md

This file provides guidance to agents when working with code in this repository.

## プロジェクト概要
- ビルド/lint/テストの仕組みは無く（git管理外）、単体テスト実行コマンドも存在しない。スクリプトの検証は `python3.11 <script>.py` を直接実行する（`python3.11` は pyenv 3.11.11 で利用可能）。
- 目的はダッシュボード作成（ハンズオン）。素材は遠心ポンプ完成品検査の設計書 [`遠心ポンプ_完成品検査試験計画書.docx`](遠心ポンプ_完成品検査試験計画書.docx) と、それに基づく架空のサンプルCSV [`dummy_csv/`](dummy_csv)。
- docx の読み取りは `office_read`（serial呼び出しのみ）を使う。docx 内の数値は設計用仮定・架空値であり実測ではない。
- ダッシュボード作成は `/new-dashboard <名前>`（[`.bob/commands/new-dashboard.md`](.bob/commands/new-dashboard.md)）と、スキル `build-html-dashboard`（[`.bob/skills/build-html-dashboard/`](.bob/skills/build-html-dashboard/SKILL.md)）で手順が固定されている。順序: 設計書 `docs/dashboard_design_<名前>.md` 作成 → **ユーザー承認（承認前に実装しない）** → `python3.11 dashboard/check_env.py`（`ALL OK` を確認）→ `dashboard/build_dashboard.py` 作成・実行 → `dashboard/dashboard.html` 生成 → 設計書の検証項目を確認。
- `dashboard/` には [`check_env.py`](dashboard/check_env.py)（標準ライブラリのホワイトリスト検査）と [`run_dashboard.bat`](dashboard/run_dashboard.bat)（Windows用ランチャー。`check_env.py` → `build_dashboard.py` → `dashboard.html` を開く）が既存。`build_dashboard.py` と `docs/` は未作成。
- **利用者は Windows、開発側は Mac**。Windows 専用API（`msvcrt`, `winreg`, `os.startfile` 等）は使わず、ブラウザは `webbrowser` で開く。Windows 実機の動作は Mac から確認できないため「未確認（Windows実機で要確認）」と報告する。利用者向けの案内は Windows のコマンド（`py -3.11 ...`）で書く。
- CSV は `open(path, encoding="utf-8-sig", newline="")` + `csv.DictReader` で読む（BOM対策）。読込後にファイルごとの行数を表示し、数値変換に失敗する値（例: `OK`）は握りつぶさず別扱いで保持する。生成後は HTML に `http://` / `https://` の `src`/`href` が無いことを確認する。

## 環境制約（フック強制）
フック定義: [`.bob/hooks/block-external-deps.sh`](.bob/hooks/block-external-deps.sh) / [`.bob/settings.json`](.bob/settings.json)（PreToolUse。`.bob/.bob/` に同内容の複製があるが、`sh .bob/hooks/...` はワークスペースルート相対のため有効なのは `.bob/` 直下）。
- Python は **`python3.11` のみ**許可。`python` / `python3` / `python3.12` 等は execute_command でブロックされる。
- 外部パッケージ禁止: `pip` / `uv` / `poetry` / `conda` 等の実行、`requirements.txt` / `package.json` / `pyproject.toml` / `Pipfile` の作成・編集は不可 → **標準ライブラリのみ**（csv, statistics, datetime, json, html 等）で実装する。
- Node.js系（node/npm/npx/yarn/pnpm/bun/deno）は実行不可。
- サーバー起動禁止（`http.server`, flask, uvicorn, streamlit, `serve` を含むコマンド全般。コマンド文字列に "serve" を含むだけでブロックされる）。→ ダッシュボードは **静的な自己完結HTMLファイル**として出力し、ブラウザで直接開く。
- 仮想環境ルール（グローバル）は本ハンズオンでは外部パッケージを入れないため不要。

## CSVデータ構造（`dummy_csv/`、1台=P001、7ファイル）
- 全ファイルが `test_run_id`（RUN001〜RUN006）で結合される。`test_summary.csv` が親（pump_id, test_type=T01〜T05, attempt_no, judgment）。
- test_type 対応: T01=外観・寸法検査(`inspection.csv`), T02=耐圧(`pressure_test.csv`), T03=漏れ(`leakage_test.csv`), T04=性能(`performance_test.csv`), T05=振動(`vibration_test.csv`)。
- **再試験**: RUN004（T04 attempt1, FAIL）→ RUN006（T04 attempt2, PASS）。別IDで保存され元データは削除しない。性能の代表値・振動等の「最終結果」は RUN006 を採用し、RUN004 を除外/混同しない（`performance_test.csv` は RUN004/RUN006 各50行＝5条件×10行）。
- `condition_id`（C01〜C05）は性能試験の流量条件（30/40/50/55/60 m3/h）。定格点は C03（50 m3/h）。`inspection.csv` と `test_summary.csv` には condition_id が無い。`analysis_results.csv` の RUN001 は condition_id が空。
- `analysis_results.csv` は縦持ち（metric_name/metric_value/unit/judgment）。judgment は PASS / FAIL / **REF（参考値・判定対象外）**。性能で判定対象は定格点 C03 の head と efficiency のみ。
- 他CSVは時系列の横持ち（timestamp は ISO8601、1秒間隔）。`inspection.csv` の measured_value は数値と `OK` が混在（`-` 単位は目視項目）。
- 異常サンプルは削除せず無効理由を保持する（docx 5章の方針）。
- RUN004 と RUN005 の実施時間帯は一部重複している（性能 10:00-10:15、振動 10:08-10:09）。これは仕様どおりで異常ではない。

## 計算式・単位（docx 5章）
- 揚程 H=(Pd−Ps)/(ρg)+(vd²−vs²)/(2g)+(zd−zs)、軸動力 Pshaft=2πnT/60、効率 η=ρgQH/Pshaft×100。Q は m³/s、圧力は Pa、Pshaft は W に統一してから計算。CSV の圧力は **MPa**、流量は **m³/h**、トルクは N·m、回転数は rpm。
- FFT は振動異常の原因調査時のみ。型式・ロット単位の集計は効率・揚程・振動・初回合格率・再試験率。
- 出荷承認 = 必要試験の有効な PASS かつ未解決不適合なし。

## コードスタイル
- 既存コードなし。新規作成時は日本語コメント/UI文言（ドキュメントが日本語）、Python 3.11 標準ライブラリのみ、CSVは `csv` モジュール（UTF-8）で読む。
