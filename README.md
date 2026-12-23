# RSCopy アイテムデータビューア

RSCopy（2.4 beta / x64）のアイテム／オプションデータをブラウザで検索・閲覧できるビューアです。
アイテムの検索・絞り込み、詳細表示、Nx比較、BFU 3種比較、オプション（接頭辞）一覧を閲覧できます。

公開サイト: <https://zestydrunk.github.io/rscopy-item/>

- 対象バージョン（生成時）: `RSCopy 0.0542 rev1216 / Patch 70 (2026/12/11)`
- 生成件数: アイテム **12,121** 件（元データ 14,504 件から特殊版・重複版 2,383 件を除外）／ オプション（接頭辞）**972** 件
- 公開サイトは、このリポジトリの `main` ブランチ直下にある生成済みファイルを GitHub Pages で配信しています。

## ローカルで生成する

RSCopy のデータから、手元で同じサイトを生成できます。

### 必要なもの

- RSCopy 2.4 のデータ（`item_utf8.dat` / `japanese.llt` / `catalog.json` / `iconItem.smi`）
- Python 3.10 以上（3.13 で確認）
- **Pillow**（`iconItem.smi` を PNG タイルへ変換するため。ない場合もアイコン以外は生成できます）
- GUI を使う場合、tkinter は Python 標準に含まれています

### GUI で生成する

1. `builder\build_gui.bat` をダブルクリックします（またはリポジトリ直下で `python builder\build_item_site.py`）。
2. ゲームフォルダ（例: `C:\RSCopy`）を確認します。`builder` の祖先フォルダから自動検出します（見つからなければ `C:\RSCopy`）。
   - RSCopy はレジストリにパス情報がないため、**フォルダ／ファイルは手動選択も可能**です。
   - 「ゲームフォルダ」を選び直すと `item_utf8.dat` / `japanese.llt` / `catalog.json` / `iconItem.smi` を自動で拾い直します。
   - `iconItem.smi` が見つからない場合は、アイコンなしで出力します。
3. 出力フォルダ（既定: `builder` の親 = リポジトリ直下）を確認して「変換を実行」を押します。
4. 完了後、自動でブラウザが開きます（チェックを外せば開きません）。

### コマンドラインで生成する

```
python builder/build_item_site.py --cli --game-dir C:\RSCopy
# 出力先を明示する場合（既定は builder の親 = リポジトリ直下）
python builder/build_item_site.py --cli --game-dir C:\RSCopy --out .
# 個別指定
python builder/build_item_site.py --cli --item <item_utf8.dat> --llt <japanese.llt> --catalog <catalog.json> --icon-smi <iconItem.smi> --game-dir <RSCopy> --out <出力先>
```

### 生成したサイトを見る

出力フォルダ（既定はリポジトリ直下）の `index.html` をブラウザで開きます。`file://` で直接開けるように作られています。

## 開発・メンテナンスする方へ

生成済みサイト（`index.html` / `assets/` / `data/`）と生成ツール（`builder/`）を同じリポジトリで管理しています。
`main` ブランチ直下が GitHub Pages の公開内容になるため、公開サイトの更新はリポジトリ管理者が行います。

### リポジトリ構成

```
/ (リポジトリ直下 = 生成済みサイト / GitHub Pages 公開フォルダ)
  index.html            生成済みサイト
  assets/               生成済み CSS/JS/アイコン
  data/                 生成済みデータ（meta.js / items.js / prefixes.js）
  builder/              生成ツール一式（Python スクリプト・テンプレート・テスト）
    build_gui.bat
    build_item_site.py
    gui.py
    rscopy/             RSENTUT1・itemdb・LLT・SMI・サイト書き出し
    web/                サイトテンプレート（index.html / assets/app.js・style.css）
    assets/             サイトアイコンの元画像
    tests/test_rscopy.py
  docs/
    DEVELOPMENT.md      開発・データ形式メモ（実装仕様・逆解析結果・更新手順）
  README.md
```

### 再生成・テスト・公開手順

1. 生成ツールを更新したら、リポジトリ直下で再生成します。
   ```
   python builder/build_item_site.py --cli --game-dir <RSCopy>
   ```
2. テストを実行します。
   ```
   python builder/tests/test_rscopy.py <RSCopy>
   ```
3. 生成物（`index.html` / `assets/` / `data/`）と変更をコミットし、`main` ブランチに push します。
4. GitHub Pages のビルド完了後、公開サイトを確認します。

画面仕様・データ形式（`RSENTUT1`・レコード・LLT・アイコン等）・逆解析メモ・既知の制限・RSCopy アップデート時の再解析手順は、[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) にまとめています。

## クレジット

- サイトアイコン: `locked-chest` by **Lorc** — <https://game-icons.net/> （CC BY 3.0）、色を宝箱風の金色に変更して使用。
  `assets/chest.svg` / `icon.svg` / `icon-*.png` はこのアイコンから生成しています。
- アイテムアイコン: RSCopy 付属の `data/Misc/iconItem.smi` を変換して使用しています。
