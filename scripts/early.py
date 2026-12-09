#!/usr/bin/env python3
"""古い年版（2002年版〜）の主標目の総数と、追加・削除の件数だけを数える。

    python3 scripts/early.py 2002 2016

NLM のアーカイブから descYYYY.gz（圧縮した XML。1年あたり十数MB）を読み、
主標目の ID（DescriptorUI）の集合だけを取り出して、隣り合う年版どうしで比べる。
追加は新版にだけある ID、削除は旧版にだけある ID（scripts/report.py と同じ判定）。
結果は reports/early/YYYY-to-YYYY.json に、scripts/report.py の summary.json と
同じ形（counts は added と deleted だけ）で書き、scripts/trend.py がグラフに使う。
ファイルはディスクに保存せず、読みながら数える。
"""
import argparse
import gzip
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://nlmpubs.nlm.nih.gov/projects/mesh/"
UA = {"User-Agent": "mesh-diff/1.0 (python urllib)"}


def url_of(year):
    folder = "1999-2010" if year <= 2010 else str(year)
    return f"{BASE}{folder}/xmlmesh/desc{year}.gz"


def edition(year):
    url = url_of(year)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req) as r:
        if r.url != url:
            raise SystemExit(f"見つかりません（{r.url} へリダイレクト）: {url}")
        last_modified = r.headers.get("Last-Modified")
        ids = set()
        for _, el in ET.iterparse(gzip.GzipFile(fileobj=r)):
            if el.tag == "DescriptorRecord":
                ids.add(el.findtext("DescriptorUI"))
                el.clear()
    print(f"{year}: {len(ids)} 件（Last-Modified: {last_modified}）")
    return {"year": year, "file": f"desc{year}.gz", "url": url, "last_modified": last_modified,
            "descriptors": len(ids)}, ids


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("first", type=int)
    ap.add_argument("last", type=int)
    a = ap.parse_args()
    out = ROOT / "reports" / "early"
    out.mkdir(parents=True, exist_ok=True)
    prev = None
    for y in range(a.first, a.last + 1):
        cur = edition(y)
        if prev:
            (o, oi), (n, ni) = prev, cur
            info = {"old": o, "new": n, "counts": {"added": len(ni - oi), "deleted": len(oi - ni)}}
            (out / f"{o['year']}-to-{n['year']}.json").write_text(
                json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        prev = cur


if __name__ == "__main__":
    main()
