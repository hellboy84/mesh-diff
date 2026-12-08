# MeSH Diff

MeSH（Medical Subject Headings）の主標目ファイル（`descYYYY.xml`）を年ごとに TSV に変換して git で管理し、
年版のあいだで何が変わったか（追加・削除・名称変更・ツリーの移動・同義語・定義など）を確かめるための個人的な試行です。

- 非公式のプロジェクトです。米国国立医学図書館（NLM）とは無関係で、NLM の承認も受けていません。
  MeSH の正式な情報源は <https://www.nlm.nih.gov/mesh/> です。
- `data/` と `reports/` は NLM の MeSH（XML 版）を TSV に変換・集計したもので、元のデータから形式を変えています。

- ページ: <https://hellboy84.github.io/mesh-diff/>
- リポジトリ: <https://github.com/hellboy84/mesh-diff>

## 年版ごとの差分

| 差分のまとめ | 旧版（サーバーの最終更新） | 新版（サーバーの最終更新） |
|---|---|---|
| [2026年版 → 2027年版](reports/2026-to-2027/README.md) | `desc2026.xml`（2026-08-12） | `desc2027.xml`（2026-12-01） |

取り込んだ年版には git のタグ（`mesh-2026`, `mesh-2027`）を付けています。

## ファイル

| パス | 中身 |
|---|---|
| [scripts/fetch.py](scripts/fetch.py) | NLM から `descYYYY.xml` を `raw/` に取得する（サーバーの更新日を見て、変わっていなければ取らない） |
| [scripts/normalize.py](scripts/normalize.py) | XML → `data/*.tsv` |
| [scripts/report.py](scripts/report.py) | 2つの版の TSV を比べて `reports/` に差分のまとめを作る |
| `data/` | 最新の年版の TSV（年版ごとに上書きしてコミットし、タグを付ける） |
| `reports/` | 年版間の差分のまとめ（README.md と詳細の TSV） |
| `raw/` | 元の XML（git には入れない） |

スクリプトは Python 3 の標準ライブラリだけで動きます。

`data/` は年版ごとにフォルダを分けず、同じファイルを上書きしています。
git の履歴そのものが年版ごとの変更記録になるので、たとえば次のように比べられます。

```bash
git diff mesh-2026 mesh-2027 -- data/descriptors.tsv
```

## data/ の中身

どの TSV も1行目が見出しで、2行目以降を全列の辞書順に並べています（同じ内容なら必ず同じファイルになる）。
改行・タブ・連続した空白は1つの空白にまとめています。

| ファイル | 1行の内容 |
|---|---|
| `descriptors.tsv` | 主標目の ID、名称、DescriptorClass |
| `dates.tsv` | 導入日（DateIntroduced）、最終更新日（LastUpdated） |
| `trees.tsv` | ツリー番号、ID、名称（ツリー番号順） |
| `concepts.tsv` | 概念の ID、優先概念かどうか、概念名 |
| `concept_relations.tsv` | 概念どうしの関係（NRW = より狭い、BRD = より広い、REL = 関連） |
| `terms.tsv` | 用語（同義語・エントリー語）と、その属性 |
| `scopenotes.tsv` | 概念ごとの定義（スコープノート） |
| `registry_numbers.tsv` | 化学物質の登録番号など（CASN1Name、RegistryNumber、RelatedRegistryNumber） |
| `qualifiers.tsv` | 使える副標目の略号（カンマ区切り） |
| `related.tsv` | 関連語（See Related） |
| `entry_combinations.tsv` | 「この副標目との組み合わせは、別の主標目を使う」という指示 |
| `pharm_actions.tsv` | 薬理作用 |
| `notes.tsv` | 注記（Annotation、HistoryNote、PublicMeSHNote、ConsiderAlso、PreviousIndexing など） |
| `source.json` | 元ファイルの URL・サーバーの最終更新日時と、各表の行数 |

## 新しい年版を取り込む手順

主標目ファイルの更新は基本的に年1回（12月ごろ）です。例：2028年版を取り込む場合。

```bash
python3 scripts/fetch.py 2028
```

```bash
python3 scripts/normalize.py raw/desc2028.xml data
```

```bash
python3 scripts/report.py mesh-2027 data --out reports/2027-to-2028
```

この README の「年版ごとの差分」の表に1行足してから、コミットしてタグを付けます。

```bash
git add README.md data reports && git commit -m "MeSH 2028年版" && git tag mesh-2028
```

```bash
git push --follow-tags
```

push すると GitHub Pages も自動で更新されます。

年の途中で同じ年版のファイルが作り直されることがあります（2026年版は 2026-08-12 に作り直されていました）。
`fetch.py` を同じ年で実行すると、サーバー上の更新日が変わっていたときだけ取り直します。

## 確かめたこと

2026年版 → 2027年版のレポートについて、次の点を確かめています。

- 追加された主標目 120 件は、2027年版の `DateIntroduced` が 2027 の主標目の数と一致する。
- MARC 版（`20261201_marc_full2027.bin`）の主標目 ID 31,218 件は、XML 版の ID と完全に一致する。

## 注意

- ツリーの「位置が変わった」は、その主標目自体が新しい位置に置かれた・ある位置から外れたものです。
  上位の語の移動や名称変更による並び替えに連動して番号だけ変わったものは、`tree_renumbered.tsv` に分けています。
- 削除された主標目の「行き先」は、旧版でその主標目に属していた用語（TermUI）が新版でどこにあるかからの推定です。
- 公式の変更リスト（`MESH_FILES/newterms/` の `meshnewYYYY.txt`、`replaceYYYY.txt`）は1月ごろに公開されます。
  公開されたら答え合わせに使えます。
- 対象は主標目（desc）だけです。副標目（qual）と補助概念（supp）は扱っていません。
