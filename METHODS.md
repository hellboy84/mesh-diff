# 集計の方法（プログラムとデータ）

集計のしかたや，手元で再現したい人向けの説明です。レポートと利用条件は [README.md](README.md)（トップページ）を見てください。  
リポジトリ: <https://github.com/hellboy84/mesh-diff>

NLM の `descYYYY.xml`（1ファイル約300MB）を項目ごとの TSV に分け，年版ごとに git で管理しています。
`data/` は年版ごとにフォルダを分けず，同じファイルを上書きしてコミットし，タグ（`mesh-2026`, `mesh-2027` …）を付けています。
git の履歴そのものが年版ごとの変更記録になるので，たとえば次のようにも比べられます。

```bash
git diff mesh-2026 mesh-2027 -- data/descriptors.tsv
```

## ファイル

| パス | 中身 |
|---|---|
| [scripts/fetch.py](scripts/fetch.py) | NLM から `descYYYY.xml` を `raw/` に取得する（サーバーの更新日を見て，変わっていなければ取らない） |
| [scripts/normalize.py](scripts/normalize.py) | XML → `data/*.tsv` |
| [scripts/report.py](scripts/report.py) | 2つの版の TSV を比べて `reports/` に差分のまとめを作る |
| [scripts/early.py](scripts/early.py) | 2015年版以前の主標目の総数と追加・削除の件数だけを数え，`reports/early/` に書く |
| [scripts/trend.py](scripts/trend.py) | 各差分の件数（`reports/*/summary.json` と `reports/early/`）から，変遷のグラフ（`images/trend.svg`）と数値（`reports/trend.tsv`）を作る |
| [table.html](table.html) | 詳細の TSV を全件，並べ替えられる表で見る一覧ページ（GitHub Pages 用） |
| `data/` | 最新の年版の TSV |
| `reports/` | 年版間の差分のまとめ（README.md：項目ごとの件数とリンク）と，項目ごとの TSV |
| `raw/` | 元の XML（git には入れない） |
| [categories.md](categories.md) | ツリーのカテゴリー（中分類まで）の一覧と日本語の参考訳 |
| [LICENSE](LICENSE) | プログラムのライセンス（CC0 1.0） |

スクリプトは Python 3 の標準ライブラリだけで動きます。

## data/ の中身

どの TSV も1行目が見出しで，2行目以降を全列の辞書順に並べています（同じ内容なら必ず同じファイルになる）。
改行・タブ・連続した空白は1つの空白にまとめています。

| ファイル | 1行の内容 |
|---|---|
| `descriptors.tsv` | 主標目の ID，名称，DescriptorClass |
| `dates.tsv` | 導入日（DateIntroduced），最終更新日（LastUpdated） |
| `trees.tsv` | ツリー番号，ID，名称（ツリー番号順） |
| `concepts.tsv` | 概念の ID，優先概念かどうか，概念名 |
| `concept_relations.tsv` | 概念どうしの関係（NRW = より狭い，BRD = より広い，REL = 関連） |
| `terms.tsv` | 用語（同義語・エントリー語）と，その属性 |
| `scopenotes.tsv` | 概念ごとの説明（スコープノート） |
| `registry_numbers.tsv` | 化学物質の登録番号など（CASN1Name，RegistryNumber，RelatedRegistryNumber） |
| `qualifiers.tsv` | 使える副標目の略号（カンマ区切り） |
| `related.tsv` | 関連語（See Related） |
| `entry_combinations.tsv` | 「この副標目との組み合わせは，別の主標目を使う」という指示 |
| `pharm_actions.tsv` | 薬理作用 |
| `notes.tsv` | 注記（Annotation，HistoryNote，PublicMeSHNote，ConsiderAlso，PreviousIndexing など） |
| `source.json` | 元ファイルの URL・サーバーの最終更新日時と，各表の行数 |

## 新しい年版を取り込む手順

主標目ファイルの更新は基本的に年1回です。例：2028年版を取り込む場合。

```bash
python3 scripts/fetch.py 2028
```

```bash
python3 scripts/normalize.py raw/desc2028.xml data
```

```bash
python3 scripts/report.py mesh-2027 data --out reports/2027-to-2028
```

```bash
python3 scripts/trend.py
```

[README.md](README.md) の「年版ごとの差分」の表に1行足してから，コミットしてタグを付けます。

```bash
git add README.md data reports images && git commit -m "MeSH 2028年版" && git tag mesh-2028
```

## 過去の年版

2025年版以前の XML は，NLM のアーカイブ（`https://nlmpubs.nlm.nih.gov/projects/mesh/YYYY/xmlmesh/descYYYY.xml`）から取得しています。
`data/` とタグは 2026年版からなので，過去の年版は `build/` に変換してから比べます（例：2024年版 → 2025年版）。

```bash
python3 scripts/fetch.py 2024 --url https://nlmpubs.nlm.nih.gov/projects/mesh/2024/xmlmesh/desc2024.xml
python3 scripts/normalize.py raw/desc2024.xml build/2024
python3 scripts/report.py build/2024 build/2025 --out reports/2024-to-2025
```

2016年版〜2024年版は，年ごとのレポートのページは作らず，件数を1ページにまとめています。
`--combined` を付けて版を古い順に並べると，隣り合う2つずつの TSV を `reports/YYYY-to-YYYY/` に書き，まとめのページを `--out` に書きます。

```bash
python3 scripts/report.py --combined --out reports/2016-to-2024 build/2016 build/2017 build/2018 build/2019 build/2020 build/2021 build/2022 build/2023 build/2024
```

2015年版以前は，変遷のグラフのために総数と追加・削除の件数だけを数えています。
NLM のアーカイブの圧縮版（`descYYYY.gz`）を読みながら主標目の ID だけを取り出すので，XML は保存しません。

```bash
python3 scripts/early.py 2002 2016
```

2023年版以前の XML は登録番号（RegistryNumber）の書き方が違います（`RegistryNumberList` で囲まれていない）。`normalize.py` はどちらの形も読めます。

## 年版ファイルの作り直し

年の途中で同じ年版のファイルが作り直されることがあります。
`fetch.py` を同じ年で実行すると，サーバー上の更新日が変わっていたときだけ取り直します。
