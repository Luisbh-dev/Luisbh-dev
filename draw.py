#!/usr/bin/env python3
"""Draws every card of the Luisbh-dev profile README into img/*.svg.

The GitHub numbers (stats, heatmap, months, latest push, stars) come from the GraphQL API;
.github/workflows/redraw.yml runs this every night. Everything else is the content below.
The fonts (Archivo and JetBrains Mono, SIL Open Font License, see fonts/) are subset and
inlined into each SVG, so GitHub shows the real type.

Run: python draw.py   (needs fonttools + brotli, and GITHUB_TOKEN / GH_TOKEN or a logged-in gh CLI)
"""
import base64
import datetime as dt
import html
import io
import json
import os
import re
import subprocess
import sys
import urllib.request

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

LOGIN = "Luisbh-dev"
ROOT = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(ROOT, "img")

C = {
    "bg": "#0c0e0a", "dot": "#1c2117", "line": "#252b1f", "tile": "#13170f", "tile_line": "#2b3225",
    "text": "#eef3e4", "muted": "#a8b19b", "dim": "#6c7562",
    "lime": "#c8f53c", "green": "#3ddc84", "gold": "#ffd23f", "mint": "#5ee8c5", "ink": "#0c0e0a",
}
HEAT = ["#171c13", "#2a3a17", "#46691a", "#7ba81f", "#c8f53c"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]

FONTS = {"a": "fonts/Archivo.woff2", "j": "fonts/JetBrainsMono.woff2"}
CSS = (
    ".a{font-family:'a',-apple-system,'Segoe UI',Helvetica,Arial,sans-serif}"
    ".j{font-family:'j',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}"
    ".up{animation:up .7s cubic-bezier(.2,.8,.2,1) both}@keyframes up{from{opacity:0;transform:translateY(12px)}}"
    ".pop{transform-box:fill-box;transform-origin:center;animation:pop .5s cubic-bezier(.34,1.56,.64,1) both}"
    "@keyframes pop{from{opacity:0;transform:scale(.35)}}"
    ".stk{transform-box:fill-box;transform-origin:center;animation:stk .6s cubic-bezier(.34,1.56,.64,1) .7s both}"
    "@keyframes stk{from{opacity:0;transform:rotate(-14deg) scale(.6)}}"
    ".grow{transform-box:fill-box;transform-origin:50% 100%;animation:grow .9s cubic-bezier(.2,.8,.2,1) both}"
    "@keyframes grow{from{transform:scaleY(0)}}"
    ".fade{animation:fade .25s ease both}@keyframes fade{from{opacity:0}}"
    ".blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
)


# --------------------------------------------------------------------------- text and fonts
def esc(s):
    return html.escape(str(s), quote=False)


_metrics = {}


def _font_metrics(face, wght):
    key = (face, wght)
    if key not in _metrics:
        f = TTFont(os.path.join(ROOT, FONTS[face]))
        loc = {a.axisTag: (wght if a.axisTag == "wght" else a.defaultValue) for a in f["fvar"].axes}
        f = instancer.instantiateVariableFont(f, loc)
        _metrics[key] = (f.getBestCmap(), f["hmtx"].metrics, f["head"].unitsPerEm)
    return _metrics[key]


def width(s, size, face="a", wght=400, ls=0.0):
    """Advance width of s in px, measured on the embedded font."""
    cmap, hmtx, upm = _font_metrics(face, wght)
    units = sum(hmtx[cmap.get(ord(ch)) or cmap[0x20]][0] for ch in s)
    return units * size / upm + ls * len(s)


def wrap(s, max_w, size, face="a", wght=400):
    lines, cur = [], ""
    for word in s.split():
        cand = f"{cur} {word}".strip()
        if cur and width(cand, size, face, wght) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    return lines + ([cur] if cur else [])


def _font_face(face, text):
    f = TTFont(os.path.join(ROOT, FONTS[face]))
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern"]
    sub = subset.Subsetter(opts)
    sub.populate(text=text)
    sub.subset(f)
    buf = io.BytesIO()
    f.flavor = "woff2"
    f.save(buf)
    data = base64.b64encode(buf.getvalue()).decode()
    return f"@font-face{{font-family:'{face}';src:url(data:font/woff2;base64,{data}) format('woff2');font-weight:100 900}}"


