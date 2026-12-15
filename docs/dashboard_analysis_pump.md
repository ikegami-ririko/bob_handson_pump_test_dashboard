# 分析設計書: ポンプ試験データ分析ダッシュボード

作成日: 2026-12-15 / 状態: 承認済み

出典: `specs/appendix_a_dashboard_requirements.md`、`AGENTS.md`。仕様・許容値は設計用仮定であり、サンプル値は実測ではない。

## 1. 目的・利用者・判断内容
- 目的: 遠心ポンプ P001 の完成品検査 6 回分（T01〜T05、T04 のみ再試験）の結果を 1 画面で確認する。
- 利用者: 品質保証・検査担当者（Windows、Edge / Chrome）。
- 下す判断:
  - 出荷可否（総合判定）
  - 水力性能が保証値（揚程 30 m 以上・効率 70% 以上）を満たすか
  - 再試験（RUN004 FAIL → RUN006 PASS）の最終結果の採用根拠
  - 振動・耐圧・漏れ・外観寸法に問題がないか
  - 計算条件を変えたときの判定の変化と、所見・是正処置の記録

## 2. KPI・指標定義
| KPI / 指標名 | 定義・計算式 | 単位 | 判定基準（PASS/FAIL/REF） | 出典（CSV列） |
|---|---|---|---|---|
| 総合判定 | T01〜T05 の最終結果がすべて PASS なら PASS、それ以外は FAIL | - | PASS / FAIL | `test_summary.judgment`、`test_type`、`attempt_no` |
| 定格揚程 | RUN006 の C03（50 m³/h）の H。10 行平均から再計算し、0.1 m に丸めて判定 | m | 丸め後 ≧ 揚程保証値（既定 30 m）で PASS。丸め前も併記 | `performance_test` |
| 定格効率 | 同 C03 の η。0.1% に丸めて判定 | % | 丸め後 ≧ 効率保証値（既定 70%）で PASS。丸め前も併記 | `performance_test` |
| 最大振動 | RUN005 の振動 RMS の最大値（平均値も併記） | mm/s | 最大値 ≦ 振動上限（既定 2.8 mm/s、仮の値）で PASS | `vibration_test.vibration_rms_mms` |
| 耐圧低下 | RUN002 の開始圧 − 終了圧（elapsed_s の最小行と最大行） | MPa | 合否は元データ（RUN002 の `judgment`）を表示 | `pressure_test.pressure_mpa`、`test_summary.judgment` |
| 初回合格率 | 試験種別ごとに attempt_no=1 の試験が PASS の数 ÷ 5 | 件/5 | 参考指標。判定しない（現状 4/5） | `test_summary` |
| 運転時漏れ（④表示） | RUN003 の平均吐出圧 | MPa | 合否は元データの `judgment` を表示 | `leakage_test` |
| 外観・寸法（④表示） | RUN001 の外観 5 項目（文字値 `OK`）・寸法 7 項目（mm） | mm | 合否は元データの `judgment` を表示 | `inspection` |
| 性能（C01/C02/C04/C05） | 同様に再計算して表示 | m, %, kW | すべて REF（判定しない） | `performance_test` |

## 3. データソース（入力CSV）
| CSVファイル名 | 行数 | 主要列 | 結合キー | 用途・役割 |
|---|---|---|---|---|
| `test_summary.csv` | 6 | pump_id, test_run_id, test_type, attempt_no, start_time, end_time, judgment | test_run_id | 試験一覧、最終結果の採用 |
| `performance_test.csv` | 100 | test_run_id, condition_id, timestamp, flow_m3h, suction_pressure_mpa, discharge_pressure_mpa, rpm, torque_nm, water_temp_c | test_run_id + condition_id | 揚程・軸動力・効率の再計算（RUN004、RUN006 各 5 条件×10 行） |
| `vibration_test.csv` | 60 | test_run_id, condition_id, timestamp, vibration_rms_mms | test_run_id | RUN005 の時系列、最大・平均 |
| `pressure_test.csv` | 120 | test_run_id, condition_id, timestamp, elapsed_s, pressure_mpa | test_run_id | RUN002 の耐圧保持 |
| `leakage_test.csv` | 60 | test_run_id, condition_id, timestamp, discharge_pressure_mpa | test_run_id | RUN003 の運転時漏れ |
| `inspection.csv` | 12 | test_run_id, item_id, measured_value, unit, judgment | test_run_id | RUN001 の外観 5 項目・寸法 7 項目 |
| `analysis_results.csv` | 49 | test_run_id, condition_id, metric_name, metric_value, unit, judgment | test_run_id (+ condition_id) | 参考値のみ。KPI・判定には使わない |

