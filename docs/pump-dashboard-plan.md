# ポンプ試験データ分析ダッシュボード 初期版 実装計画

## 概要
- 目的: `data/*.csv`（7ファイル）から、遠心ポンプ P001 の完成品検査ダッシュボード（自己完結 HTML 1 ファイル）を生成する。
- 範囲: `specs/appendix_a_dashboard_requirements.md` の F1〜F34 をすべて実装する（ユーザー確認済み）。
- 方式: `tools/build_dashboard.py`（Python 標準ライブラリのみ）が CSV を読み、JSON を埋め込んだ `tools/dashboard.html` を出力する。描画は素の JavaScript とインライン SVG。揚程・効率の再計算は計算条件パネルで即時再実行するため、JS 側で行う（Python 側は元データの整形と期待値検証用の集約まで）。
- 進め方: `build-html-dashboard` スキルに従い、設計書 2 本を先に作成して承認を得てから実装する。
- 制約の出典: `AGENTS.md`、`.bob/hooks/block-external-deps.sh`。`python3.11` のみ使用し、`serve` を含むコマンドは使わない。
- 注意: 計画ファイル名はスキルの出力先表に無い名前。実装完了後に削除してよい。

## 確認済みの前提（実データ）
- `test_summary`: RUN001〜RUN006。T04 のみ RUN004（attempt 1, FAIL）と RUN006（attempt 2, PASS）。
- `performance_test`: 列 `flow_m3h, suction_pressure_mpa, discharge_pressure_mpa, rpm, torque_nm, water_temp_c`（条件 C01〜C05 × 10 行 × 2 試験）。
- `vibration_test`: `vibration_rms_mms`。`pressure_test`: `elapsed_s, pressure_mpa`。`leakage_test`: `discharge_pressure_mpa`。
- `inspection`: `item_id`（I01〜I05 外観＝文字値 `OK`、I06〜I12 寸法）。RUN001 のみ 12 行。
- `analysis_results`: `metric_name, metric_value, unit, judgment`。RUN001 は `condition_id` が空。参考列のみに使う。
- `tools/check_env.py` と `tools/run_dashboard.bat` は既存で変更しない。`docs/`、`tools/build_dashboard.py` は未作成。

## サブタスク

### 1. 分析設計書の作成
- Intent: KPI・計算式・データ処理ルールを承認可能な形にする。
- Expected Outcomes: `docs/dashboard_analysis_pump.md` がテンプレート `analysis-design-template.md` の全章を満たし、ユーザーが承認する。
- Todo:
  1. KPI 6 種（総合判定、定格揚程、定格効率、最大振動、耐圧低下、初回合格率）の定義・判定基準・出典を記載。
  2. データソース 7 CSV の列・結合キー・用途を記載。
  3. 最終結果の採用ルール（attempt 最大）、REF の扱い、文字値・欠損の件数表示、条件ごと 10 行平均後の計算、丸め後比較、単位変換を記載。
  4. 計算条件（密度固定/水温計算、流速項、高低差、保証値、振動上限）の既定値と範囲、検算方針（RUN006 C03 約 30.00 m / 69.97% / 5.840 kW、RUN004→RUN006 差 +1.20 m・+2.35 pt、流速項あり・水温密度の期待値）を記載。
  5. 未確定事項（振動上限 2.8 mm/s、配管径 65/50 mm、高低差 0 m、是正処置）を仮置きと明記。
- Relevant Context: `.bob/skills/build-html-dashboard/analysis-design-template.md`、`data-rules.md`、`AGENTS.md` のデータ仕様、付録A の D 章。
- Status: [ ] pending

### 2. レイアウト・デザイン設計書の作成
- Intent: 画面構成・操作・保存・検証項目を承認可能な形にする。
- Expected Outcomes: `docs/dashboard_layout_pump.md` がテンプレートの全章を満たし、ユーザーが承認する。
- Todo:
  1. ワイヤーフレーム（ヘッダー、KPI 6 枚、計算条件パネル、4 タブ、②のサブタブ 2 つ）。
  2. パネル仕様（グラフ 8 種前後と表の一覧、PASS=緑 / FAIL=赤 / REF=灰＋文字併記）。
  3. 遷移表（KPI→タブ・スクロール位置、← → Home End、通知バナー）。
  4. 入力仕様（計算条件の保存キーと、コメント 4 か所＝入力者名＋本文 1000 文字）。キー形式 `<接頭辞>:<対象ID>:<種別>`。`file://` の保存範囲の注記。
  5. 検証項目（付録A の N1〜N7 と F1〜F34 に対応）を表にする。
- Relevant Context: `layout-design-template.md`、`html-structure.md`、付録A の B・C 章。
- Status: [ ] pending

