#!/usr/bin/env python3
"""2つの版の TSV を比べて、人が読むための差分レポートを作る。

    python3 scripts/report.py mesh-2026 data --out reports/2026-to-2027

OLD と NEW には、TSV のあるフォルダ（例: data, build/2026）か、
git のタグやコミット（例: mesh-2026。その時点の data/ を読む）を指定できる。
出力先には README.md（まとめ）と、詳細の TSV を書き出す。
"""
import argparse
import csv
import io
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INLINE_LIMIT = 100  # これ以下の件数の一覧だけをまとめ（README.md）に載せる。多いものは一覧ページ（table.html）へのリンクにする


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
        """すぐ上の主標目ごとに、その下に置かれている位置の数（トップレベルはカテゴリー記号 [C] など）。"""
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

def md_escape(s):
    return str(s).replace("|", "\\|")


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        out.append("| " + " | ".join(md_escape(c) for c in r) + " |")
    return "\n".join(out)


def viewer(out, tsv):
    """詳細の TSV を全件、並べ替え・絞り込みできる一覧ページ（table.html）へのリンク。"""
    return f"../../table.html?src=reports/{out.name}/{tsv}"


def listing(out, tsv, header, rows):
    """件数が少なければ表をそのまま載せ、多ければ一覧ページへのリンクだけにする。"""
    if len(rows) <= INLINE_LIMIT:
        return md_table(header, rows)
    return (f"{len(rows)} 件あり、このページに載せるには多いため、別のページにしています。\n\n"
            f"**[→ 全件の一覧を開く（並べ替え・絞り込みができます）]({viewer(out, tsv)})**")