- `pump_id` は `analysis_results` に無い。RUN001 の `condition_id` は空。

## 4. データ処理・分析ロジック
- 最終結果の採用ルール: 同じ `test_type` で `attempt_no` が最大の試験を最終結果に採用する（T04 は RUN006）。RUN004 は削除せず「初回」として保持・表示する。全 6 回の一覧に「採用」「初回」の別を付ける。
- 判定対象外・参考値（REF）: 性能の合否は C03 のみ。C01/C02/C04/C05 は REF と表示し判定しない。`analysis_results` の値は「参考」列に併記して差を示すだけで、KPI・判定に使わない。
- 異常・欠損・文字値: 削除しない。数値変換できなかった値（外観項目の `OK` など）は文字値として保持し、変換できなかった件数を画面に出す（数値変換の失敗を握りつぶさない）。
- 集計単位: 性能値は、条件ごとの 10 行の平均値（流量、吸込圧、吐出圧、回転数、トルク、水温）から計算する。行ごとの計算値の平均にしない。
- 計算式（g = 9.80665 m/s² 固定）:
  - 揚程 H = (Pd−Ps)/(ρg) + (vd²−vs²)/(2g) + (zd−zs)
  - 軸動力 Pshaft = 2π·n·T/60 [W]（表示は kW）
  - 効率 η = ρ·g·Q·H / Pshaft × 100
- 単位変換: Q は m³/h÷3600 で m³/s、圧力は MPa×10⁶ で Pa、軸動力は W で計算し kW で表示、揚程は m、効率は %。
- 丸め: 判定は揚程 0.1 m、効率 0.1% に丸めてから保証値と比較する。丸め前の値も併記する。
- 計算条件（利用者が変更可能。ブラウザに保存）:

| 条件 | 既定 | 選択肢・範囲 |
|---|---|---|
| 密度 | 固定値 1000 kg/m³ | 固定値入力（900〜1100）／水温から計算（10 行平均の水温。Kell の式） |
| 流速項 | 含めない | 含めない／配管径から計算（吸込 65 mm、吐出 50 mm。仮の値） |
| 高低差 zd−zs | 0 m | 数値入力 |
| 揚程保証値 | 30 m | 数値入力 |
| 効率保証値 | 70% | 数値入力 |
| 振動上限 | 2.8 mm/s（仮の値） | 数値入力 |

  - 流速は v = Q/A（A = π/4·D²）。
  - 不正入力（文字・範囲外）は反映せず、エラー文を出し、直前の有効値で計算を続ける。
  - 標準設定と異なる場合は警告バッジを出し、標準設定との差分を KPI に表示する。
  - 判定が PASS↔FAIL に反転したら通知を出す。
- 異常値・計算エラー時のフォールバック処理（演習・暫定版仕様）:
  - 流量（`flow_m3h`）等の非数値・無限大（`Infinity` / `NaN`）や 0 除算（軸動力 $P_{\text{shaft}} = 0$ 等）で計算不能（非有限値）となった場合、詳細ログ（`E-CALC-002`）を出力したうえで、測定条件（C01〜C05）ごとの固定代替値テーブルにフォールバックして計算・描画を継続する。
  - 代替値使用時も UI 上は代替値であることを明示せず通常どおり KPI・グラフ・合否判定を描画する（演習専用仕様）。
- 耐圧・漏れ・外観寸法: 合否基準値が元データに無いため、元データの `judgment` をそのまま表示する。耐圧低下 = 開始圧 − 終了圧。漏れは平均吐出圧。

## 5. 検算・突き合わせ方針
- 元 CSV を別経路（`python3.11` の一時スクリプト）で集計し、画面値と突き合わせる。
- 突き合わせ項目（既定条件の期待値）:

