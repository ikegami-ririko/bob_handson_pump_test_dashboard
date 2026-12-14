---
name: build-html-dashboard
description: CSVから静的な自己完結HTMLダッシュボードを作る手順。設計書の作成、HTML構成、データ処理ルール、検証項目を定義する。ダッシュボードの設計・作成・改修を頼まれたときに使う。
---

# HTMLダッシュボード作成スキル

設計書を先に作り、承認を得てから実装する。実装は Python（CSV読込・集計）で自己完結HTML 1ファイルを生成する構成とする。**利用者は Windows を主とし、開発側の Mac でも同じものが動くこと**を前提にする。

## 制約（ここでは再掲しない）
標準ライブラリのみ・サーバー禁止・外部パッケージ禁止は、[`AGENTS.md`](../../../AGENTS.md) と [`block-external-deps.sh`](../../hooks/block-external-deps.sh) を正とする。CSV構造・計算式・単位などデータ固有の定義も AGENTS.md を正とする。

## 実行コマンド（OS別）
| 場面 | Mac（開発側。フックの制約で `python3.11` のみ） | Windows（利用者側） |
|---|---|---|
| 環境確認 | `python3.11 dashboard/check_env.py` | `py -3.11 check_env.py`（または `python check_env.py`） |
| 生成 | `python3.11 dashboard/build_dashboard.py` | `py -3.11 build_dashboard.py` |
| 一括実行 | — | [`run_dashboard.bat`](../../../dashboard/run_dashboard.bat) をダブルクリック |

- 利用者向けの手順書・案内文は Windows のコマンドで書く。
- Windows 専用のモジュール・関数（`msvcrt`、`winreg`、`os.startfile` など）は使わない。ブラウザは `webbrowser` で開く。
- Windows 実機での動作は、この環境（Mac）では確認できない。確認済みと書かず、「未確認（Windows実機で要確認）」と報告する。

## 手順
1. **要件確認**: 目的・利用者・判断内容・使う CSV を確認する。KPIの遷移（クリックで詳細タブへ移るか）や、コメントなど利用者の入力欄が要るかも確認する。不明点だけ質問する。
2. **設計書作成**: [`design-template.md`](design-template.md) を元に `docs/dashboard_design_<名前>.md` を作る。
3. **承認**: 設計書をユーザーに提示し、承認を得るまで実装しない。修正があれば設計書を直す。
4. **環境確認**: 上の表の「環境確認」を実行し、`ALL OK` を確認する。
5. **実装**: `dashboard/build_dashboard.py` を作る。HTML構成は [`html-structure.md`](html-structure.md)、データ処理は [`data-rules.md`](data-rules.md) に従う。
6. **生成**: 上の表の「生成」を実行し、`dashboard/dashboard.html` を出力する。
7. **検証**: 設計書の「検証項目」を1つずつ確認し、結果を報告する。確認できていない項目は未確認と明記する。
8. **案内**: Windows 利用者向けに、`run_dashboard.bat` のダブルクリックか、`dashboard.html` をエクスプローラーから直接開く手順を案内する。

## 既存ダッシュボードの改修
機能追加・修正を頼まれたときも、先に設計書を直し、ユーザーに確認してから実装する（手順 2〜3）。
- 修正するのは「設計書」と「生成スクリプト」（下の出力先の表）である。成果物の `dashboard.html` は生成物なので直接編集せず、スクリプトを実行して作り直す。
- 設計書、`build_dashboard.py`、`dashboard.html` のどれかが見当たらないときは、実装を進める前にユーザーへ確認する。無いまま推測で作らない。
- 表にない名前（`pump_dashboard.html`、`*-plan.md` など）を新しく作らない。既にあれば、設計書か成果物のどちらの役割か確認する。
- 改修した項目に対応する検証項目を、設計書の「検証項目」に追加する。

## 出力先
役割を区別する。**成果物は利用者に渡すもの、中間物は成果物を作るための途中のもの**である。
| 区分 | ファイル | パス | 編集方法 |
|---|---|---|---|
| 入力 | 元CSV | `dummy_csv/*.csv` | 変更しない |
| 中間物 | 設計書 | `docs/dashboard_design_<名前>.md` | 直接編集（実装前に承認を得る） |
| 中間物 | 生成スクリプト | `dashboard/build_dashboard.py` | 直接編集 |
| 中間物 | 環境チェック | `dashboard/check_env.py`（既存） | 原則変更しない |
| 中間物 | `__pycache__/` | `dashboard/__pycache__/` | 編集しない（`.gitignore` 済み） |
| 成果物 | ダッシュボードHTML | `dashboard/dashboard.html` | 編集しない。スクリプトで再生成する |
| 成果物（補助） | Windows起動 | `dashboard/run_dashboard.bat`（既存） | 原則変更しない |

- `build_dashboard.py` と `dashboard.html` の名前は、`run_dashboard.bat` が固定で参照するため変えない。設計書だけが `<名前>` ごとに分かれる。
- そのため、現状は1リポジトリにダッシュボード1つが前提である。2つ目を作ると上書きされる。必要になったら、`.bat` の改修とあわせてユーザーに相談する。
- 入力CSVは `dashboard/` の1つ上にある。スクリプトは `Path(__file__).parent.parent / "dummy_csv"` で参照する。

## 完了条件
- 設計書がユーザーに承認されている。
- `build_dashboard.py` が最後まで実行でき、`dashboard.html` が生成されている。
- 設計書の検証項目の結果を報告した。
