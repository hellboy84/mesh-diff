#!/usr/bin/env python3
"""年版ごとの変遷（主標目の総数・追加・削除）を、グラフ（SVG）と TSV にする。

    python3 scripts/trend.py

reports/*/summary.json（scripts/report.py が書く）を集めて、
images/trend.svg（トップページのグラフ）と reports/trend.tsv（その数値）を書く。
追加・削除は、差分の後の年版の年に置く（2017 は 2016年版 → 2017年版の差分）。
"""
import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent

# 3つの量は桁が違うので、1つのグラフに重ねず、同じ年の軸で横に並べる
W, H = 960, 300
PANEL_W = W / 3
PAD_L, PAD_R, PAD_T, PAD_B = 58, 30, 62, 34  # 各グラフの内側の余白（目盛り・タイトル・値の分）


def load():
    total, added, deleted = {}, {}, {}
    for p in sorted(ROOT.glob("reports/*/summary.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        o, n = s["old"], s["new"]
        if n["year"] != o["year"] + 1:  # 隣り合う年版の差分だけを使う
            continue
        total[o["year"]] = o["descriptors"]
        total[n["year"]] = n["descriptors"]
        added[n["year"]] = s["counts"]["added"]
        deleted[n["year"]] = s["counts"]["deleted"]
    return total, added, deleted


def nice_ticks(lo, hi, n=4):
    """lo..hi を覆う、1・2・5 刻みのきりのよい目盛り。"""
    span = max(hi - lo, 1)
    raw = span / n
    mag = 10 ** (len(str(int(raw))) - 1)
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    start = int(lo // step) * step
    ticks = [start]
    while ticks[-1] < hi:
        ticks.append(ticks[-1] + step)
    return ticks


def fmt(v):
    return f"{v:,}"


def panel(i, title, note, data, years, zero):
    x0 = i * PANEL_W + PAD_L
    x1 = (i + 1) * PANEL_W - PAD_R
    y0, y1 = H - PAD_B, PAD_T  # 下端・上端
    vals = list(data.values())
    ticks = nice_ticks(0 if zero else min(vals), max(vals))
    lo, hi = ticks[0], ticks[-1]

    def X(year):
        return x0 + (year - years[0]) / (years[-1] - years[0]) * (x1 - x0)

    def Y(v):
        return y0 - (v - lo) / (hi - lo) * (y0 - y1)

    out = [f'<g aria-label="{escape(title)}">',
           f'<text class="title" x="{x0 - PAD_L + 10:.1f}" y="24">{escape(title)}</text>',
           f'<text class="sub" x="{x0 - PAD_L + 10:.1f}" y="44">{escape(note)}</text>']
    for t in ticks:
        out.append(f'<line class="grid" x1="{x0:.1f}" x2="{x1:.1f}" y1="{Y(t):.1f}" y2="{Y(t):.1f}"/>')
        out.append(f'<text class="axis" x="{x0 - 8:.1f}" y="{Y(t) + 4:.1f}" text-anchor="end">{fmt(t)}</text>')
    for yr in years:
        if yr % 2 == 0:
            out.append(f'<text class="axis" x="{X(yr):.1f}" y="{y0 + 22:.1f}" text-anchor="middle">{yr}</text>')
    pts = sorted(data.items())
    path = " ".join(f"{'M' if k == 0 else 'L'}{X(yr):.1f},{Y(v):.1f}" for k, (yr, v) in enumerate(pts))
    out.append(f'<path class="line" d="{path}"/>')
    for yr, v in pts:
        out.append(f'<circle class="dot" cx="{X(yr):.1f}" cy="{Y(v):.1f}" r="4"><title>{yr}: {fmt(v)}</title></circle>')
    # 値は最初と最後の点だけに付ける。線が来る側・出ていく側と重ならないよう、上か下に置く
    (fy, fv), (ly, lv) = pts[0], pts[-1]
    first_below = pts[1][1] > fv   # 次の点へ線が上がる → 値は下
    last_below = pts[-2][1] > lv   # 前の点から線が下りてくる → 値は下
    out.append(f'<text class="value" x="{X(fy) - 4:.1f}" y="{Y(fv) + (24 if first_below else -12):.1f}" '
               f'text-anchor="start">{fmt(fv)}</text>')
    out.append(f'<text class="value" x="{X(ly) + 4:.1f}" y="{Y(lv) + (24 if last_below else -12):.1f}" '
               f'text-anchor="end">{fmt(lv)}</text>')
    out.append("</g>")
    return out


def svg(total, added, deleted):
    years = list(range(min(total), max(total) + 1))
    first, last = years[0], years[-1]
    desc = (f"MeSH 主標目の総数・追加・削除の変遷（{first}年版〜{last}年版）。"
            f"総数は {fmt(total[first])} から {fmt(total[last])}。")
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
        'aria-labelledby="t d">',
        f'<title id="t">MeSH 主標目の変化の概要</title><desc id="d">{escape(desc)}</desc>',
        "<style>",
        "svg{font-family:system-ui,-apple-system,'Hiragino Sans','Noto Sans JP','Yu Gothic',sans-serif}",
        ".bg{fill:#ffffff}.title{font-size:17px;font-weight:600;fill:#191919}.sub{font-size:13px;fill:#666666}",
        ".axis{font-size:13px;fill:#666666}.value{font-size:14px;font-weight:600;fill:#191919}",
        ".grid{stroke:#e6e6e6;stroke-width:1}",
        ".line{fill:none;stroke:#257de0;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}",
        ".dot{fill:#257de0;stroke:#ffffff;stroke-width:2}",
        "@media (prefers-color-scheme:dark){.bg{fill:#191919}.title,.value{fill:#efefef}.sub,.axis{fill:#9c9c9c}"
        ".grid{stroke:#333333}.line{stroke:#338ced}.dot{fill:#338ced;stroke:#191919}}",
        "</style>",
        f'<rect class="bg" width="{W}" height="{H}"/>',
    ]
    parts += panel(0, "主標目の総数", "各年版の主標目の数", total, years, zero=False)
    parts += panel(1, "追加された主標目", "前の年版からの追加（件）", added, years, zero=True)
    parts += panel(2, "削除された主標目", "前の年版からの削除（件）", deleted, years, zero=True)
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    total, added, deleted = load()
    (ROOT / "images").mkdir(exist_ok=True)
    (ROOT / "images" / "trend.svg").write_text(svg(total, added, deleted), encoding="utf-8")
    lines = ["Year\tDescriptors\tAdded\tDeleted"]
    for yr in sorted(total):
        lines.append(f"{yr}\t{total[yr]}\t{added.get(yr, '')}\t{deleted.get(yr, '')}")
    (ROOT / "reports" / "trend.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