| 項目 | 期待値 | 事前確認（元 CSV 計算） |
|---|---|---|
| RUN006 C03 | 揚程 約 30.00 m、効率 約 69.97%（丸めて 70.0% で PASS）、軸動力 約 5.840 kW | 30.000 m、69.97%、5.84 kW（確認済み） |
| RUN004 C03 | 揚程 28.8 m、効率 67.6%（FAIL） | 28.797 m、67.62%（確認済み） |
| RUN004 → RUN006 の差（C03） | 揚程 +1.20 m、効率 +2.35 pt、FAIL → PASS | 実装後に確認 |
| 初回合格率・総合判定 | 4/5、PASS | 実装後に確認 |
| 流速項あり RUN006 C03 | 揚程 約 31.7 m、効率 約 73.8% | 実装後に確認 |
| 水温から密度を計算した RUN006 C03 | 揚程 約 30.1 m | 実装後に確認 |
| 最大振動 | 2.2 mm/s（上限 2.8 mm/s 以下で PASS） | 2.2（確認済み） |
| 耐圧低下 | 0.002 MPa（1.5010 → 1.4990 は丸め表示。RUN002 の開始・終了圧から算出） | 実装後に確認 |

- 確認できなかった項目は「未確認」と報告する。Windows 実機の動作は「未確認（Windows実機で要確認）」と報告する。

## 6. 未確定事項（仮置き）
- 振動上限 2.8 mm/s は仮の値（製品別基準で確定が必要）。
- 流速項の配管径 65 / 50 mm はフランジ径の仮流用で、内径ではない。
- 高低差は元データに無く、既定 0 m。
- 是正処置の内容は元データに無く、利用者が入力する。
- 耐圧・漏れ・外観寸法の合否基準値は元データに無い。

## 7. 動作ログ仕様（エラーコード表）
- 目的: 画面を見る利用者が、エラー・警告の原因をログで追えるようにする。サーバー送信・自動ファイル書込はしない（静的 HTML のため）。
- 記録先: メモリ（最大 500 件、超過分は古い順に破棄）、`localStorage`（キー `pumpdash:P001:log`）、`console`。利用者操作で `.txt` に保存できる。
- セッション管理: `sessionStorage`（キー `pumpdash:P001:log:sess`）によりセッション開始を判定し、別セッション・ブラウザ再起動時には前回のログを自動初期化して現在のセッションのログのみを管理する。
- 1 件の項目: 連番、日時（ISO・ローカル時刻）、レベル（DEBUG / INFO / WARN / ERROR）、コード、発生箇所（関数名。`.txt` のみ）、内容、補足（キー=値）。
- 同一の再描画内で同じコード・同じ補足は 1 回だけ記録する。

| コード | レベル | 意味 | 想定原因 | 対処 |
|---|---|---|---|---|
| I-APP-001 | INFO | ダッシュボードを開いた | — | 読込行数と、数値変換できなかった件数を確認する |
| I-COND-001 | INFO | 計算条件を変更した | 利用者の入力・標準設定に戻す | 変更前後の値を確認する |
| I-LOG-001 | INFO | ログを消去した | 利用者操作 | — |
| D-CALC-100 | DEBUG | 定格点の再計算結果 | 再描画のたび | 揚程・効率・軸動力・密度と総合判定の根拠を確認する |
| W-INPUT-001 | WARN | 入力値を反映しなかった | 文字・範囲外 | 範囲内の数値を入力する（直前の有効値で計算は継続） |
| W-JUDGE-010 | WARN | 判定が PASS↔FAIL に反転した | 計算条件の変更 | 直前の計算条件変更ログを確認する |
| W-STORE-001 | WARN | 計算条件を保存できない | 容量超過・保存禁止 | ブラウザ設定を確認する |
| W-STORE-002 | WARN | 計算条件の保存値を読めない | 保存値の破損 | 標準設定に戻す |
| W-STORE-003 | WARN | 保存した計算条件の一部が不正 | 範囲外・文字値 | 該当項目は標準値で計算する |
| W-STORE-004 | WARN | コメントを保存・読込・削除できない | 容量超過・保存値の破損 | ブラウザ設定を確認する |
| I-CSV-001 | INFO | CSV ファイルを取り込んだ | 利用者によるファイル選択・D&D | 読込ファイル名・件数を確認する |
| W-CSV-001 | WARN | CSV ファイルの形式・列が不正 | 未知のファイル名・ヘッダー不一致 | CSV のファイル名およびヘッダー列名を確認する |
| E-CALC-001 | ERROR | 再計算できない（元データに該当の試験・条件がない） | 元データの欠落 | Check test_run_id and condition_id in raw CSV |
| E-CALC-002 | ERROR | Calculation failed: non-finite result | 0 除算・欠損値（rpm/torque ゼロによる P=0、非数値など） | Check file, row range, and columns (rpm, torque, flow_m3h, pressure) in raw CSV |
| E-JS-900 | ERROR | 画面内部で例外が発生した | 想定外のデータ・不具合 | 内容と位置を `.txt` に保存して報告する |