def doc(w, h, label, body, card=True, rx=22):
    """Wrap a body into a standalone SVG with the fonts it uses inlined."""
    text = html.unescape("".join(re.findall(r">([^<>]+)<", body))) + " "
    faces = "".join(_font_face(f, text) for f in FONTS if re.search(rf'class="(?:[^"]* )?{f}(?: [^"]*)?"', body))
    frame = ""
    if card:
        frame = (
            f'<defs><pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">'
            f'<circle cx="2" cy="2" r="1.2" fill="{C["dot"]}"/></pattern></defs>'
            f'<rect width="{w}" height="{h}" rx="{rx}" fill="{C["bg"]}"/>'
            f'<rect width="{w}" height="{h}" rx="{rx}" fill="url(#dots)"/>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="{rx - .5}" fill="none" stroke="{C["line"]}"/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{html.escape(label)}"><title>{esc(label)}</title>'
        f"<style>{faces}{CSS}</style>{frame}{body}</svg>"
    )


def save(name, svg):
    os.makedirs(IMG, exist_ok=True)
    with open(os.path.join(IMG, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    print(f"img/{name:22s} {len(svg.encode()) / 1024:6.1f} KB")


def arrow(x, y, s, color, sw=2.2, diagonal=True):
    """A drawn arrow (the subset fonts have no arrow glyphs). (x, y) is the bottom-left corner."""
    if diagonal:
        d = f"M{x} {y} L{x + s} {y - s} M{x + s * .3:.1f} {y - s} H{x + s} V{y - s * .7:.1f}"
    else:
        m = y - s / 2
        d = f"M{x} {m} H{x + s} M{x + s * .6:.1f} {m - s * .4:.1f} L{x + s} {m} L{x + s * .6:.1f} {m + s * .4:.1f}"
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round"/>'


def star(cx, cy, r, color):
    import math
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * .45
        ang = -math.pi / 2 + i * math.pi / 5
        pts.append(f"{cx + rad * math.cos(ang):.1f},{cy + rad * math.sin(ang):.1f}")
    return f'<polygon points="{" ".join(pts)}" fill="{color}"/>'


def fmt(n):
    return f"{n:,}"


def day_str(d):
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


# --------------------------------------------------------------------------- data
# Projects that live in their own organization rather than under LOGIN.
ORG_REPOS = ["eldmark-game/Eldmark"]
REPO_FIELDS = "name pushedAt stargazerCount isArchived isPrivate licenseInfo{spdxId}"
QUERY = (
    "query($login:String!){user(login:$login){"
    "contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}"
    "repositories(first:50,privacy:PUBLIC,isFork:false,ownerAffiliations:OWNER,orderBy:{field:PUSHED_AT,direction:DESC}){"
    f"nodes{{{REPO_FIELDS}}}}}}}"
    + "".join(f'r{i}:repository(owner:"{o}",name:"{n}"){{{REPO_FIELDS}}}'
              for i, (o, n) in enumerate(s.split("/") for s in ORG_REPOS))
    + "}"
)


def token():
    for var in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(var):
            return os.environ[var]
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sys.exit("No token: set GITHUB_TOKEN or log in with the gh CLI")


def fetch():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token()}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    user = (out.get("data") or {}).get("user")
    if not user:
        sys.exit(f"GraphQL error: {out.get('errors')}")
    for err in out.get("errors", []):  # e.g. an org repo that moved: draw the rest anyway
        print("warning:", err.get("message"))
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for w in cal["weeks"] for d in w["contributionDays"]]
    repos = {f"{LOGIN}/{r['name']}": r for r in user["repositories"]["nodes"]}
    for i, full in enumerate(ORG_REPOS):
        r = out["data"].get(f"r{i}")
        if r and not r["isPrivate"]:
            repos[full] = r
    candidates = [r for full, r in repos.items()
                  if full.lower() != f"{LOGIN}/{LOGIN}".lower() and not r["isArchived"]]
    latest = max(candidates, key=lambda r: r["pushedAt"])["name"] if candidates else None
    return {"total": cal["totalContributions"], "days": days, "repos": repos, "latest": latest}


