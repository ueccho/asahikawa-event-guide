# 旭川イベントガイド（自動収集＋スマホ承認）

旭川経済新聞の特集ページ「旭川イベントガイド」のデータを自動で集める仕組みです。

## 流れ

1. 1日3回（6時・12時・18時）、`sources.yml` の観測先をAI（Claude）が見に行く
2. 新しいイベントを1件ずつ GitHub の Issue として作る → スマホのGitHubアプリに通知
3. Issueを閉じると承認
   - ✅ 載せる：「Close as completed（完了として閉じる）」
   - ❌ 載せない：「Close as not planned（対応しないで閉じる）」
   - ✏️ 直して載せる：コメントで指示（例「開始は14時」）→ 完了として閉じる
4. 承認されたものが `docs/events.json` に入り、特集ページが5分ほどで更新される

特集ページの本文は最初に一度貼るだけ。あとはCMSを触りません。

## ファイル

| ファイル | 役割 |
|---|---|
| `sources.yml` | 観測先リスト。ここを編集すれば観測先を増減できる |
| `prompts/collect.md` | AIへの収集の指示 |
| `prompts/revise.md` | コメントで修正するときの指示 |
| `docs/events.json` | 掲載中のイベント（特集ページが読みに来る） |
| `data/known.json` | 一度Issueにしたものの記録（同じ候補を何度も出さないため） |
| `page/body.html` | 特集ページの本文に貼るHTML |
| `page/style.css` | 特集ページの「追加CSS」に貼るCSS |
| `.github/workflows/collect.yml` | 収集の自動実行 |
| `.github/workflows/approve.yml` | 承認の反映 |

## 手動で収集を動かす

GitHubのリポジトリ →「Actions」→「収集（観測先を見に行って候補を作る）」→「Run workflow」

## 掲載中のイベントを消したいとき

`docs/events.json` から該当する1件（`{` から `}` まで）を消して保存する。
