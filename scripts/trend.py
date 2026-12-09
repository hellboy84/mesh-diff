#!/usr/bin/env python3
"""年版ごとの変遷（主標目の総数・追加・削除）を、グラフ（SVG）と TSV にする。

    python3 scripts/trend.py                  # 1枚に二軸（左：総数、右：追加・削除。どちらも0から）
    python3 scripts/trend.py --layout split   # 2枚並べ（左：総数、右：追加・削除）

reports/*/summary.json（scripts/report.py が書く）と reports/early/*.json（scripts/early.py が書く）を集めて、
images/trend.svg（トップページのグラフ）と reports/trend.tsv（その数値）を書く。
追加・削除は、差分の後の年版の年に置く（2017 は 2016年版 → 2017年版の差分）。
"""
import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent

# 系列ごとの色（明るい画面・暗い画面）と線の形。色は系列に付き、どの配置でも変えない
SERIES = {
    "total": {"name": "総数", "light": "#257de0", "dark": "#338ced", "dash": None},
    "added": {"name": "追加", "light": "#f47230", "dark": "#e76624", "dash": None},
    "deleted": {"name": "削除", "light": "#00b894", "dark": "#00a888", "dash": "6 4"},
}


def load():
    total, added, deleted = {}, {}, {}
    paths = sorted(ROOT.glob("reports/*/summary.json")) + sorted(ROOT.glob("reports/early/*.json"))
    for p in paths:
        s = json.loads(p.read_text(encoding="utf-8"))
        o, n = s["old"], s["new"]
        if n["year"] != o["year"] + 1:  # 隣り合う年版の差分だけを使う
            continue
        total[o["year"]] = o["descriptors"]
        total[n["year"]] = n["descriptors"]
        added[n["year"]] = s["counts"]["added"]
        deleted[n["year"]] = s["counts"]["deleted"]
    return {"total": total, "added": added, "deleted": deleted}


