---
description: ダッシュボードを設計書の作成から生成まで固定の順序で作る
argument-hint: <ダッシュボード名>
---
`build-html-dashboard` スキルを有効化し、その手順に従ってダッシュボード「$1」を作成してください。

順序は次のとおりです。順番を入れ替えたり、飛ばしたりしないでください。
1. 目的・利用者・使うCSVを確認する（不明点のみ質問する）。
2. 設計書 `docs/dashboard_design_$1.md` を作成する。
3. 設計書を提示し、ユーザーの承認を得る。承認前に実装しない。
4. `dashboard/check_env.py` を実行して環境を確認する。
5. `dashboard/build_dashboard.py` を作成して実行し、`dashboard/dashboard.html` を生成する。
6. 設計書の検証項目を確認し、結果を報告する。

実行コマンドは、スキルの「実行コマンド」に従い、実行中のOSに合うものを使ってください（Mac は `python3.11`、Windows は `py -3.11`）。
その他の制約は `AGENTS.md` に従ってください。
