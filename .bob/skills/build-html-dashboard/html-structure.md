# HTML構成ルール

## 基本方針
- **1ファイル完結**。CSS・JavaScript・データをすべて同一HTMLに埋め込む。
- **外部参照禁止**: `<script src>`、`<link href>`、`@import`、CDN、Webフォントを使わない。
- ローカルファイルを開くだけで動く。`fetch` で他ファイルを読まない（ブラウザが `file://` で拒否する）。
- `<meta charset="utf-8">` を必ず入れる。

## ファイル構成
```html
<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <title>…</title>
  <style>/* CSS */</style>
</head>
<body>
  <header>タイトル・対象・生成日時</header>
  <section id="kpi">KPIカード</section>
  <section id="charts">グラフ（インラインSVG）</section>
  <section id="table">明細テーブル</section>
  <script id="data" type="application/json">/* Pythonが埋め込むJSON */</script>
  <script>/* 描画用の素のJavaScript */</script>
</body>
</html>
```

## データ埋め込み
- Python 側で `json.dumps(data, ensure_ascii=False)` を使い、`<script type="application/json">` に入れる。
- 文字列中の `</` は `<\/` に置換する（`</script>` による途中終了を防ぐ）。
- 画面側は `JSON.parse(document.getElementById("data").textContent)` で読む。

## 描画
- グラフはインラインSVGを JavaScript で組み立てる。折れ線・棒・ゲージ程度なら自前関数で足りる。
- 軸ラベルには単位を必ず付ける（例: 流量 [m³/h]）。
- 判定の色は設計書の色ルールに従い、色だけに頼らず文字（PASS / FAIL / REF）も表示する。
- 画面幅が狭くても崩れないよう、CSS Grid か Flexbox で折り返す。

## 画面操作・ユーザー入力
設計書の 5.1（遷移）・5.2（入力）がある場合の実装ルール。
- **クリックできるカード**は `<div>` に `role="button"` と `tabindex="0"` を付け、クリックと Enter / Space の両方で動かす（Space は `preventDefault` でスクロールを止める）。ホバーとフォーカスの見た目を付け、「詳細を見る」などの案内文を表示する。
- **タブ遷移**は、手動のタブ切り替えと同じ関数を呼ぶ。`aria-selected`・`tabindex`・`hidden` を二重管理しない。切り替え後に遷移先を `scrollIntoView` し、一時的に強調する。
- **遷移先の `id`** は、描画関数で生成する HTML の中に付ける。イベントの登録は、描画後に行う。
- **入力の保存**は `localStorage` を使い、`try/catch` で失敗を表示する。`file://` で開いた場合は、ブラウザによって保存範囲がファイルのパス単位になる。この制限は画面か注記に書く。
- **キー**は `<接頭辞>:<対象ID>:<種別>` の形にし、保存値に対象 run や保存日時を含める。再試験・無効データと混同しない。
- 入力値を HTML に戻すときは、`innerHTML` ではなく `value` / `textContent` に入れる。やむを得ず `innerHTML` を使う場合は必ずエスケープする。
- 外部通信は行わない。保存データは Python の生成物（JSON）には入れない。

## 生成スクリプトの書き方
- 出力先と入力先は `pathlib.Path(__file__).parent` 基準で組み立てる（Windowsのパス区切り対策）。
- ファイル入出力は文字コードを明示する（読込 `utf-8-sig`、書込 `utf-8`）。
- コメントとUI文言は日本語。