# --------------------------------------------------------------------------- hero
def hero(data):
    W, H = 1200, 300
    b = []
    b.append(
        f'<g class="up"><rect x="56" y="74" width="124" height="124" rx="30" fill="none" stroke="{C["text"]}" stroke-width="8"/>'
        f'<path d="M88 106 L118 136 L88 166" fill="none" stroke="{C["text"]}" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<rect class="blink" x="124" y="158" width="34" height="11" rx="2" fill="{C["lime"]}"/></g>'
    )
    hello, name = "Hola, I’m", "Luisbh"
    x0, base, size, ls = 214, 132, 68, -2.4
    bx = x0 + width(hello, size, "a", 800, ls) + 18
    bw = width(name, size, "a", 800, ls) + 30
    b.append(f'<text x="{x0}" y="{base}" class="a up" font-size="{size}" font-weight="800" letter-spacing="{ls}" fill="{C["text"]}" style="animation-delay:.1s">{esc(hello)}</text>')
    b.append(f'<rect x="{bx:.1f}" y="74" width="{bw:.1f}" height="78" rx="12" fill="{C["lime"]}" class="up" style="animation-delay:.2s"/>')
    b.append(f'<text x="{bx + 14:.1f}" y="{base}" class="a up" font-size="{size}" font-weight="800" letter-spacing="{ls}" fill="{C["ink"]}" style="animation-delay:.2s">{esc(name)}</text>')
    b.append(f'<text x="{x0 + 2}" y="190" class="a up" font-size="23" fill="{C["muted"]}" style="animation-delay:.3s">I build DevOps tools, AI that does real work, and online worlds.</text>')
    x = x0 + 2
    for i, p in enumerate(["devops tooling", "applied AI", "multiplayer games", "self-hosted"]):
        w = width(p, 14, "j", 500) + 30
        stroke = C["lime"] if i == 0 else C["tile_line"]
        b.append(
            f'<g class="up" style="animation-delay:{.45 + i * .08:.2f}s"><rect x="{x:.1f}" y="222" width="{w:.1f}" height="36" rx="18" fill="{C["tile"]}" stroke="{stroke}"/>'
            f'<text x="{x + 15:.1f}" y="245" class="j" font-size="14" font-weight="500" fill="{C["text"]}">{esc(p)}</text></g>'
        )
        x += w + 12
    if data["latest"]:
        repo = data["latest"]
        sw = max(width(repo, 17, "j", 700), width("LAST PUSH", 11, "j", 700, 1.5)) + 36
        sx = 1150 - sw
        b.append(
            f'<g class="stk"><g transform="rotate(-4 {sx + sw / 2:.1f} 72)">'
            f'<rect x="{sx:.1f}" y="42" width="{sw:.1f}" height="62" rx="10" fill="{C["lime"]}"/>'
            f'<text x="{sx + 18:.1f}" y="65" class="j" font-size="11" font-weight="700" letter-spacing="1.5" fill="#4a5a14">LAST PUSH</text>'
            f'<text x="{sx + 18:.1f}" y="89" class="j" font-size="17" font-weight="700" fill="{C["ink"]}">{esc(repo)}</text></g></g>'
        )
    save("hero.svg", doc(W, H, "Hola, I'm Luisbh. I build DevOps tools, AI that does real work, and online worlds.", "".join(b)))


def button(file, label, accent, filled):
    size, h = 15, 40
    tw_ = width(label, size, "j", 700)
    w = round(tw_ + 22 + 14 + 22 + 10)
    fill, stroke, ink = (accent, accent, C["ink"]) if filled else (C["bg"], C["tile_line"], C["text"])
    body = (
        f'<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="{(h - 1.5) / 2}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
        f'<text x="22" y="25.5" class="j" font-size="{size}" font-weight="700" fill="{ink}">{esc(label)}</text>'
        + arrow(22 + tw_ + 10, 26, 10, ink if filled else accent, 2)
    )
    save(file, doc(w, h, label, body, card=False))


# --------------------------------------------------------------------------- numbers
def monthly(days, today):
    sums = {}
    for d, n in days:
        sums[(d.year, d.month)] = sums.get((d.year, d.month), 0) + n
    out = []
    y, m = today.year, today.month
    for _ in range(12):
        out.append(((y, m), sums.get((y, m), 0)))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


