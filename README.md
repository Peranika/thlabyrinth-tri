# 東方の迷宮tri データベース

「東方の迷宮tri」(Labyrinth of Touhou Tri) のゲームデータから自動抽出した非公式データベースサイト。

- キャラクター 48人: スペル数値・強化スキル・固有スキルツリー・スキル一覧
- 敵 321種: 能力値・属性/状態異常/低下耐性・種族・ドロップ・使用スペル（exe から抽出）
- ボス 65体: ゲーム内「詳細閲覧」の主要行動パターン
- サブ装備 160種 / メイン装備: ソート・絞り込み可能な表、ドロップ元の逆引き
- ドロップテーブル
- 習得スペル・鍛練ツリー・バフ/状態異常一覧
- パッチノート: ReadMe の更新履歴を整形し、スペル・スキル・装備・敵・バフ名を各ページへリンク
- 日本語 / 英語のデータ表記切替

## 構成

```
tools/extract.py         ゲームデータ → docs/data/*.json の抽出スクリプト
tools/exe_enemies.py     exe の逆アセンブルによる敵データ抽出 (pefile, capstone)
tools/patches.py         ReadMe_{JP,EN}.txt の更新履歴 → パッチノート (名前をデータと照合してリンク)
tools/dxa.py             DxLib アーカイブ (.dxa v8) 読み出し
tools/extract_images.py  立ち絵・敵画像・アイコン → docs/img/、ファビコン → docs/favicon.* (Pillow)
docs/              GitHub Pages で公開する静的サイト (ビルド不要)
  index.html, app.js, style.css
  data/*.json      抽出結果 (生成物)
```

## データの更新

ゲームのアップデート後に再抽出する:

```
python tools/extract.py "D:\SteamLibrary\steamapps\common\Labyrinth of Touhou Tri"
```

引数を省略すると上記パスを使う。読み込むのは `Content/txt1/{JP,EN}/*.tsv`、`Content/data1/SkillTree/*.csv`、`ReadMe_{JP,EN}.txt` (更新履歴) など。
ゲーム本体のファイルはリポジトリに含めない。

## ローカル確認

```
python -m http.server -d docs 8000
```

ブラウザで http://localhost:8000/ を開く (`file://` では JSON を読めない)。

## 公開 (GitHub Pages)

リポジトリの Settings → Pages → Source を「Deploy from a branch」、Branch を `main` / `/docs` に設定。

## 解析メモ

- txt1 の TSV は UTF-16LE。**行番号 (1始まり) = ID**。
- `Skill.tsv`: キャラ N のスペルは ID `20N`〜`20N+19`、スキルは `2050+50N`〜。鍛練スキルは 7000〜。
  列 = 名前 / 種別 / 取得コスト / 補足説明。EN 版は2列目に空列が入る。
- `Spell.tsv`: 列見出しあり。威力(16桁) は 3桁×5 (攻撃/魔力/防御/精神/敏捷, 後半3つは推定)、先頭 `22` は回復系。
  防御(7桁) は 防御/精神。範囲コード = 陣営×100 + 形状×10 + 修飾。属性は 1炎〜9無 の桁の並び。
- `SkillTree/NN_M.csv`: セル `ID/前提`。前提は 3桁 (行[1始まり] + 列2桁) の連結。
  `00_T.csv` (鍛練) は表計算経由で小数化しており `7006.1` = `7006` / 前提 `100`。100番台のIDは接続線用セル。
- `EnemyDesc.tsv`: ボスの行動パターン文 (`@` が改行)。
- 敵データは exe (x64 デバッグビルド) 内: 敵IDごとのクラスのコンストラクタがセッター関数に即値を渡す。
  ファクトリ関数・セッターのアドレスは `tools/exe_enemies.py` 冒頭に記載 (exe 更新時は要確認)。
- 画像アーカイブ `img1.dxa` / `img2.dxa` (後者は更新分) は DxLib v8 形式。
  パスワードはゲームが実行時に設定する文字列で、`tools/extract_images.py` に記載。
