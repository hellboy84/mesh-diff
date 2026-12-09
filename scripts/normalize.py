#!/usr/bin/env python3
"""MeSH 主標目 XML（descYYYY.xml）を，1行1項目の TSV に変換する。

    python3 scripts/normalize.py raw/desc2027.xml data/

各 TSV は1行目が見出し，2行目以降を決まった順に並べてある。
同じ内容なら必ず同じファイルになるので，git diff でそのまま差分が見える。
"""
import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path

# ファイル名 -> 見出し。行は全列の辞書順に並べる
TABLES = {
    "descriptors": ["DescriptorUI", "DescriptorName", "DescriptorClass"],
    "dates": ["DescriptorUI", "DateIntroduced", "LastUpdated"],
    "trees": ["TreeNumber", "DescriptorUI", "DescriptorName"],
    "concepts": ["DescriptorUI", "ConceptUI", "PreferredConceptYN", "ConceptName"],
    "concept_relations": ["DescriptorUI", "RelationName", "Concept1UI", "Concept2UI"],
    "terms": ["DescriptorUI", "ConceptUI", "TermUI", "Term",
              "RecordPreferredTermYN", "ConceptPreferredTermYN", "IsPermutedTermYN", "LexicalTag"],
    "scopenotes": ["DescriptorUI", "ConceptUI", "ScopeNote"],
    "registry_numbers": ["DescriptorUI", "ConceptUI", "Field", "Value"],
    "qualifiers": ["DescriptorUI", "AllowableQualifiers"],
    "related": ["DescriptorUI", "DescriptorName", "RelatedUI", "RelatedName"],
    "entry_combinations": ["DescriptorUI", "QualifierUI", "UseDescriptorUI", "UseQualifierUI"],
    "pharm_actions": ["DescriptorUI", "PharmacologicalActionUI", "PharmacologicalActionName"],
    "notes": ["DescriptorUI", "Field", "Text"],
}
NOTE_FIELDS = ["Annotation", "HistoryNote", "PublicMeSHNote", "ConsiderAlso",
               "NLMClassificationNumber", "OnlineNote"]


def clean(s):
    """改行・タブ・連続した空白を1つの空白にする（TSV を壊さないため）。"""
    return " ".join(s.split()) if s else ""


def ymd(el, name):
    d = el.find(name)
    if d is None:
        return ""
    return "-".join(d.findtext(k) or "" for k in ("Year", "Month", "Day"))


def records(xml_path):
    for _, el in ET.iterparse(xml_path):
        if el.tag == "DescriptorRecord":
            yield el
            el.clear()


def normalize(xml_path):
    """XML を読み，{表の名前: 行のリスト} を返す。"""
    rows = {k: [] for k in TABLES}
    for el in records(xml_path):
        ui = el.findtext("DescriptorUI")
        name = clean(el.findtext("DescriptorName/String"))
        rows["descriptors"].append([ui, name, el.get("DescriptorClass", "")])
        rows["dates"].append([ui, ymd(el, "DateIntroduced"), ymd(el, "LastUpdated")])

        for t in el.findall("TreeNumberList/TreeNumber"):
            rows["trees"].append([t.text, ui, name])

        quals = sorted(q.findtext("Abbreviation") or "" for q in el.findall("AllowableQualifiersList/AllowableQualifier"))
        rows["qualifiers"].append([ui, ",".join(quals)])

        for r in el.findall("SeeRelatedList/SeeRelatedDescriptor/DescriptorReferredTo"):
            rows["related"].append([ui, name, r.findtext("DescriptorUI"), clean(r.findtext("DescriptorName/String"))])

        for ec in el.findall("EntryCombinationList/EntryCombination"):
            rows["entry_combinations"].append([
                ui,
                ec.findtext("ECIN/QualifierReferredTo/QualifierUI") or "",
                ec.findtext("ECOUT/DescriptorReferredTo/DescriptorUI") or "",
                ec.findtext("ECOUT/QualifierReferredTo/QualifierUI") or "",
            ])

        for pa in el.findall("PharmacologicalActionList/PharmacologicalAction/DescriptorReferredTo"):
            rows["pharm_actions"].append([ui, pa.findtext("DescriptorUI"), clean(pa.findtext("DescriptorName/String"))])

        for f in NOTE_FIELDS:
            v = clean(el.findtext(f))
            if v:
                rows["notes"].append([ui, f, v])
        for p in el.findall("PreviousIndexingList/PreviousIndexing"):
            rows["notes"].append([ui, "PreviousIndexing", clean(p.text)])

        for c in el.findall("ConceptList/Concept"):
            cu = c.findtext("ConceptUI")
            rows["concepts"].append([ui, cu, c.get("PreferredConceptYN", ""), clean(c.findtext("ConceptName/String"))])
            # RegistryNumber は 2023年版まで Concept の直下，2024年版から RegistryNumberList の中にある
            for f, path in (("CASN1Name", "CASN1Name"), ("RegistryNumber", "RegistryNumber"),
                            ("RegistryNumber", "RegistryNumberList/RegistryNumber"),
                            ("RelatedRegistryNumber", "RelatedRegistryNumberList/RelatedRegistryNumber")):
                for v in c.findall(path):
                    if clean(v.text):
                        rows["registry_numbers"].append([ui, cu, f, clean(v.text)])
            sn = clean(c.findtext("ScopeNote"))
            if sn:
                rows["scopenotes"].append([ui, cu, sn])
            for rel in c.findall("ConceptRelationList/ConceptRelation"):
                rows["concept_relations"].append([ui, rel.get("RelationName", ""),
                                                  rel.findtext("Concept1UI"), rel.findtext("Concept2UI")])
            for t in c.findall("TermList/Term"):
                rows["terms"].append([ui, cu, t.findtext("TermUI"), clean(t.findtext("String")),
                                      t.get("RecordPreferredTermYN", ""), t.get("ConceptPreferredTermYN", ""),
                                      t.get("IsPermutedTermYN", ""), t.get("LexicalTag", "")])

    # concept_relations は同じ関係が両方の概念に載っているので重複を除く
    rows["concept_relations"] = [list(r) for r in {tuple(r) for r in rows["concept_relations"]}]
    for k in rows:
        rows[k].sort()
    return rows


def write(rows, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for k, header in TABLES.items():
        with open(out / f"{k}.tsv", "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(header) + "\n")
            for r in rows[k]:
                f.write("\t".join(r) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xml")
    ap.add_argument("out_dir")
    a = ap.parse_args()
    rows = normalize(a.xml)
    write(rows, a.out_dir)

    # 取得元の情報（fetch.py が残した meta）と件数を source.json に残す
    xml = Path(a.xml)
    meta_path = xml.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    info = {
        "file": xml.name,
        "url": meta.get("url"),
        "last_modified": meta.get("last_modified"),
        "content_length": meta.get("content_length"),
        "counts": {k: len(v) for k, v in rows.items()},
    }
    (Path(a.out_dir) / "source.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    for k, v in rows.items():
        print(f"{k:20s} {len(v):8d}")


if __name__ == "__main__":
    main()