def stats(data, today):
    W, H = 1200, 250
    days = data["days"]
    months = monthly(days, today)
    (by, bm), best_m = max(months, key=lambda x: x[1])
    best_day, best_d = max(days, key=lambda x: (x[1], x[0]))
    streak = run = 0
    for _, n in days:
        run = run + 1 if n > 0 else 0
        streak = max(streak, run)
    tiles = [
        (fmt(data["total"]), ["contributions in", "the last year"]),
        (fmt(best_m), ["in my busiest month,", f"{MONTHS_LONG[bm - 1]} {by}"]),
        (fmt(best_d), ["on my busiest day,", day_str(best_day)]),
        (fmt(streak), ["days in a row,", "my longest streak"]),
    ]
    b = [
        f'<text x="48" y="74" class="a up" font-size="34" font-weight="800" letter-spacing="-1" fill="{C["text"]}">GitHub, by the numbers</text>',
        f'<text x="1152" y="72" text-anchor="end" class="j up" font-size="13" fill="{C["dim"]}">redrawn every night · {day_str(today)}</text>',
    ]
    tw_ = (1104 - 3 * 16) / 4
    for i, (num, lab) in enumerate(tiles):
        x = 48 + i * (tw_ + 16)
        first = i == 0
        fill = C["lime"] if first else C["tile"]
        stroke = C["lime"] if first else C["tile_line"]
        ink = C["ink"] if first else C["text"]
        sub = "#3d4a12" if first else C["muted"]
        b.append(
            f'<g class="up" style="animation-delay:{.15 + i * .1:.2f}s">'
            f'<rect x="{x:.1f}" y="100" width="{tw_:.1f}" height="116" rx="14" fill="{fill}" stroke="{stroke}"/>'
            f'<text x="{x + 20:.1f}" y="160" class="a" font-size="52" font-weight="800" letter-spacing="-2" fill="{ink}">{esc(num)}</text>'
            f'<text x="{x + 21:.1f}" y="185" class="j" font-size="13" fill="{sub}">{esc(lab[0])}</text>'
            f'<text x="{x + 21:.1f}" y="203" class="j" font-size="13" fill="{sub}">{esc(lab[1])}</text></g>'
        )
    save("stats.svg", doc(W, H, f"{data['total']} contributions in the last year; {best_m} in my busiest month; {best_d} on my busiest day; longest streak {streak} days", "".join(b)))


def heatmap(data, today):
    W, H = 1200, 470
    weeks = {}
    for d, n in data["days"]:
        sunday = d - dt.timedelta(days=(d.weekday() + 1) % 7)
        weeks.setdefault(sunday, []).append((d, n))
    cols = sorted(weeks)[-26:]
    cells = [(ci, (d.weekday() + 1) % 7, d, n) for ci, s in enumerate(cols) for d, n in weeks[s]]
    nz = sorted(n for *_, n in cells if n > 0)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]
    top = max((n for *_, n in cells), default=0)
    total = sum(n for *_, n in cells)

    pitch, cell = 38, 33
    x0, y0 = 134, 134
    b = [
        f'<text x="48" y="74" class="a up" font-size="34" font-weight="800" letter-spacing="-1" fill="{C["text"]}">'
        f'<tspan fill="{C["lime"]}">{fmt(total)}</tspan> contributions in the last 26 weeks</text>'
    ]
    last_label = -9
    prev_month = None
    for ci, s in enumerate(cols):
        if s.month != prev_month and ci - last_label >= 3 and ci <= 25:
            b.append(f'<text x="{x0 + ci * pitch:.0f}" y="{y0 - 12}" class="j" font-size="13" fill="{C["dim"]}">{MONTHS[s.month - 1]}</text>')
            last_label = ci
        prev_month = s.month
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        b.append(f'<text x="{x0 - 46}" y="{y0 + r * pitch + 22}" class="j" font-size="13" fill="{C["dim"]}">{lab}</text>')
    for ci, row, d, n in cells:
        x, y = x0 + ci * pitch, y0 + row * pitch
        if n == 0:
            lvl = 0
        else:
            lvl = 1 + sum(n > t for t in q)
        fill = C["gold"] if n and n == top else HEAT[lvl]
        delay = f"{.2 + ci * .025:.3f}s"
        num = ""
        if n:
            ink = C["ink"] if lvl >= 3 or n == top else C["text"]
            fs = 12 if n < 100 else 11
            num = f'<text x="{x + cell / 2:.1f}" y="{y + cell / 2 + 4:.1f}" text-anchor="middle" class="j" font-size="{fs}" font-weight="700" fill="{ink}">{n}</text>'
        b.append(f'<g class="pop" style="animation-delay:{delay}"><rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="7" fill="{fill}"/>{num}</g>')
    yl = y0 + 7 * pitch + 34
    b.append(f'<text x="{x0 - 46}" y="{yl}" class="j" font-size="13" fill="{C["dim"]}">contributions per day · <tspan fill="{C["gold"]}">gold</tspan> is the record</text>')
    lx = 1152 - 5 * 18 - 36
    b.append(f'<text x="{lx - 10}" y="{yl}" text-anchor="end" class="j" font-size="13" fill="{C["dim"]}">less</text>')
    for i, c in enumerate(HEAT):
        b.append(f'<rect x="{lx + i * 18}" y="{yl - 12}" width="14" height="14" rx="3" fill="{c}"/>')
    b.append(f'<text x="1152" y="{yl}" text-anchor="end" class="j" font-size="13" fill="{C["dim"]}">more</text>')
    save("heatmap.svg", doc(W, H, f"{total} contributions in the last 26 weeks, per day", "".join(b)))


