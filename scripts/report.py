#!/usr/bin/env python3
"""2つの版の TSV を比べて，人が読むための差分レポートを作る。

    python3 scripts/report.py mesh-2026 data --out reports/2026-to-2027
    python3 scripts/report.py --combined --out reports/2016-to-2024 build/2016 build/2017 … build/2024

OLD と NEW には，TSV のあるフォルダ（例: data, build/2026）か，
git のタグやコミット（例: mesh-2026。その時点の data/ を読む）を指定できる。
出力先には README.md（項目ごとの件数と，一覧ページ・TSV へのリンク）と，詳細の TSV を書き出す。
--combined では，隣り合う2つずつの TSV を --out と同じ階層の YYYY-to-YYYY/ に書き，
年ごとの件数をまとめた1ページ（README.md）を --out に書く。
"""
import argparse
import csv
import io
import json
import os
import re
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


# ---------- 読み込み ----------

def read_text(src, name):
    p = Path(src)
    if not p.is_absolute():
        p = ROOT / src
    if p.is_dir():
        return (p / name).read_text(encoding="utf-8")
    return subprocess.run(["git", "-C", str(ROOT), "show", f"{src}:data/{name}"],
                          check=True, capture_output=True, text=True).stdout


def table(src, name):
    lines = read_text(src, f"{name}.tsv").split("\n")
    return [l.split("\t") for l in lines[1:] if l]


def year_of(src):
    info = json.loads(read_text(src, "source.json"))
    m = re.search(r"(\d{4})", info.get("file") or "")
    return m.group(1) if m else str(src), info


class Edition:
    def __init__(self, src):
        self.year, self.info = year_of(src)
        self.name = {r[0]: r[1] for r in table(src, "descriptors")}
        self.trees = defaultdict(list)
        self.tree2ui = {}
        for tn, ui, _ in table(src, "trees"):
            self.trees[ui].append(tn)
            self.tree2ui[tn] = ui
        self.terms = defaultdict(set)      # UI -> 用語の集合
        self.term_owner = {}               # TermUI -> UI
        for ui, cu, tui, term, *_ in table(src, "terms"):
            self.terms[ui].add(term)
            self.term_owner[tui] = ui
        self.term_ids = defaultdict(set)
        for tui, ui in self.term_owner.items():
            self.term_ids[ui].add(tui)
        self.pref_concept = {r[0]: r[1] for r in table(src, "concepts") if r[2] == "Y"}
        self.scope = {(r[0], r[1]): r[2] for r in table(src, "scopenotes")}
        self.quals = {r[0]: set(filter(None, r[1].split(","))) for r in table(src, "qualifiers")}
        self.related = defaultdict(set)
        for ui, _, rui, _ in table(src, "related"):
            self.related[ui].add(rui)
        self.src = src

    def parent_counts(self, ui):
        """すぐ上の主標目ごとに，その下に置かれている位置の数（トップレベルはカテゴリー記号 [C] など）。"""
        out = defaultdict(int)
        for tn in self.trees.get(ui, []):
            if "." in tn:
                p = tn.rsplit(".", 1)[0]
                out[self.tree2ui.get(p, p)] += 1
            else:
                out[f"[{tn[0]}]"] += 1
        return out

    def parents(self, ui):
        return set(self.parent_counts(ui))

    def n_locations(self, ui):
        return 1 if ui.startswith("[") else len(self.trees.get(ui, []))

    def label(self, ui):
        return ui if ui.startswith("[") else self.name.get(ui, ui)

    def main_scope(self, ui):
        return self.scope.get((ui, self.pref_concept.get(ui)), "")

    def tree_str(self, ui):
        return ", ".join(sorted(self.trees.get(ui, [])))

    def cats(self, *uis):
        """ツリー番号の中分類（A01 など）を重複なしで並べたもの。"""
        return ", ".join(sorted({tn[:3] for u in uis for tn in self.trees.get(u, [])}))


# ---------- 出力 ----------

def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |")
    return "\n".join(out)


