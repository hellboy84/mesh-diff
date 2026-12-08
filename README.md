# MeSH Diff

MeSH（Medical Subject Headings）の主標目が、YYYY年版のあいだでどう変わったか
（追加・削除・名称変更・ツリー上の位置・同義語・定義など）を、NLM が配布している XML を集計して作成したレポートです。

## はじめに

- 個人的に行っている非公式の取り組みです。米国国立医学図書館（NLM）とは無関係です。
- レポートはプログラムによって機械的に集計しています。元となる情報は、下の「公式の情報」で確認してください。
- 対象は主標目（Descriptor）だけです。副標目（Qualifier）と補助概念（Supplementary Concept）は含みません。
- NLM の MeSH（XML 版）を TSV に変換・集計したもので、元のデータから形式を変えています。（XMLのままだと見づらいので）

## 年版ごとの差分のレポート(メインコンテンツ)

| 差分のまとめ | 旧版（サーバーの最終更新） | 新版（サーバーの最終更新） |
|---|---|---|
| [2026年版 → 2027年版](reports/2026-to-2027/README.md) | `desc2026.xml`（2026-08-12） | `desc2027.xml`（2026-12-01） |

## 差分の見方

各ページの「概要」に件数をまとめ、その下に項目ごとの一覧を載せています。
一覧の全件と元の値は、各項目の「詳細」の TSV（タブ区切りのテキスト。Excel などで開けます）にあります。

- 一覧の「カテゴリー」は、ツリー番号の中分類（`C10` など）です。**記号の意味は [カテゴリー一覧（日本語の参考訳つき）](categories.md) を見てください**。このカテゴリ一覧はこれはこれでこの分野の人には役立つツールかと思います！ツリー番号そのものは TSV にあります。
- 公開ページ（GitHub Pages）では、表の見出しをクリックすると並べ替えられます（昇順 → 降順 → 元の順）。

| 項目 | 内容 |
|---|---|
| 追加・削除された主標目 | 主標目の ID（DescriptorUI）が新版にだけある・旧版にだけあるもの |
| 削除された主標目の「行き先」 | 旧版でその主標目に属していた用語が、新版でどの主標目にあるかからの推定。行き先のカテゴリーも示す |
| 名称が変わった主標目 | ID は同じで、名称が変わったもの |
| ツリー上の位置が変わった主標目 | その主標目自体が新しい位置に置かれた、またはある位置から外れたもの |
| ツリー番号だけ変わった主標目 | 上位の語の移動や、名称変更による並び替えに連動して、番号や位置の数だけ変わったもの |
| 同義語が変わった主標目 | 用語（エントリー語）が増えた・減ったもの。名称変更で旧名称が同義語に回ったものも含む |
| 定義が変わった主標目 | 優先概念のスコープノートが変わったもの |
| 使える副標目が変わった主標目 | 組み合わせられる副標目（略号：TH = therapy など）が増えた・減ったもの |
| 関連語が変わった主標目 | See Related が増えた・減ったもの |

## 公式の情報

- MeSH（NLM）: <https://www.nlm.nih.gov/mesh/>
- MeSH Browser（主標目の検索）: <https://meshb.nlm.nih.gov/>
- 公式の変更リスト: <https://nlmpubs.nlm.nih.gov/projects/mesh/MESH_FILES/newterms/>
  - `meshnewYYYY.txt`（新しい主標目）、`replaceYYYY.txt`（名称が変わった主標目）
  - 年版が出たあと、しばらくしてから公開されます（2026年版の分は 2026年1月に公開）。
- MeSH のダウンロード: <https://www.nlm.nih.gov/databases/download/mesh.html>

## データの出典と利用条件

- 出典: U.S. National Library of Medicine（NLM）, Medical Subject Headings（MeSH）
- MeSH は NLM が無償で提供しているデータで、NLM の利用条件
  （[National Library of Medicine Terms and Conditions MeSH](https://www.nlm.nih.gov/databases/download/terms_and_conditions_mesh.html)）
  のもとで、利用・再配布できます。条件は次のとおりです。
  - NLM がデータの出典であることを、はっきり分かるように示すこと
  - NLM が推奨・承認しているように見せないこと
  - 再配布する場合は、最新版を保つか、最新のデータではない可能性があることや使っている MeSH の版を、はっきり分かるように示すこと
- このサイトはこの条件に沿って、出典と、非公式であること、使った年版（ファイル名とサーバー上の最終更新日）を示しています。
  ここにある差分のまとめや TSV を再利用する場合も、この NLM の利用条件に従ってください。

## ライセンス

- プログラム（`scripts/`）は [CC0 1.0](LICENSE)（パブリックドメイン）です。自由に使い、改変・再配布できます。
- `data/` と `reports/` は MeSH を変換・集計したもので、CC0 の対象外です。上の NLM の利用条件に従います。

---

## 集計の方法（プログラムとデータ）

ここから下は、集計のしかたや手元で再現したい人向けの説明です。
リポジトリ: <https://github.com/hellboy84/mesh-diff>

NLM の `descYYYY.xml`（1ファイル約300MB）を項目ごとの TSV に分け、年版ごとに git で管理しています。
`data/` は年版ごとにフォルダを分けず、同じファイルを上書きしてコミットし、タグ（`mesh-2026`, `mesh-2027` …）を付けています。
git の履歴そのものが年版ごとの変更記録になるので、たとえば次のようにも比べられます。

```bash
git diff mesh-2026 mesh-2027 -- data/descriptors.tsv
```

### ファイル

| パス | 中身 |
|---|---|
| [scripts/fetch.py](scripts/fetch.py) | NLM から `descYYYY.xml` を `raw/` に取得する（サーバーの更新日を見て、変わっていなければ取らない） |
| [scripts/normalize.py](scripts/normalize.py) | XML → `data/*.tsv` |
| [scripts/report.py](scripts/report.py) | 2つの版の TSV を比べて `reports/` に差分のまとめを作る |
| `data/` | 最新の年版の TSV |
| `reports/` | 年版間の差分のまとめ（README.md と詳細の TSV） |
| `raw/` | 元の XML（git には入れない） |
| [categories.md](categories.md) | ツリーのカテゴリー（中分類まで）の一覧と日本語の参考訳 |
| [LICENSE](LICENSE) | プログラムのライセンス（CC0 1.0） |

スクリプトは Python 3 の標準ライブラリだけで動きます。

### data/ の中身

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

### 新しい年版を取り込む手順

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

この README の「年版ごとの差分」の表に1行足してから、コミットしてタグを付けます。

```bash
git add README.md data reports && git commit -m "MeSH 2028年版" && git tag mesh-2028
```

年の途中で同じ年版のファイルが作り直されることがあります。
`fetch.py` を同じ年で実行すると、サーバー上の更新日が変わっていたときだけ取り直します。