def months_chart(data, today):
    W, H = 1200, 430
    months = monthly(data["days"], today)
    vals = [v for _, v in months]
    best = max(vals)
    bi = vals.index(best)
    first = vals[0]
    title = (f'From {fmt(first)} to <tspan fill="{C["lime"]}">{fmt(best)}</tspan> a month'
             if bi > 0 else f'<tspan fill="{C["lime"]}">{fmt(best)}</tspan> in my best month')
    b = [f'<text x="48" y="74" class="a up" font-size="34" font-weight="800" letter-spacing="-1" fill="{C["text"]}">{title}</text>']
    base, hmax = 330, 190
    pitch = 1104 / 12
    bw = 62
    b.append(f'<line x1="48" y1="{base + .5}" x2="1152" y2="{base + .5}" stroke="{C["line"]}"/>')
    for i, ((y, m), v) in enumerate(months):
        cx = 48 + pitch * i + pitch / 2
        h = max(3, round(hmax * v / best)) if best else 3
        is_best = i == bi
        fill = C["lime"] if is_best else ("#3a4826" if i == 11 else "#2a3123")
        b.append(f'<rect class="grow" style="animation-delay:{.2 + i * .05:.2f}s" x="{cx - bw / 2:.1f}" y="{base - h}" width="{bw}" height="{h}" rx="8" fill="{fill}"/>')
        b.append(f'<text class="j fade" style="animation-delay:{.7 + i * .05:.2f}s" x="{cx:.1f}" y="{base - h - 12}" text-anchor="middle" font-size="14" font-weight="700" fill="{C["lime"] if is_best else C["text"]}">{fmt(v)}</text>')
        b.append(f'<text x="{cx:.1f}" y="{base + 28}" text-anchor="middle" class="j" font-size="13" fill="{C["muted"]}">{MONTHS[m - 1]}</text>')
        if i == 11:
            b.append(f'<text x="{cx:.1f}" y="{base + 46}" text-anchor="middle" class="j" font-size="11" fill="{C["dim"]}">so far</text>')
    b.append(f'<text x="48" y="{H - 30}" class="j" font-size="13" fill="{C["dim"]}">contributions per month, last 12 months</text>')
    save("months.svg", doc(W, H, f"Contributions per month: from {first} to {best}", "".join(b)))