def write_tsv(path, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(header)
    w.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")


# ---------- 比較 ----------
# 各項目の TSV を書き出し，(項目名, 件数, TSV のファイル名) を返す。
# 一覧は TSV を table.html で開いて見るので，ここでは表の中身を README.md に載せない。

def compare(old, new, out):
    out.mkdir(parents=True, exist_ok=True)
    O, N = set(old.name), set(new.name)
    added, deleted, common = sorted(N - O), sorted(O - N), sorted(O & N)
    summary = []

    # 追加
    rows = [[u, new.name[u], new.cats(u), new.tree_str(u), new.main_scope(u)] for u in added]
    write_tsv(out / "added.tsv", ["DescriptorUI", "Name", "Categories", "TreeNumbers", "ScopeNote"], rows)
    summary.append(("追加された主標目", len(rows), "added.tsv"))

    # 削除（旧版の用語が新版のどの主標目に移ったかで行き先を推定）
    rows = []
    for u in deleted:
        dest = sorted({new.term_owner[t] for t in old.term_ids[u] if t in new.term_owner})
        where = "; ".join(f"{new.name[d]} ({d})" for d in dest) or "不明（補助概念に移った可能性）"
        rows.append([u, old.name[u], old.cats(u), where, new.cats(*dest),
                     old.tree_str(u), "; ".join(new.tree_str(d) for d in dest)])
    write_tsv(out / "deleted.tsv", ["DescriptorUI", "OldName", "OldCategories", "MovedTo", "MovedToCategories",
                                    "OldTreeNumbers", "MovedToTreeNumbers"], rows)
    summary.append(("削除された主標目", len(rows), "deleted.tsv"))

    # 名称変更
    rows = [[u, old.name[u], new.name[u], new.cats(u), new.tree_str(u)]
            for u in common if old.name[u] != new.name[u]]
    write_tsv(out / "renamed.tsv", ["DescriptorUI", "OldName", "NewName", "Categories", "TreeNumbers"], rows)
    summary.append(("名称が変わった主標目", len(rows), "renamed.tsv"))

    # ツリー：上位の主標目が変わったもの（移動）と，番号だけ変わったもの
    moved, renum = [], []
    for u in common:
        ot, nt = sorted(old.trees[u]), sorted(new.trees[u])
        if ot == nt:
            continue
        op, np_ = old.parents(u), new.parents(u)
        oc, nc = old.parent_counts(u), new.parent_counts(u)
        # すぐ上の主標目が変わった，または，ある上位の下での位置の数が
        # その上位自身の位置の数は変わらないのに増減した → この主標目自体が動いた
        direct = op != np_ or any(
            oc[q] != nc[q] and old.n_locations(q) == new.n_locations(q) for q in op & np_)
        if direct:
            moved.append([u, new.name[u], old.cats(u), new.cats(u),
                          "; ".join(sorted(old.label(p) for p in op)),
                          "; ".join(sorted(new.label(p) for p in np_)),
                          ", ".join(ot), ", ".join(nt)])
        else:
            renum.append([u, new.name[u], old.cats(u), new.cats(u), ", ".join(ot), ", ".join(nt)])
    write_tsv(out / "tree_moved.tsv",
              ["DescriptorUI", "Name", "OldCategories", "NewCategories", "OldParents", "NewParents",
               "OldTreeNumbers", "NewTreeNumbers"], moved)
    write_tsv(out / "tree_renumbered.tsv",
              ["DescriptorUI", "Name", "OldCategories", "NewCategories", "OldTreeNumbers", "NewTreeNumbers"], renum)
    summary.append(("ツリー上の位置が変わった主標目", len(moved), "tree_moved.tsv"))
    summary.append(("ツリー番号だけ変わった主標目", len(renum), "tree_renumbered.tsv"))

    # 同義語（エントリー語）。TSV は1行1語，件数は変わった主標目の数
    rows, n_desc = [], 0
    for u in common:
        a = sorted(new.terms[u] - old.terms[u])
        d = sorted(old.terms[u] - new.terms[u])
        if not (a or d):
            continue
        c = new.cats(u)
        rows += [[u, new.name[u], c, "+", t] for t in a] + [[u, new.name[u], c, "-", t] for t in d]
        n_desc += 1
    write_tsv(out / "terms.tsv", ["DescriptorUI", "Name", "Categories", "Change", "Term"], rows)
    summary.append(("同義語が変わった主標目", n_desc, "terms.tsv"))

    # 主標目の説明（優先概念のスコープノート）
    rows = []
    for u in common:
        o, n = old.main_scope(u), new.main_scope(u)
        if o != n:
            kind = "追加" if not o else "削除" if not n else "変更"
            rows.append([u, new.name[u], new.cats(u), kind, o, n])
    write_tsv(out / "scopenotes.tsv",
              ["DescriptorUI", "Name", "Categories", "Change", "OldScopeNote", "NewScopeNote"], rows)
    summary.append(("説明が変わった主標目", len(rows), "scopenotes.tsv"))

    # 使える副標目
    rows = []
    for u in common:
        a, d = new.quals.get(u, set()) - old.quals.get(u, set()), old.quals.get(u, set()) - new.quals.get(u, set())
        if a or d:
            rows.append([u, new.name[u], new.cats(u), ",".join(sorted(a)), ",".join(sorted(d))])
    write_tsv(out / "qualifiers.tsv", ["DescriptorUI", "Name", "Categories", "Added", "Removed"], rows)
    summary.append(("使える副標目が変わった主標目", len(rows), "qualifiers.tsv"))

    # 関連語
    rows = []
    for u in common:
        a, d = new.related[u] - old.related[u], old.related[u] - new.related[u]
        if a or d:
            rows.append([u, new.name[u], new.cats(u), "; ".join(sorted(new.label(x) for x in a)),
                         "; ".join(sorted(old.label(x) for x in d))])
    write_tsv(out / "related.tsv", ["DescriptorUI", "Name", "Categories", "Added", "Removed"], rows)
    summary.append(("関連語が変わった主標目", len(rows), "related.tsv"))

    # その他の表は行単位の差分だけ出す
    rows = []
    for t in ["concepts", "concept_relations", "entry_combinations", "pharm_actions", "notes", "registry_numbers"]:
        o = {tuple(r) for r in table(old.src, t)}
        n = {tuple(r) for r in table(new.src, t)}
        rows += [[t, "+", *r] for r in sorted(n - o)] + [[t, "-", *r] for r in sorted(o - n)]
    write_tsv(out / "other_changes.tsv", ["Table", "Change", "Columns..."], rows)
    summary.append(("その他の項目の変更（追加・削除された行の数）", len(rows), "other_changes.tsv"))

    # 件数のまとめ（変遷のグラフ scripts/trend.py が読む）
    def ed(e):
        return {"year": int(e.year), "file": e.info.get("file"), "last_modified": e.info.get("last_modified"),
                "descriptors": len(e.name)}
    info = {"old": ed(old), "new": ed(new), "counts": {tsv.removesuffix(".tsv"): n for _, n, tsv in summary}}
    (out / "summary.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


# ---------- まとめのページ ----------

SOURCE_NOTE = ("出典: U.S. National Library of Medicine（NLM）, Medical Subject Headings（MeSH）。"
               "NLM とは無関係に個人が作成した集計レポートです。正式な情報は NLM の MeSH（<https://www.nlm.nih.gov/mesh/>）を参照してください。")


# 行数が多く一覧で見ても読み切れないので，件数と TSV だけにする項目
COUNT_ONLY = {"other_changes.tsv"}


def write_page(old, new, out, summary):
    """2つの版のレポート（README.md）：項目ごとの件数と，一覧ページ・TSV へのリンクだけ。"""
    def item(label, tsv):
        if tsv in COUNT_ONLY:
            return label
        return f"[{label}](../../table.html?src=reports/{out.name}/{tsv})"

    def data(tsv):
        return f'<a href="{tsv}" download>{tsv}</a>'

    lines = [
        f"# MeSH 主標目の変更：{old.year}年版 → {new.year}年版",
        "",
        SOURCE_NOTE,
        "",
        "| | 旧版 | 新版 |",
        "|---|---|---|",
        f"| ファイル | {old.info.get('file')} | {new.info.get('file')} |",
        f"| サーバーの最終更新 | {old.info.get('last_modified')} | {new.info.get('last_modified')} |",
        f"| 主標目の数 | {len(old.name)} | {len(new.name)} |",
        "",
        "## 概要",
        "",
        "項目名をクリックすると，その項目の全件の一覧（並べ替えができます）を開きます。"
        "「データ」は同じ内容の TSV（タブ区切りのテキスト。Excel などで開けます）で，フルのツリー番号も含みます。"
        "「その他の項目の変更」は件数だけを示し，内容は「データ」の TSV で見られます。"
        "一覧の「カテゴリー」は，ツリー番号の中分類（`C10` など）です。記号の意味は[カテゴリー一覧](../../categories.md)を参照してください。",
        "",
        md_table(["項目", "件数", "データ"], [[item(label, tsv), n, data(tsv)] for label, n, tsv in summary]),
        "",
    ]
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")




def write_combined(editions, results, out):
    """いくつもの年版の差分を1ページにまとめる。列は差分後の年版，件数のリンクで TSV をダウンロードする。

    editions: 古い順の Edition，results: 隣り合う2つずつの (TSV のフォルダー, summary)
    """
    out.mkdir(parents=True, exist_ok=True)
    first, last = editions[0].year, editions[-1].year
    cols = list(reversed(results))  # 新しい年版を左に

    def cell(d, n, tsv):
        return str(n) if n == 0 else f'<a href="{os.path.relpath(d / tsv, out)}" download>{n}</a>'

    labels = [label for label, _, _ in results[0][1]]
    rows = [[label] + [cell(d, s[i][1], s[i][2]) for d, s in cols] for i, label in enumerate(labels)]
    lines = [
        f"# MeSH 主標目の変更：{first}年版 → {last}年版（年ごとの件数）",
        "",
        SOURCE_NOTE,
        "",
        "## 概要",
        "",
        f"{first}年版から{last}年版までの，1年ごとの差分の件数です。"
        f"**列の年は差分の後の年版です**（たとえば {int(first) + 1} は {first}年版 → {int(first) + 1}年版の差分）。"
        "件数をクリックすると，その一覧の TSV（タブ区切りのテキスト。Excel などで開けます）をダウンロードできます。"
        "項目の意味はトップページの「差分の見方」を，カテゴリーの記号は[カテゴリー一覧](../../categories.md)を参照してください。",
        "",
        md_table(["項目"] + [new_year for new_year in (e.year for e in reversed(editions[1:]))], rows),
        "",
        "## 使った年版",
        "",
        md_table(["年版", "ファイル", "サーバーの最終更新", "主標目の数"],
                 [[e.year, e.info.get("file"), e.info.get("last_modified"), len(e.name)] for e in reversed(editions)]),
        "",
    ]
    (out / "README.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="+", metavar="SRC",
                    help="比べる版（古い順）。2つなら OLD NEW。3つ以上は --combined と一緒に使う")
    ap.add_argument("--out", required=True, help="出力先のフォルダー")
    ap.add_argument("--combined", action="store_true",
                    help="3つ以上の版を古い順に並べ，隣り合う2つずつの TSV を --out と同じ階層の "
                         "YYYY-to-YYYY/ に書き，年ごとの件数をまとめた1ページを --out に書く")
    a = ap.parse_args()
    out = Path(a.out)
    out = out if out.is_absolute() else ROOT / out
    if not a.combined:
        if len(a.sources) != 2:
            ap.error("2つの版（OLD NEW）を指定してください。3つ以上は --combined を付けます")
        old, new = Edition(a.sources[0]), Edition(a.sources[1])
        summary = compare(old, new, out)
        write_page(old, new, out, summary)
        for k, v, _ in summary:
            print(f"{k}: {v}")
        return
    if len(a.sources) < 3:
        ap.error("--combined には3つ以上の版を指定してください")
    editions, results = [Edition(a.sources[0])], []
    for src in a.sources[1:]:
        old, new = editions[-1], Edition(src)
        d = out.parent / f"{old.year}-to-{new.year}"
        results.append((d, compare(old, new, d)))
        editions.append(new)
        print(f"{old.year} → {new.year}: " + ", ".join(f"{k} {v}" for k, v, _ in results[-1][1]))
    write_combined(editions, results, out)


if __name__ == "__main__":
    main()