def nice_ticks(lo, hi, n=4):
    """lo..hi を覆う、1・2・5 刻みのきりのよい目盛り。"""
    raw = max(hi - lo, 1) / n
    mag = 10 ** (len(str(int(raw))) - 1)
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    ticks = [int(lo // step) * step]
    while ticks[-1] < hi:
        ticks.append(ticks[-1] + step)
    return ticks


def fmt(v):
    return f"{v:,}"


class Plot:
    """1枚のグラフ（枠・年の軸・左軸・必要なら右軸）。"""

    def __init__(self, x0, x1, y0, y1, years):
        self.x0, self.x1, self.y0, self.y1, self.years = x0, x1, y0, y1, years
        self.out = []

    def X(self, yr):
        return self.x0 + (yr - self.years[0]) / (self.years[-1] - self.years[0]) * (self.x1 - self.x0)

    def scale(self, ticks, hi=None):
        lo, hi = ticks[0], (ticks[-1] if hi is None else hi)
        return lambda v: self.y0 - (v - lo) / (hi - lo) * (self.y0 - self.y1)

    def axis(self, ticks, side="left", grid=True, top=True, hi=None):
        """目盛り。top=False なら一番上の目盛り（数字と線）は描かない。hi で軸の上端を目盛りと別に決められる。"""
        Y = self.scale(ticks, hi)
        for t in (ticks if top else ticks[:-1]):
            if grid:
                self.out.append(f'<line class="grid" x1="{self.x0:.1f}" x2="{self.x1:.1f}" y1="{Y(t):.1f}" y2="{Y(t):.1f}"/>')
            if side == "left":
                self.out.append(f'<text class="axis" x="{self.x0 - 8:.1f}" y="{Y(t) + 4:.1f}" text-anchor="end">{fmt(t)}</text>')
            else:
                self.out.append(f'<text class="axis" x="{self.x1 + 8:.1f}" y="{Y(t) + 4:.1f}" text-anchor="start">{fmt(t)}</text>')
        return Y

    def years_axis(self, every=4):
        for yr in self.years:
            if yr % every == 2:
                self.out.append(f'<text class="axis" x="{self.X(yr):.1f}" y="{self.y0 + 22:.1f}" text-anchor="middle">{yr}</text>')

    def line(self, key, data, Y, label=True):
        s = SERIES[key]
        pts = sorted(data.items())
        d = " ".join(f"{'M' if k == 0 else 'L'}{self.X(yr):.1f},{Y(v):.1f}" for k, (yr, v) in enumerate(pts))
        dash = f' stroke-dasharray="{s["dash"]}"' if s["dash"] else ""
        # 点は打たない（年が多く、点が詰まると線が点線のように見えるため）。数値は reports/trend.tsv にある
        self.out.append(f'<path class="line s-{key}" d="{d}"{dash}/>')
        if label:  # 線の右端に、系列の名前と最後の値を書く
            yr, v = pts[-1]
            self.out.append(f'<line class="key s-{key}" x1="{self.x1 + 8:.1f}" x2="{self.x1 + 22:.1f}" '
                            f'y1="{Y(v):.1f}" y2="{Y(v):.1f}"{dash}/>')
            self.out.append(f'<text class="value" x="{self.x1 + 27:.1f}" y="{Y(v) + 5:.1f}">{s["name"]} {fmt(v)}</text>')


def head(W, H, desc):
    css = [
        "svg{font-family:system-ui,-apple-system,'Hiragino Sans','Noto Sans JP','Yu Gothic',sans-serif}",
        ".bg{fill:#ffffff}.title{font-size:17px;font-weight:600;fill:#191919}.sub{font-size:13px;fill:#666666}",
        ".axis{font-size:13px;fill:#666666}.value{font-size:14px;font-weight:600;fill:#191919}",
        ".grid{stroke:#e6e6e6;stroke-width:1}",
        ".line,.key{fill:none;stroke-width:3;stroke-linejoin:round;stroke-linecap:round}",
            ]
    dark = [".bg{fill:#191919}.title,.value{fill:#efefef}.sub,.axis{fill:#9c9c9c}.grid{stroke:#333333}"]
    for k, s in SERIES.items():
        css.append(f".line.s-{k},.key.s-{k}{{stroke:{s['light']}}}")
        dark.append(f".line.s-{k},.key.s-{k}{{stroke:{s['dark']}}}")
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">',
        f'<title id="t">MeSH 主標目の変化の概要</title><desc id="d">{escape(desc)}</desc>',
        "<style>", *css, "@media (prefers-color-scheme:dark){" + "".join(dark) + "}", "</style>",
        f'<rect class="bg" width="{W}" height="{H}"/>',
    ]


def svg_split(d, years, desc):
    """2枚並べ：左に総数、右に追加・削除（同じ軸）。"""
    W, H = 960, 320
    parts = head(W, H, desc)
    left = Plot(62, 380, H - 36, 74, years)
    t = d["total"]
    left.out += ['<text class="title" x="10" y="26">主標目の総数</text>',
                 f'<text class="sub" x="10" y="48">{years[0]}年版 {fmt(t[years[0]])} → {years[-1]}年版 {fmt(t[years[-1]])}</text>']
    Y = left.axis(nice_ticks(min(t.values()), max(t.values())))
    left.years_axis()
    left.line("total", t, Y, label=False)
    right = Plot(540, 840, H - 36, 74, years)
    right.out += ['<text class="title" x="490" y="26">追加・削除された主標目</text>',
                  '<text class="sub" x="490" y="48">前の年版からの件数</text>']
    Y = right.axis(nice_ticks(0, max(d["added"].values())))
    right.years_axis()
    right.line("added", d["added"], Y)
    right.line("deleted", d["deleted"], Y)
    return "\n".join(parts + left.out + right.out + ["</svg>"]) + "\n"


def svg_dual(d, years, desc):
    """1枚に二軸：左軸に総数、右軸に追加・削除（追加・削除は2年目からなので右に）。"""
    W, H = 960, 360
    parts = head(W, H, desc)
    p = Plot(70, W - 52, H - 36, 74, years)  # 右端は右の目盛りの数字の分だけ空ける
    p.out += ['<text class="title" x="10" y="26">主標目の総数と、前の年版からの追加・削除</text>',
              '<text class="sub" x="10" y="48">左の目盛り：総数（件）　右の目盛り：追加・削除（件）</text>']
    # どちらの軸も0から。目盛り線を左右で共有するため、追加・削除の目盛りの数を総数にそろえる
    left = nice_ticks(0, max(d["total"].values()))
    n = len(left) - 1
    top = max(d["added"].values())
    step = next(s for s in (10, 20, 25, 50, 100, 200, 250, 300, 400, 500, 1000, 2000) if s * n >= top)
    right = [i * step for i in range(n + 1)]
    # 一番上の目盛りは描かず、軸の上端をデータの最大値の少し上まで下げて、上の空きを詰める。
    # 左右で同じ割合にして、目盛り線の位置をそろえる
    f = max(max(d["total"].values()) / left[-2], top / right[-2]) * 1.04
    YL = p.axis(left[:-1], "left", hi=left[-2] * f)
    YR = p.axis(right[:-1], "right", grid=False, hi=right[-2] * f)
    p.years_axis()
    p.line("total", d["total"], YL, label=False)
    p.line("added", d["added"], YR, label=False)
    p.line("deleted", d["deleted"], YR, label=False)
    # 凡例（右軸の目盛りと重ならないよう、タイトルの右に置く）
    x = 560
    for k in ("total", "added", "deleted"):
        s = SERIES[k]
        dash = f' stroke-dasharray="{s["dash"]}"' if s["dash"] else ""
        p.out.append(f'<line class="key s-{k}" x1="{x}" x2="{x + 22}" y1="44" y2="44"{dash}/>')
        p.out.append(f'<text class="value" x="{x + 28}" y="49">{s["name"]}{"（左）" if k == "total" else "（右）"}</text>')
        x += 120
    return "\n".join(parts + p.out + ["</svg>"]) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--layout", choices=["dual", "split"], default="dual")
    ap.add_argument("--svg", default=str(ROOT / "images" / "trend.svg"), help="グラフの出力先")
    a = ap.parse_args()
    d = load()
    years = list(range(min(d["total"]), max(d["total"]) + 1))
    t = d["total"]
    desc = (f"MeSH 主標目の総数・追加・削除の変遷（{years[0]}年版〜{years[-1]}年版）。"
            f"総数は {fmt(t[years[0]])} から {fmt(t[years[-1]])}。")
    out = Path(a.svg)
    out.parent.mkdir(exist_ok=True)
    out.write_text((svg_dual if a.layout == "dual" else svg_split)(d, years, desc), encoding="utf-8")
    lines = ["Year\tDescriptors\tAdded\tDeleted"]
    for yr in years:
        lines.append(f"{yr}\t{t[yr]}\t{d['added'].get(yr, '')}\t{d['deleted'].get(yr, '')}")
    (ROOT / "reports" / "trend.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
