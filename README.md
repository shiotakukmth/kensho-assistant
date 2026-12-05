# 懸賞アシスタント（半自動）

懸賞の応募ページを一覧で管理し、応募フォームに氏名・住所などを自動入力するツールです。
**最後の「送信」ボタンはご自身で内容を確認して押します。**

- `docs/` … スマホ用Webアプリ（GitHub Pages で公開）。懸賞一覧の管理と、自動入力ブックマークレットの作成
- `pc/` … パソコン用（Python + Playwright）。締切順に1件ずつ開いて自動入力
- `docs/filler.js` … フォーム自動入力のロジック（スマホ版・PC版で共通）
- `scripts/fetch_feeds.py` … 懸賞情報のRSSを取得して `docs/feed.json` を作る（GitHub Actions で3時間ごとに自動実行）

## 懸賞情報の自動取得
`.github/workflows/fetch-feeds.yml` が3時間ごとに `scripts/feeds.json` のRSS（現在は[懸賞当確](https://www.ken-kaku.com/rss.html)の公式RSS）を取得し、スマホ版の「🔎 新着」タブに表示します。
気になるものを「＋ 一覧に追加」すると応募リストに入ります。取得元を増やすときは、公式にRSSを配信しているサイトだけを `scripts/feeds.json` に追加してください。
※ GitHub は60日間リポジトリに動きがないと定期実行を止めます。止まったら Actions 画面で再度有効にしてください。

## しないこと（安全のため）
- 自動送信・自動クリック（多くの懸賞が規約で自動応募を禁止しているため）
- CAPTCHA（画像認証）の回避、規約同意・メルマガ登録のチェック
- 複数アカウント・重複応募

## 個人情報の扱い
- スマホ版: 氏名・住所などはスマホのブラウザ内（localStorage）と、自分で作ったブックマークの中だけに保存されます。サーバーやこのリポジトリには送られません。
- PC版: `pc/profile.yaml` に書きます。`.gitignore` 済みなのでコミットされません。

## スマホで使う
1. GitHub Pages で公開した URL（`https://<ユーザー名>.github.io/<リポジトリ名>/`）をスマホで開く
2. 共有メニュー →「ホーム画面に追加」でアプリのように使えます
3. 「自分の情報」を入力して保存 →「自動入力」タブで自動入力コードをコピーし、画面の手順でブックマークに登録
4. 懸賞一覧で「開く」→ 応募フォームでブックマーク「懸賞入力」を呼び出す → 確認して送信 →「✓ 応募済」

Android では、ホーム画面に追加したあと他のアプリの「共有」から懸賞URLを直接送れます。

## パソコンで使う
```
cd pc
pip install -r requirements.txt
python -m playwright install chromium   # Google Chrome があれば不要
cp profile.example.yaml profile.yaml     # 自分の情報を書く
python kensho.py add https://example.com/campaign --title "〇〇プレゼント" --deadline 2026-12-31
python kensho.py list
python kensho.py collect                 # 新着懸賞を一覧に取り込む
python kensho.py fill                    # Enter=再入力 d=応募済 k=スキップ n=保留 q=終了
```

## 対応している入力欄
氏名（姓・名 / 一括）、フリガナ（カタカナ・ひらがな自動判定）、メール・確認用メール、郵便番号（7桁 / 3+4分割）、
都道府県（プルダウン）、市区町村・番地・建物名・住所一括、電話番号（一括 / 3分割）、生年月日（年月日プルダウン / 一括）、年齢・年代、性別、職業。
入力した欄は黄色、自分で入れる必須欄は赤枠で表示されます。
