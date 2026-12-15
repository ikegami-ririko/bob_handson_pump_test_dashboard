# Plan: E-CALC-002原因特定（行番号・列名・異常原因）ログ機能拡張

## Top-Level Overview
CSVデータ更新時にKPI計算値が `Infinity` や `NaN` となる障害（E-CALC-002）が発生した際、保守担当者が元CSVのどの行・どの列、どのような異常理由（0除算、欠損値、NaN等）で発生したかをログから一目で特定できるようにする拡張改修を行う。
ログメッセージおよび詳細項目は、英語の一般的なフォーマット（例: `Calculation failed: non-finite result (division by zero / NaN)`）で出力し、設計書（`docs/dashboard_analysis_pump.md`, `docs/dashboard_layout_pump.md`）の整合性を保つ。

---

## Sub-Tasks

### Sub-Task 1: 設計書（分析設計書・レイアウト設計書）の更新
- **Intent**: E-CALC-002 のログ出力仕様（英語の汎用フォーマット、出力フィールドに元データ行番号、列、原因理由を追加）を定義・更新する。
- **Expected Outcomes**:
  - `docs/dashboard_analysis_pump.md` のログ定義テーブルにおいて、E-CALC-002 のメッセージ・詳細・原因特定項目が最新仕様に更新されていること。
  - `docs/dashboard_layout_pump.md` のログヘルプ・表示仕様が整合していること。
- **Todo List**:
  1. `docs/dashboard_analysis_pump.md` のログ定義表を更新（E-CALC-002 の英語メッセージフォーマットと詳細フィールド仕様を追記）。
  2. `docs/dashboard_layout_pump.md` のエラーログ説明・コード表の対応部分を確認・更新。
- **Relevant Context**:
  - `docs/dashboard_analysis_pump.md:101-116`
  - `docs/dashboard_layout_pump.md`
- **Status**: `[ ] pending`

---

### Sub-Task 2: Pythonビルドスクリプトでの元データ行番号・列情報メタデータ保持
- **Intent**: `performance_test.csv` 読み込み・集約時に、各条件の元データ行番号（CSV行番号）や各列の生データ情報を保持して JSON ペイロードへ含める。
- **Expected Outcomes**:
  - `perf` データの各条件（C01〜C05）において、対応する元CSVの行番号範囲または各行インデックス情報がペイロードに含まれること。
  - 数値変換失敗やゼロ値を含む行が特定可能になること。
- **Todo List**:
  1. `tools/build_dashboard.py` の `read_rows` または `build_payload` を改修し、`performance_test` の各行に CSV 行番号（1-based / header 考慮）を付与する。
  2. 条件（`condition_id`）ごとの集約データに、含まれる元CSVの行番号（`rows: [start, end]` または行番号リスト）および各列の0値・非数値有無のメタデータを格納する。
- **Relevant Context**:
  - `tools/build_dashboard.py:39-102`
- **Status**: `[ ] pending`

---

### Sub-Task 3: JavaScript 計算処理・E-CALC-002 ログ出力の汎用英語フォーマット化と行・列特定情報追加
- **Intent**: `calc()` 関数において非数値（`Infinity` / `NaN`）を検知した際、何が原因（例: `P == 0 (rpm=0 or torque=0 -> division by zero)`、`rho <= 0`、`Q is NaN` 等）かを判定し、該当する元CSVファイル名・行番号・列名・計算エラー種別を一般的な英語ログとして出力する。
- **Expected Outcomes**:
  - E-CALC-002 のログ出力が英語の標準的フォーマットになり、`file: "performance_test.csv"`, `rows: [...]`, `cause: "division_by_zero"`, `zero_or_nan_cols: [...]` 等の構造化詳細が出力されること。
  - ログヘルプテキスト（`LOG_HELP['E-CALC-002']`）も整合した内容に調整されること。
- **Todo List**:
  1. `tools/build_dashboard.py` の内包 JS 内 `calc()` 関数を改修し、非数値発生時の原因分析ロジック（0除算、無効値、NaN）を実装。
  2. `log('ERROR', 'E-CALC-002', 'calc', 'Calculation failed: non-finite result', details)` の形式で出力。
  3. `LOG_HELP` の E-CALC-002 項目を更新。
- **Relevant Context**:
  - `tools/build_dashboard.py:390-410` (LOG_HELP)
  - `tools/build_dashboard.py:517-536` (calc)
- **Status**: `[ ] pending`

---

### Sub-Task 4: ダッシュボードの再ビルドと検証
- **Intent**: `python3.11 tools/build_dashboard.py` を実行して `tools/dashboard.html` を生成し、正常系データでの動作および異常系（ゼロ除算等のデータ時）のエラーログ出力内容を検証する。
- **Expected Outcomes**:
  - `tools/check_env.py` で `ALL OK` が確認できること。
  - `python3.11 tools/build_dashboard.py` で `dashboard.html` が正常生成され、検算（crosscheck）が通ること。
  - 生成された HTML 内で E-CALC-002 発生時のログが期待通りの英語形式・行番号付きで出力されること。
- **Todo List**:
  1. `tools/build_dashboard.py` を実行して `tools/dashboard.html` を再生成。
  2. 外部依存（`http://`, `https://`）が含まれていないことを検証。
  3. テスト用の異常値（例: rpm=0 やトルク=0）が与えられた場合に、意図通り CSV 行番号・列名・英語ログが出力されるか確認。
- **Relevant Context**:
  - `tools/build_dashboard.py:140-165`
  - `tools/check_env.py`
- **Status**: `[ ] pending`
