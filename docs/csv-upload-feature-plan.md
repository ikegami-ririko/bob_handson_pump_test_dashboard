# Plan: CSVアップロード機能（クライアント完結型）

## Top-Level Overview
サーバー不要・外部依存ゼロ（`file://` 動作）のまま、ブラウザ上で 1 つまたは複数の CSV ファイル（`performance_test.csv`, `test_summary.csv` 等）をドラッグ＆ドロップまたはファイル選択でアップロードし、JavaScript で即時パース・データ統合・再計算して KPI やグラフ、エラーログ（E-CALC-002 等）を動的に更新するクライアント完結型 CSV アップロード機能を実装する。
改修前に設計書（`docs/dashboard_analysis_pump.md`, `docs/dashboard_layout_pump.md`）を更新し、整合性を保つ。

---

## Sub-Tasks

### Sub-Task 1: 設計書（分析設計書・レイアウト設計書）の更新
- **Intent**: CSVアップロード機能（対応ファイル形式、パース仕様、エラーハンドリング、UI配置、初期データとの関係）を仕様化する。
- **Expected Outcomes**:
  - `docs/dashboard_analysis_pump.md` に CSV アップロード時のデータ処理ルール・新規ログコード（`I-CSV-001`, `W-CSV-001` 等）を追加。
  - `docs/dashboard_layout_pump.md` にヘッダーまたは計算条件周辺のファイルアップロード UI（ファイル選択/ドロップゾーン、読込ステータス、リセットボタン）のレイアウト仕様を追記。
- **Todo List**:
  1. `docs/dashboard_analysis_pump.md` を更新。
  2. `docs/dashboard_layout_pump.md` を更新。
- **Relevant Context**:
  - `docs/dashboard_analysis_pump.md`
  - `docs/dashboard_layout_pump.md`
- **Status**: `[ ] pending`

---

### Sub-Task 2: JavaScript による CSV パーサーおよびデータ集約・再構築エンジンの実装
- **Intent**: ブラウザ内で `performance_test.csv` を含む 7 種類の CSV をパースし、既存の `D`（ペイロードデータ構造）を動的に更新・再計算できる処理を実装する。
- **Expected Outcomes**:
  - CSV 文字列（`FileReader.readAsText`）を行・列に分解し、数値変換・行番号保持・集約処理を実行する純粋 JS 関数群が実装されていること。
  - 複数ファイルまたは 1 ファイルのみの差し替えでも既存データとマージして動作すること。
- **Todo List**:
  1. 汎用 CSV パース関数（ヘッダー行認識、クォート処理、改行分割）を JS 内に実装。
  2. ファイル名から対象テーブル（`performance_test`, `vibration_test` 等）を自動判定し、データ構造を再構築する関数を実装。
- **Relevant Context**:
  - `tools/build_dashboard.py` (JS テンプレート部)
- **Status**: `[ ] pending`

---

### Sub-Task 3: アップロード UI（ファイル選択・ドラッグ＆ドロップ・初期状態復帰）の実装
- **Intent**: ユーザーが直感的に CSV ファイルを読み込ませ、現在適用中のデータ状態を把握できるようにする。
- **Expected Outcomes**:
  - 画面上部（ヘッダーまたは計算条件付近）に「CSVファイルを読み込む（複数可 / ドラッグ＆ドロップ対応）」UI が配置されること。
  - アップロード成功時に読み込みファイル名・行数を通知ログ（`I-CSV-001`）に出力し、画面全体を即時再描画すること。
  - 「初期データに戻す」ボタンで初期埋め込みデータにワンクリックで戻せること。
- **Todo List**:
  1. HTML 構造にファイル選択 `<input type="file" multiple accept=".csv">` とドロップ領域、状態表示ラベル、初期復帰ボタンを追加。
  2. ドラッグ＆ドロップおよびファイル変更イベントハンドラを実装。
  3. アップロード完了後に `evaluate(cond)` および `render()` を呼び出して画面更新。
- **Relevant Context**:
  - `tools/build_dashboard.py`
- **Status**: `[ ] pending`

---

### Sub-Task 4: テスト検証・ダッシュボード再ビルド
- **Intent**: `python3.11 tools/build_dashboard.py` でビルドし、正常系 CSV および異常系 CSV（0値など）をアップロードして期待通りに動作・ログ出力することを確認する。
- **Expected Outcomes**:
  - ビルドがエラーなく通り、`dashboard.html` が生成されること。
  - 外部依存（`http://`, `https://`）がないこと。
  - 通常の CSV 読込、および異常データの CSV 読込で即座に E-CALC-002 がトリガーされること。
- **Todo List**:
  1. `tools/build_dashboard.py` を実行して `dashboard.html` を生成。
  2. 外部通信がないことを grep で検証。
  3. 検証項目チェック。
- **Status**: `[ ] pending`