# --------------------------------------------------------------------------- terminal
def terminal():
    blocks = [
        ("whoami", [[("luisbh · devops tooling · applied AI · online worlds", C["text"])],
                    [("I build whole products, from the server to the pixels.", C["muted"])]]),
        ("ls ~/shipping", [[("shellmind/", C["green"]), ("   ", C["text"]), ("eldmark/", C["gold"]),
                            ("   ", C["text"]), ("kervyn-easy-training/", C["lime"]),
                            ("   ", C["text"]), ("maxwell/", C["mint"])]]),
        ("cat stack.txt", [[("typescript · python · go · rust · gdscript", C["text"])]]),
        ("cat now.txt", [[("teaching an MMORPG server to forgive your ping", C["text"])]]),
    ]
    fs, cw, lh = 18, 10.8, 30
    rows = sum(1 + len(o) for _, o in blocks) + len(blocks) - 1
    wy, top = 40, 122
    wh = (top - wy) + rows * lh + 26
    W, H = 1200, wy + wh + 40
    b = [
        f'<rect x="48" y="{wy}" width="1104" height="{wh}" rx="14" fill="#10130d" stroke="{C["tile_line"]}"/>',
        f'<line x1="48" y1="{wy + 40}" x2="1152" y2="{wy + 40}" stroke="{C["tile_line"]}"/>',
        f'<circle cx="72" cy="{wy + 20}" r="6" fill="#ff6b5b"/><circle cx="92" cy="{wy + 20}" r="6" fill="#3a4230"/><circle cx="112" cy="{wy + 20}" r="6" fill="{C["lime"]}"/>',
        f'<text x="600" y="{wy + 25}" text-anchor="middle" class="j" font-size="13" fill="{C["dim"]}">luisbh@github: ~</text>',
    ]
    clips = []
    x0, t, y = 76, .5, top
    for bi_, (cmd, outs) in enumerate(blocks):
        n = len(cmd)
        xs = x0 + 2 * cw
        step = .055
        vals = ";".join(f"{j * cw:.1f}" for j in range(n + 1))
        kts = ";".join(f"{j / (n + 1):.4f}" for j in range(n + 1))
        clips.append(
            f'<clipPath id="c{bi_}"><rect x="{xs:.1f}" y="{y - 20}" width="0" height="28">'
            f'<animate attributeName="width" calcMode="discrete" begin="{t:.2f}s" dur="{(n + 1) * step:.3f}s" values="{vals}" keyTimes="{kts}" fill="freeze"/></rect></clipPath>'
        )
        b.append(f'<text x="{x0}" y="{y}" class="j fade" style="animation-delay:{t:.2f}s" font-size="{fs}" font-weight="700" fill="{C["lime"]}">$</text>')
        b.append(f'<text x="{xs:.1f}" y="{y}" class="j" font-size="{fs}" font-weight="700" fill="{C["text"]}" clip-path="url(#c{bi_})">{esc(cmd)}</text>')
        t += (n + 1) * step + .2
        for parts in outs:
            y += lh
            spans = "".join(f'<tspan fill="{c}">{esc(s)}</tspan>' for s, c in parts)
            b.append(f'<text x="{x0}" y="{y}" class="j fade" style="animation-delay:{t:.2f}s" font-size="{fs}" xml:space="preserve">{spans}</text>')
            t += .12
        last_len = sum(len(s) for s, _ in outs[-1])
        y += lh * 2
        t += .25
    cx = x0 + last_len * cw + 4
    b.append(f'<g class="fade" style="animation-delay:{t:.2f}s"><rect class="blink" x="{cx:.1f}" y="{y - 2 * lh - 16}" width="10" height="21" fill="{C["lime"]}"/></g>')
    body = f"<defs>{''.join(clips)}</defs>" + "".join(b)
    save("terminal.svg", doc(W, H, "whoami: luisbh builds whole products, from the server to the pixels. Now: teaching an MMORPG server to forgive your ping", body))