### 3. 生成スクリプトの骨格とデータ読込
- Intent: CSV 読込・行数確認・JSON 埋め込み・HTML 出力の土台を作る。
- Expected Outcomes: `python3.11 tools/build_dashboard.py` が最後まで実行され、行数（6/100/60/120/60/12/49）を表示し、`tools/dashboard.html` を出力する。
- Todo:
  1. `Path(__file__).parent.parent / "data"` から `utf-8-sig` で読込。数値変換失敗は握りつぶさず、文字値として保持し件数を集計。
  2. 再試験の属性（採用/初回）を付与し、元データは削除しない。
  3. `json.dumps(ensure_ascii=False)` ＋ `</` → `<\/` 置換で `<script id="data" type="application/json">` に埋め込み。
  4. 生成日時と画面用のメタ情報を付与。
- Relevant Context: `tools/check_env.py`（使用可能モジュール）、`data-rules.md`、`html-structure.md`。
- Status: [ ] pending

### 4. 計算ロジックと計算条件パネル（F11〜F29）
- Intent: 条件変更で即時再計算できる判定・計算を実装する。
- Expected Outcomes: 既定条件で RUN006 C03 が約 30.00 m / 69.97% / 5.840 kW、初回合格率 4/5、総合判定 PASS。条件変更で全画面が更新される。
- Todo:
  1. 揚程・軸動力・効率の計算（10 行平均→計算、g=9.80665、単位統一、0.1 m / 0.1% 丸め後に保証値と比較、丸め前も併記）。
  2. 密度（固定/水温計算）、流速項（配管径 65/50 mm）、高低差、保証値、振動上限の入力と検証（不正値はエラー表示し直前有効値で計算継続）。
  3. 折りたたみパネル、1 行要約、標準設定に戻す、`localStorage` 保存、標準との差分警告バッジ。
  4. PASS↔FAIL 反転時の通知バナー（閉じるボタン付き）。
  5. 参考値（`analysis_results`）を「参考」列として併記（KPI・判定には不使用）。
- Relevant Context: 付録A の D 章、`AGENTS.md` のデータ仕様。
- Status: [ ] pending

### 5. 画面構成・タブ・KPI・表（F1〜F8, F30, F31）
- Intent: ヘッダー、KPI カード、4 タブ、サブタブ、各表を実装する。
- Expected Outcomes: 6 枚の KPI が表示され、クリック/Enter/Space で指定タブ・位置へ遷移し、タブは ← → Home End で移動できる。
- Todo:
  1. ヘッダー（対象機、総合判定、生成日時、計算条件要約）。
  2. KPI カード（`div role="button" tabindex="0"`、Space は `preventDefault`）。
  3. タブ①〜④と、②のサブタブ（最終結果／再試験の経緯）。各タブに概要 1 行と「このタブでは…確認できます」。
  4. ①再試験ルール説明・内訳・全 6 回の一覧（採用/初回表示）、②の測定値一覧、再試験フロー、C03 差の表、④の外観 5 項目・寸法 7 項目の表。
  5. 遷移は手動切替と同じ関数を使い、`scrollIntoView` と一時強調を行う。
- Relevant Context: `html-structure.md`（画面操作の節）。
- Status: [ ] pending

### 6. グラフとコメント欄（F7〜F10, F32〜F34）
- Intent: インライン SVG のグラフとコメント入力を実装する。
- Expected Outcomes: Q-H・Q-η・Q-P、RUN004/RUN006 比較（破線/実線）、振動時系列（上限線・最大点注記）、耐圧保持、運転時漏れが描画される。コメント 4 か所が保存・クリアでき、再読込後も保持される。
- Todo:
  1. 自前の折れ線描画関数（軸ラベルに単位、凡例、ホバー/フォーカスで値表示）。
  2. 振動の最大値点に注記。保証値・上限の基準線。
  3. コメント欄（①総合所見、②-2 是正処置、③振動所見、④構造・外観所見）。入力者名＋本文 1000 文字、未保存表示、「他端末と共有されない」注記、`value`/`textContent` で表示。
- Relevant Context: `html-structure.md`、付録A の F32〜F34。
- Status: [ ] pending

### 7. 非機能対応と検証
- Intent: 制約を満たし、検証結果を正直に報告する。
- Expected Outcomes: レイアウト設計書の検証項目が埋まり、未確認項目は「未確認」と明記される。
- Todo:
  1. 375px 幅で横スクロールなし、操作要素 40px 以上、`prefers-reduced-motion` 対応、判定の文字併記。
  2. 外部参照なし（`http://` `https://` の `src`/`href` が 0 件）を grep で確認。
  3. 元 CSV との突き合わせ（RUN006 C03 の手計算など）、`python3.11 tools/check_env.py` で `ALL OK`。
  4. ブラウザでの表示・操作確認は、可能な範囲で行う。できない項目は「未確認」と報告。Windows 実機は「未確認（Windows実機で要確認）」。
- Relevant Context: 検証項目表（レイアウト設計書 6 章）、`AGENTS.md`。
- Status: [ ] pending

## 進め方
- サブタスク 1→2 を完了し、ユーザーの承認を得るまでサブタスク 3 以降に入らない。
- 各サブタスク完了ごとにユーザーが確認してから次へ進む。