def write_tsv(path, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(header)
    w.writerows(rows)
    path.write_text(buf.getvalue(), encoding="utf-8")


def short(s, n=120):
    return s if len(s) <= n else s[:n] + "…"


# ---------- 比較 ----------

def compare(old, new, out):
    out.mkdir(parents=True, exist_ok=True)
    O, N = set(old.name), set(new.name)
    added, deleted, common = sorted(N - O), sorted(O - N), sorted(O & N)
    sections, summary = [], []

    # 追加
    rows = [[u, new.name[u], new.cats(u), new.tree_str(u), new.main_scope(u)] for u in added]
    write_tsv(out / "added.tsv", ["DescriptorUI", "Name", "Categories", "TreeNumbers", "ScopeNote"], rows)
    sections.append(("追加された主標目", "added.tsv",
                     listing(out, "added.tsv", ["UI", "名称", "カテゴリー", "定義"], [r[:3] + [short(r[4])] for r in rows])))
    summary.append(("追加された主標目", len(rows), "added"))

    # 削除（旧版の用語が新版のどの主標目に移ったかで行き先を推定）
    rows = []
    for u in deleted:
        dest = sorted({new.term_owner[t] for t in old.term_ids[u] if t in new.term_owner})
        where = "; ".join(f"{new.name[d]} ({d})" for d in dest) or "不明（補助概念に移った可能性）"
        rows.append([u, old.name[u], old.cats(u), where, new.cats(*dest),
                     old.tree_str(u), "; ".join(new.tree_str(d) for d in dest)])
    write_tsv(out / "deleted.tsv", ["DescriptorUI", "OldName", "OldCategories", "MovedTo", "MovedToCategories",
                                    "OldTreeNumbers", "MovedToTreeNumbers"], rows)
    sections.append(("削除された主標目", "deleted.tsv",
                     "行き先は、旧版でその主標目に属していた用語（TermUI）が新版でどの主標目にあるかから推定しています。\n\n"
                     + listing(out, "deleted.tsv", ["UI", "旧名称", "旧カテゴリー", "行き先（推定）", "行き先のカテゴリー"],
                                [r[:5] for r in rows])))
    summary.append(("削除された主標目", len(rows), "deleted"))

    # 名称変更
    rows = [[u, old.name[u], new.name[u], new.cats(u), new.tree_str(u)]
            for u in common if old.name[u] != new.name[u]]
    write_tsv(out / "renamed.tsv", ["DescriptorUI", "OldName", "NewName", "Categories", "TreeNumbers"], rows)
    sections.append(("名称が変わった主標目", "renamed.tsv",
                     listing(out, "renamed.tsv", ["UI", "旧名称", "新名称", "カテゴリー"], [r[:4] for r in rows])))
    summary.append(("名称が変わった主標目", len(rows), "renamed"))

    # ツリー：上位の主標目が変わったもの（移動）と、番号だけ変わったもの
    moved, renum = [], []
    for u in common:
        ot, nt = sorted(old.trees[u]), sorted(new.trees[u])
        if ot == nt:
            continue
        op, np_ = old.parents(u), new.parents(u)
        oc, nc = old.parent_counts(u), new.parent_counts(u)
        # すぐ上の主標目が変わった、または、ある上位の下での位置の数が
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
    sections.append(("ツリー上の位置が変わった主標目", "tree_moved.tsv",
                     "その主標目自体が新しい位置に置かれた、またはある位置から外れたものです。"
                     f"上位の語の移動や名称変更による並び替えに連動して、番号や位置の数だけ変わったもの {len(renum)} 件は "
                     f"[一覧]({viewer(out, 'tree_renumbered.tsv')})（[tree_renumbered.tsv](tree_renumbered.tsv)）にあります。\n\n"
                     + listing(out, "tree_moved.tsv", ["UI", "名称", "旧カテゴリー", "新カテゴリー", "旧の上位", "新の上位"],
                                [r[:6] for r in moved])))
    summary.append(("ツリー上の位置が変わった主標目", len(moved), "tree_moved"))
    summary.append(("ツリー番号だけ変わった主標目", len(renum), "tree_moved"))

    # 同義語（エントリー語）
    rows, md_rows, n_add, n_del = [], [], 0, 0
    for u in common:
        a = sorted(new.terms[u] - old.terms[u])
        d = sorted(old.terms[u] - new.terms[u])
        if not (a or d):
            continue
        c = new.cats(u)
        rows += [[u, new.name[u], c, "+", t] for t in a] + [[u, new.name[u], c, "-", t] for t in d]
        md_rows.append([u, new.name[u], c, "; ".join(a), "; ".join(d)])
        n_add, n_del = n_add + len(a), n_del + len(d)
    write_tsv(out / "terms.tsv", ["DescriptorUI", "Name", "Categories", "Change", "Term"], rows)
    sections.append(("同義語（エントリー語）が変わった主標目", "terms.tsv",
                     f"追加 {n_add} 語、削除 {n_del} 語。名称変更で旧名称が同義語に回ったものも含みます。\n\n"
                     + listing(out, "terms.tsv", ["UI", "名称", "カテゴリー", "追加", "削除"], md_rows)))
    summary.append(("同義語が変わった主標目", len(md_rows), "terms"))

    # 定義（スコープノート）
    rows = []
    for u in common:
        o, n = old.main_scope(u), new.main_scope(u)
        if o != n:
            kind = "追加" if not o else "削除" if not n else "変更"
            rows.append([u, new.name[u], new.cats(u), kind, o, n])
    write_tsv(out / "scopenotes.tsv",
              ["DescriptorUI", "Name", "Categories", "Change", "OldScopeNote", "NewScopeNote"], rows)
    sections.append(("定義（優先概念のスコープノート）が変わった主標目", "scopenotes.tsv",
                     listing(out, "scopenotes.tsv", ["UI", "名称", "カテゴリー", "種類", "新しい定義"],
                              [r[:4] + [short(r[5])] for r in rows])))
    summary.append(("定義が変わった主標目", len(rows), "scopenotes"))

    # 使える副標目
    rows = []
    for u in common:
        a, d = new.quals.get(u, set()) - old.quals.get(u, set()), old.quals.get(u, set()) - new.quals.get(u, set())
        if a or d:
            rows.append([u, new.name[u], new.cats(u), ",".join(sorted(a)), ",".join(sorted(d))])
    write_tsv(out / "qualifiers.tsv", ["DescriptorUI", "Name", "Categories", "Added", "Removed"], rows)
    sections.append(("使える副標目が変わった主標目", "qualifiers.tsv",
                     "副標目は2文字の略号（TH = therapy など）です。\n\n"
                     + listing(out, "qualifiers.tsv", ["UI", "名称", "カテゴリー", "追加", "削除"], rows)))
    summary.append(("使える副標目が変わった主標目", len(rows), "qualifiers"))

    # 関連語
    rows = []
    for u in common:
        a, d = new.related[u] - old.related[u], old.related[u] - new.related[u]
        if a or d:
            rows.append([u, new.name[u], new.cats(u), "; ".join(sorted(new.label(x) for x in a)),
                         "; ".join(sorted(old.label(x) for x in d))])
    write_tsv(out / "related.tsv", ["DescriptorUI", "Name", "Categories", "Added", "Removed"], rows)
    sections.append(("関連語（See Related）が変わった主標目", "related.tsv",
                     listing(out, "related.tsv", ["UI", "名称", "カテゴリー", "追加", "削除"], rows)))
    summary.append(("関連語が変わった主標目", len(rows), "related"))

    # その他の表は行単位の差分だけ出す
    rows = []
    for t in ["concepts", "concept_relations", "entry_combinations", "pharm_actions", "notes", "registry_numbers"]:
        o = {tuple(r) for r in table(old.src, t)}
        n = {tuple(r) for r in table(new.src, t)}
        rows += [[t, "+", *r] for r in sorted(n - o)] + [[t, "-", *r] for r in sorted(o - n)]
    write_tsv(out / "other_changes.tsv", ["Table", "Change", "Columns..."], rows)
    counts = defaultdict(lambda: [0, 0])
    for r in rows:
        counts[r[0]][0 if r[1] == "+" else 1] += 1
    summary.append(("その他の項目の変更（追加・削除された行の数）", len(rows), "other_changes"))
    sections.append(("その他の項目の変更（行数）", "other_changes.tsv",
                     f"表ごとの行数です。行そのものは[一覧]({viewer(out, 'other_changes.tsv')})（TSV）にあります。\n\n"
                     + md_table(["表", "追加行", "削除行"], [[k, *v] for k, v in sorted(counts.items())])))

    # まとめ
    head = [
        f"# MeSH 主標目の変更：{old.year}年版 → {new.year}年版",
        "",
        "出典: U.S. National Library of Medicine（NLM）, Medical Subject Headings（MeSH）。"
        "NLM とは無関係に個人が作成した集計レポートです。正式な情報は NLM の MeSH（<https://www.nlm.nih.gov/mesh/>）を参照してください。",
        "",
        "| | 旧版 | 新版 |",
        "|---|---|---|",
        f"| ファイル | {old.info.get('file')} | {new.info.get('file')} |",
        f"| サーバーの最終更新 | {old.info.get('last_modified')} | {new.info.get('last_modified')} |",
        f"| 主標目の数 | {len(O)} | {len(N)} |",
        "",
        '<a id="summary"></a>',
        "",
        "## 概要",
        "",
        "各一覧の「カテゴリー」は、ツリー番号の中分類（`C10` など）です。詳細は，"
        "[カテゴリー一覧](../../categories.md)を参照して下さい。フルのツリー番号は、各項目の TSV に含めています。"
        "表の見出しをクリックすると並べ替えられます。"
        f"{INLINE_LIMIT} 件を超える一覧は、このページには載せず、全件を並べ替え・絞り込みできる別の一覧ページにしています。",
        "",
        md_table(["項目", "件数"], [[f"[{label}](#{anchor})", n] for label, n, anchor in summary]),
        "",
    ]
    body = []
    for title, tsv, text in sections:
        anchor = tsv.removesuffix(".tsv")
        body += [f'<a id="{anchor}"></a>', "", f"## {title}", "", f"詳細: [{tsv}]({tsv})", "", text, "",
                 "[↑ 概要に戻る](#summary)", ""]
    (out / "README.md").write_text("\n".join(head + body), encoding="utf-8")
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    old, new = Edition(a.old), Edition(a.new)
    out = Path(a.out)
    for k, v, _ in compare(old, new, out if out.is_absolute() else ROOT / out):
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()