# --------------------------------------------------------------------------- projects
def project(file, data, repo, accent, eyebrow, title, title2, desc, meta, link, tiles, shot, bar):
    W, H = 1200, 560
    b = [f'<text x="48" y="76" class="j up" font-size="13" font-weight="700" letter-spacing="1.5" fill="{accent}">{esc(eyebrow)}</text>']
    t2 = f'<tspan font-size="30" font-weight="700" letter-spacing="-.5" fill="{accent}" dx="14">{esc(title2)}</tspan>' if title2 else ""
    b.append(f'<text x="46" y="140" class="a up" font-size="60" font-weight="800" letter-spacing="-2" fill="{C["text"]}" style="animation-delay:.08s">{esc(title)}{t2}</text>')
    for i, line in enumerate(wrap(desc, 500, 20)):
        b.append(f'<text x="48" y="{186 + i * 29}" class="a up" font-size="20" fill="{C["muted"]}" style="animation-delay:.16s">{esc(line)}</text>')
    b.append(f'<text x="48" y="300" class="j up" font-size="14" fill="{C["dim"]}" style="animation-delay:.22s">{esc(meta)}</text>')
    r = data["repos"].get(repo if "/" in repo else f"{LOGIN}/{repo}")
    if r:
        facts = [fmt(r["stargazerCount"])] if r["stargazerCount"] else []
        if r["licenseInfo"] and r["licenseInfo"]["spdxId"] not in (None, "NOASSERTION"):
            facts.append(r["licenseInfo"]["spdxId"])
        facts.append("pushed " + day_str(dt.date.fromisoformat(r["pushedAt"][:10])))
        icon, tx = (star(55, 327, 7.5, accent), 70) if r["stargazerCount"] else ("", 48)
        b.append(f'<g class="up" style="animation-delay:.26s">{icon}'
                 f'<text x="{tx}" y="332" class="j" font-size="14" fill="{C["muted"]}">{esc("   ·   ".join(facts))}</text></g>')
    lw = width(link, 16, "j", 700)
    b.append(f'<g class="up" style="animation-delay:.3s"><text x="48" y="378" class="j" font-size="16" font-weight="700" fill="{accent}">{esc(link)}</text>{arrow(48 + lw + 8, 379, 11, accent, 2.2)}</g>')

    # screenshot, flat
    with open(os.path.join(IMG, "shots", shot), "rb") as f:
        raw = f.read()
    iw, ih = _jpeg_size(raw)
    fw = 532
    sh = round(fw * ih / iw)
    fx, fy = 620, 44
    fh = sh + 32
    b.append(
        f'<g class="up" style="animation-delay:.2s"><clipPath id="shot"><rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="12"/></clipPath>'
        f'<g clip-path="url(#shot)"><rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" fill="#10130d"/>'
        f'<circle cx="{fx + 18}" cy="{fy + 16}" r="5" fill="#ff6b5b"/><circle cx="{fx + 34}" cy="{fy + 16}" r="5" fill="#3a4230"/><circle cx="{fx + 50}" cy="{fy + 16}" r="5" fill="{accent}"/>'
        f'<text x="{fx + fw / 2}" y="{fy + 20.5}" text-anchor="middle" class="j" font-size="12" fill="{C["dim"]}">{esc(bar)}</text>'
        f'<image href="data:image/jpeg;base64,{base64.b64encode(raw).decode()}" x="{fx}" y="{fy + 32}" width="{fw}" height="{sh}" preserveAspectRatio="xMidYMid slice"/></g>'
        f'<rect x="{fx + .5}" y="{fy + .5}" width="{fw - 1}" height="{fh - 1}" rx="11.5" fill="none" stroke="{C["tile_line"]}"/>'
        f'<line x1="{fx}" y1="{fy + 32}" x2="{fx + fw}" y2="{fy + 32}" stroke="{C["tile_line"]}"/></g>'
    )

    ty = 432
    tw_ = (1104 - 4 * 12) / 5
    for i, (name, sub) in enumerate(tiles):
        x = 48 + i * (tw_ + 12)
        stroke = accent if i == 0 else C["tile_line"]
        b.append(
            f'<g class="up" style="animation-delay:{.35 + i * .07:.2f}s"><rect x="{x:.1f}" y="{ty}" width="{tw_:.1f}" height="80" rx="12" fill="{C["tile"]}" stroke="{stroke}"/>'
            f'<text x="{x + 16:.1f}" y="{ty + 32}" class="j" font-size="15" font-weight="700" fill="{C["text"]}"><tspan fill="{C["dim"]}" font-size="12" font-weight="400">{i + 1:02d}  </tspan>{esc(name)}</text>'
            f'<text x="{x + 16:.1f}" y="{ty + 58}" class="j" font-size="12" fill="{C["muted"]}">{esc(sub)}</text></g>'
        )
    label = f"{title}{' ' + title2 if title2 else ''}: {desc}"
    save(file, doc(W, H, label, "".join(b)))


