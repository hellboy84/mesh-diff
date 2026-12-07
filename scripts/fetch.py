#!/usr/bin/env python3
"""NLM から MeSH 主標目 XML（descYYYY.xml）を raw/ に取得する。

    python3 scripts/fetch.py 2027 2026

サーバー上の Last-Modified とサイズを raw/descYYYY.meta.json に記録し、
前回と同じなら取得しない（--force で取り直す）。
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

BASE = "https://nlmpubs.nlm.nih.gov/projects/mesh/MESH_FILES/xmlmesh/"
RAW = Path(__file__).resolve().parent.parent / "raw"
UA = {"User-Agent": "mesh-diff/1.0 (python urllib)"}


def head(url):
    req = urllib.request.Request(url, method="HEAD", headers=UA)
    with urllib.request.urlopen(req) as r:
        # 存在しないファイルはエラーページへリダイレクトされるので、最終URLで確認する
        if r.url != url:
            raise SystemExit(f"見つかりません（{r.url} へリダイレクト）: {url}")
        return {
            "url": url,
            "last_modified": r.headers.get("Last-Modified"),
            "content_length": int(r.headers.get("Content-Length") or -1),
        }


def download(url, dest, size):
    part = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers=UA)
    done = 0
    with urllib.request.urlopen(req) as r, open(part, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if size > 0:
                print(f"\r  {done / 1e6:7.1f} / {size / 1e6:.1f} MB", end="", file=sys.stderr)
    print(file=sys.stderr)
    if size > 0 and done != size:
        raise SystemExit(f"サイズが一致しません: {done} != {size}")
    part.replace(dest)


def fetch(year, url=None, force=False):
    url = url or f"{BASE}desc{year}.xml"
    dest = RAW / f"desc{year}.xml"
    meta_path = RAW / f"desc{year}.meta.json"
    info = head(url)
    old = json.loads(meta_path.read_text()) if meta_path.exists() else None
    have = dest.exists() and dest.stat().st_size == info["content_length"]

    if have and not force and (old is None or old.get("last_modified") == info["last_modified"]):
        # meta がなくてもサイズが一致すれば、手元のファイルをそのまま使う
        print(f"{year}: 変更なし（Last-Modified: {info['last_modified']}）")
    else:
        print(f"{year}: 取得します（Last-Modified: {info['last_modified']}）")
        RAW.mkdir(exist_ok=True)
        download(url, dest, info["content_length"])
    meta_path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n")
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("years", nargs="+", type=int)
    ap.add_argument("--url", help="URL を直接指定する（年を1つだけ指定したとき。過去年のアーカイブなど）")
    ap.add_argument("--force", action="store_true", help="変更がなくても取り直す")
    a = ap.parse_args()
    if a.url and len(a.years) != 1:
        ap.error("--url は年を1つだけ指定したときに使えます")
    for y in a.years:
        fetch(y, a.url, a.force)


if __name__ == "__main__":
    main()