def _jpeg_size(raw):
    i = 2
    while i < len(raw):
        marker, length = raw[i + 1], int.from_bytes(raw[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(raw[i + 7:i + 9], "big"), int.from_bytes(raw[i + 5:i + 7], "big")
        i += 2 + length
    raise ValueError("not a JPEG")


def experiment(file, accent, eyebrow, title, desc, repo):
    W, H = 600, 210
    b = [
        f'<text x="32" y="50" class="j up" font-size="12" font-weight="700" letter-spacing="1.3" fill="{accent}">{esc(eyebrow)}</text>',
        arrow(548, 54, 16, accent, 2.4),
        f'<text x="30" y="94" class="a up" font-size="30" font-weight="800" letter-spacing="-1" fill="{C["text"]}" style="animation-delay:.08s">{esc(title)}</text>',
    ]
    for i, line in enumerate(wrap(desc, 530, 17)[:2]):
        b.append(f'<text x="32" y="{128 + i * 24}" class="a up" font-size="17" fill="{C["muted"]}" style="animation-delay:.16s">{esc(line)}</text>')
    b.append(f'<text x="32" y="184" class="j" font-size="13" fill="{C["dim"]}">{esc(LOGIN + "/" + repo)}</text>')
    save(file, doc(W, H, f"{title}: {desc}", "".join(b), rx=18))


# --------------------------------------------------------------------------- main
def main():
    data = fetch()
    today = max(d for d, _ in data["days"])
    hero(data)
    button("btn-shellmind.svg", "shellmind.app", C["lime"], True)
    button("btn-eldmark.svg", "Eldmark", C["gold"], False)
    button("btn-kervyn.svg", "Kervyn on Hugging Face", C["lime"], False)
    stats(data, today)
    heatmap(data, today)
    months_chart(data, today)
    terminal()
    project(
        "shellmind.svg", data, "shellmind", C["green"], "FLAGSHIP · DESKTOP + WEB", "ShellMind", "",
        "The self-hosted workspace for sysadmins and DevOps: SSH terminals, files, fleet health "
        "and an AI assistant that works from real evidence.",
        "windows · macos · linux · or your own server",
        "shellmind.app",
        [("SSH", "terminals, split panes"), ("Files", "over SSH, FTP and S3"), ("Fleet", "health of every box"),
         ("RDP", "Windows desktops"), ("AI", "diagnoses from evidence")],
        "shellmind.jpg", "ShellMind · web-02",
    )
    project(
        "eldmark.svg", data, "eldmark-game/Eldmark", C["gold"], "OPEN SOURCE · GODOT 4 · PRE-ALPHA", "Eldmark", "",
        "An open-source 3D medieval-fantasy MMORPG: three realms at war over forts and castles, "
        "with action combat and no target lock.",
        "gdscript · go · postgresql",
        "eldmark-game.github.io",
        [("Realms", "three of them, at war"), ("Combat", "aim, block and dodge"), ("Netcode", "prediction, lag comp"),
         ("Servers", "authoritative zones"), ("Forts", "capture and hold")],
        "eldmark.jpg", "Eldmark · Vado Gris",
    )
    project(
        "kervyn.svg", data, "kervyn-easy-training", C["lime"], "DESKTOP APP · WINDOWS · MACOS · LINUX", "Kervyn", "Easy Training",
        "Fine-tune Hugging Face models on your own data without writing code: on your GPU, "
        "your server, or a GPU rented by the hour.",
        "tauri · rust · python · typescript",
        "huggingface.co/Kervyn-AI",
        [("Model", "Kervyn or any on HF"), ("Data", "files, datasets, repos"), ("Training", "LoRA, QLoRA or full"),
         ("Where", "local, server, rented"), ("Review", "loss and evaluation")],
        "kervyn.jpg", "Kervyn Easy Training",
    )
    project(
        "maxwell.svg", data, "maxwell-godot", C["mint"], "GODOT ADDON · EARLY RELEASE", "Maxwell", "",
        "An AI agent docked in the Godot editor: ask in plain language and it edits your scripts, "
        "builds scenes and runs the game for you to try.",
        "gdscript · minimax m4 · deepseek · no dependencies",
        "Luisbh-dev/maxwell-godot",
        [("Scripts", "reads, edits, checks"), ("Scenes", "nodes, signals, undo"), ("Run", "plays and reads errors"),
         ("Sight", "looks at the render"), ("Control", "allow or reject edits")],
        "maxwell.jpg", "Maxwell · Godot 4.7",
    )
    experiment("x-whiteboard.svg", C["lime"], "EDTECH · TYPESCRIPT", "Whiteboard Teacher AI",
               "An infinite whiteboard for math and physics, with a Gemini tutor that guides you step by step.",
               "whiteboard-teacher-ai")
    experiment("x-teacher3d.svg", C["green"], "EDTECH · THREE.JS", "3D AI Teacher",
               "A voice-first 3D avatar that teaches any subject, in any language, right in the browser.",
               "3d-teacher-ia")
    experiment("x-seo.svg", C["gold"], "CHROME EXTENSION", "SEO & Tech Analyzer",
               "SEO score, tech stack, CDNs and analytics of any website you open.",
               "seo-and-tech-extension")
    experiment("x-mmorpg.svg", C["green"], "GAME · THREE.JS + SOCKET.IO", "MMORPG in the browser",
               "Three factions, cities you can walk into, world bosses and an authoritative server.",
               "mmorpg-three.js")


if __name__ == "__main__":
    main()
