"""Generate the animated profile cards in assets/.

Usage: GITHUB_TOKEN=... python scripts/generate.py
Only the standard library is used, so it runs as-is in GitHub Actions.
"""
import base64
import datetime as dt
import json
import os
import re
import urllib.request
from collections import Counter
from pathlib import Path

LOGIN = "Kaizaki-NZ"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = Path(__file__).resolve().parent / "assets"
OUT = ROOT / "assets"

# Notebook outputs inflate byte counts, so they would drown out the languages actually written.
EXCLUDED_LANGUAGES = {"Jupyter Notebook"}

ACCENT = "#c471ed"
ACCENT_DEEP = "#6a11cb"
ALERT = "#ff6b8b"
BG = "#0d1117"
PANEL = "#131722"
CARD = "#1a1f2c"
EDGE = "#2a3142"
TEXT = "#eef0f6"
MUTED = "#7d8597"
WIDTH = 1000

TIERS = [  # (name, minimum contributions in the last 365 days, colour)
    ("IRON", 0, "#7a7f8c"), ("BRONZE", 20, "#c07a43"), ("SILVER", 50, "#cfd6e0"),
    ("GOLD", 100, "#f0c94d"), ("PLATINUM", 200, "#43c6b6"), ("DIAMOND", 400, "#c471ed"),
    ("MASTER", 700, "#3fb87f"), ("GRANDMASTER", 1000, "#e0506a"), ("LEGEND", 2000, "#fff1b8"),
]


# ---------------------------------------------------------------- data

QUERY = """
query($login:String!){ user(login:$login){
  contributionsCollection{ totalCommitContributions totalPullRequestContributions totalIssueContributions
    contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount weekday } } } }
  repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE,REPOSITORY]){ totalCount }
  repositories(first:100, ownerAffiliations:OWNER, isFork:false){
    nodes{ stargazerCount languages(first:10, orderBy:{field:SIZE,direction:DESC}){ edges{ size node{ name color } } } } }
}}"""


def fetch():
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    if "errors" in payload:
        raise SystemExit(payload["errors"])
    return payload["data"]["user"]


def summarize(user):
    collection = user["contributionsCollection"]
    weeks = collection["contributionCalendar"]["weeks"]
    days = [day for week in weeks for day in week["contributionDays"]]
    counts = [day["contributionCount"] for day in days]

    longest = run = 0
    longest_end = None
    for index, count in enumerate(counts):
        run = run + 1 if count else 0
        if run > longest:
            longest, longest_end = run, index
    current = 0
    index = len(counts) - 1
    if counts and counts[-1] == 0:
        index -= 1  # today is not over yet
    while index >= 0 and counts[index]:
        current += 1
        index -= 1

    active = [i for i, count in enumerate(counts) if count]
    gaps = [b - a for a, b in zip(active, active[1:])]
    weekend_best = max((d["contributionCount"] for d in days if d["weekday"] in (0, 6)), default=0)

    languages = Counter()
    colors = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGUAGES:
                continue
            languages[name] += edge["size"]
            colors[name] = edge["node"]["color"] or MUTED
    total_bytes = sum(languages.values()) or 1

    def span(end_index, length):
        if not length:
            return "NO ACTIVE STREAK"
        start = dt.date.fromisoformat(days[end_index - length + 1]["date"])
        end = dt.date.fromisoformat(days[end_index]["date"])
        return f"{start:%b %d} - {end:%b %d}".upper()

    return {
        "days": days,
        "weeks": weeks,
        "total": collection["contributionCalendar"]["totalContributions"],
        "active_days": len(active),
        "best_day": max(counts, default=0),
        "current_streak": current,
        "current_span": span(index + current, current) if current else "NO ACTIVE STREAK",
        "longest_streak": longest,
        "longest_span": span(longest_end, longest) if longest else "NO STREAK YET",
        "commits": collection["totalCommitContributions"],
        "pulls": collection["totalPullRequestContributions"],
        "issues": collection["totalIssueContributions"],
        "stars": sum(r["stargazerCount"] for r in user["repositories"]["nodes"]),
        "contributed_to": user["repositoriesContributedTo"]["totalCount"],
        "languages": [(n, s / total_bytes * 100, colors[n]) for n, s in languages.most_common(6)],
        "badges": [
            ("FLAWLESS", "7-DAY STREAK", longest >= 7),
            ("ACE", "5+ IN ONE DAY", max(counts, default=0) >= 5),
            ("CLUTCH", "BACK AFTER 30+ DAYS", any(g > 30 for g in gaps)),
            ("GRINDER", "10+ ON A WEEKEND", weekend_best >= 10),
        ],
        "weekly": [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks],
    }


# ---------------------------------------------------------------- drawing helpers

def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def font_face(family, file_name):
    data = base64.b64encode((ASSETS / "fonts" / file_name).read_bytes()).decode()
    return f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{data}) format('woff2');}}"


STYLE = None


def base_style():
    global STYLE
    if STYLE is None:
        STYLE = (
            font_face("Display", "bebas.woff2") + font_face("Label", "rajdhani.woff2") +
            ".t{font-family:'Display',Impact,'Arial Narrow',sans-serif}"
            ".m{font-family:'Label','Segoe UI',Arial,sans-serif;font-weight:700}"
            "@keyframes rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}"
            "@keyframes slide{from{opacity:0;transform:translateX(-28px)}to{opacity:1;transform:none}}"
            "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
            "@keyframes spin{to{transform:rotate(360deg)}}"
            "@keyframes pulse{50%{opacity:.35}}"
            "@keyframes glow{50%{opacity:.25}}"
            "@keyframes draw{from{stroke-dashoffset:var(--len)}to{stroke-dashoffset:0}}"
            "@keyframes scan{from{transform:translateY(-40px)}to{transform:translateY(340px)}}"
            ".r{animation:rise .7s cubic-bezier(.2,.7,.2,1) both}"
            ".s{animation:slide .8s cubic-bezier(.2,.7,.2,1) both}"
            ".g{transform-box:fill-box;transform-origin:left center;animation:grow 1.4s cubic-bezier(.2,.7,.2,1) both}"
            ".spin{transform-box:fill-box;transform-origin:center;animation:spin 16s linear infinite}"
            ".spin-r{transform-box:fill-box;transform-origin:center;animation:spin 24s linear infinite reverse}"
            ".p{animation:pulse 1.6s ease-in-out infinite}"
            ".glow{animation:glow 2.6s ease-in-out infinite}"
            ".draw{stroke-dasharray:var(--len);animation:draw 2.2s ease-out both}"
            ".scan{animation:scan 4s linear infinite}"
            "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        )
    return STYLE


def svg_document(height, body, extra_style="", extra_defs=""):
    background = (
        f'<defs><pattern id="stripes" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="14" stroke="#fff" stroke-opacity="0.025" stroke-width="2"/></pattern>'
        f'<radialGradient id="glowbg" cx="100%" cy="0%" r="75%"><stop offset="0" stop-color="{ACCENT_DEEP}" stop-opacity="0.32"/>'
        f'<stop offset="1" stop-color="{ACCENT_DEEP}" stop-opacity="0"/></radialGradient>{extra_defs}</defs>'
        f'<rect width="{WIDTH}" height="{height}" rx="14" fill="{BG}"/>'
        f'<rect width="{WIDTH}" height="{height}" rx="14" fill="url(#stripes)"/>'
        f'<rect width="{WIDTH}" height="{height}" rx="14" fill="url(#glowbg)"/>'
    )
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}">'
            f'<style>{base_style()}{extra_style}</style>{background}{body}</svg>')


def clipped(x, y, w, h, cut, fill=PANEL, stroke=EDGE, extra=""):
    points = f"{x},{y} {x+w},{y} {x+w},{y+h-cut} {x+w-cut},{y+h} {x},{y+h}"
    return f'<polygon points="{points}" fill="{fill}" stroke="{stroke}" stroke-width="1" {extra}/>'


def text(x, y, content, size, cls="m", fill=TEXT, anchor="start", spacing=0, extra=""):
    spacing_attr = f' letter-spacing="{spacing}"' if spacing else ""
    return (f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"'
            f'{spacing_attr} {extra}>{esc(content)}</text>')


def title(x, y, label, sublabel, size=44):
    return (f'<rect x="{x}" y="{y - size * 0.75}" width="5" height="{size * 0.78}" fill="{ACCENT}"/>'
            + text(x + 16, y, label, size, "t")
            + text(x + 16, y + 22, sublabel, 11, spacing=3, fill=MUTED))


def xampp_icon():
    path = re.search(r'd="([^"]+)"', (ASSETS / "icons" / "xampp_si.svg").read_text()).group(1)
    return ('<svg viewBox="0 0 256 256" xmlns="http://www.w3.org/2000/svg"><rect width="256" height="256" rx="60" fill="#242938"/>'
            f'<g transform="translate(40 40) scale(7.33)"><path fill="#FB7A24" d="{path}"/></g></svg>')


ICON_COUNTER = Counter()


def icon(name, x, y, size):
    ICON_COUNTER[name] += 1
    prefix = f"{name}{ICON_COUNTER[name]}_"
    raw = xampp_icon() if name == "xampp" else (ASSETS / "icons" / f"{name}.svg").read_text()
    raw = re.sub(r'id="([^"]+)"', lambda m: f'id="{prefix}{m.group(1)}"', raw)
    raw = re.sub(r'url\(#([^)]+)\)', lambda m: f'url(#{prefix}{m.group(1)})', raw)
    return re.sub(r'^\s*<svg[^>]*>', f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 256 256" '
                  'fill="none" xmlns="http://www.w3.org/2000/svg">', raw.strip(), count=1)


def delay(seconds):
    return f'style="animation-delay:{seconds:.2f}s"'


def credit_mark(x, y, r=5, color=MUTED):
    return (f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{color}" stroke-width="1.2"/>'
            f'<path d="M{x - r * .48} {y - r * .32} L{x} {y + r * .36} L{x + r * .48} {y - r * .32}" fill="none" '
            f'stroke="{color}" stroke-width="1.2"/>')


# ---------------------------------------------------------------- cards

def hero_card():
    height = 360
    parts = []
    px, py, pw, ph = 40, 30, WIDTH - 80, 300
    split = 600
    parts.append(clipped(px, py, pw, ph, 24))
    # right "agent portrait" zone
    parts.append(f'<clipPath id="zone"><polygon points="{split + 40},{py} {px + pw},{py} {px + pw},{py + ph - 24} '
                 f'{px + pw - 24},{py + ph} {split - 10},{py + ph}"/></clipPath>')
    parts.append(f'<g clip-path="url(#zone)"><rect x="{split - 20}" y="{py}" width="{pw}" height="{ph}" fill="url(#zoneglow)"/>'
                 + "".join(f'<line x1="{split + i * 26}" y1="{py}" x2="{split + i * 26 - 120}" y2="{py + ph}" '
                           f'stroke="{ACCENT}" stroke-opacity="0.05" stroke-width="8"/>' for i in range(16))
                 + f'<rect class="scan" x="{split - 20}" y="{py}" width="{pw}" height="3" fill="{ACCENT}" opacity="0.18"/></g>')
    parts.append(f'<polygon points="{split + 18},{py} {split + 40},{py} {split - 10},{py + ph} {split - 32},{py + ph}" fill="{ACCENT}"/>')
    # hazard stripes
    hx = px + pw - 120
    parts.append(f'<clipPath id="haz"><rect x="{hx}" y="{py + 4}" width="112" height="10"/></clipPath>'
                 f'<g clip-path="url(#haz)" class="p">' + "".join(
                     f'<polygon points="{hx + i * 14},{py + 14} {hx + i * 14 + 8},{py + 4} {hx + i * 14 + 15},{py + 4} '
                     f'{hx + i * 14 + 7},{py + 14}" fill="{ACCENT}"/>' for i in range(9)) + '</g>')

    # emblem
    cx, cy = 800, 165
    parts.append(f'<g class="spin"><circle cx="{cx}" cy="{cy}" r="96" fill="none" stroke="{ACCENT}" stroke-width="2" '
                 f'stroke-dasharray="60 24 8 24" opacity="0.8"/></g>')
    parts.append(f'<g class="spin-r"><circle cx="{cx}" cy="{cy}" r="112" fill="none" stroke="{ACCENT}" stroke-width="1" '
                 f'stroke-dasharray="2 10" opacity="0.5"/></g>')
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        bx, by = cx + sx * 128, cy + sy * 112
        parts.append(f'<path d="M{bx} {by - sy * -0} l{-sx * 18} 0 M{bx} {by} l0 {-sy * 18}" stroke="{MUTED}" stroke-width="1.5"/>')
    parts.append(f'<rect class="glow" x="{cx - 58}" y="{cy - 58}" width="116" height="116" transform="rotate(45 {cx} {cy})" '
                 f'fill="{ACCENT}" opacity="0.5" filter="url(#blur)"/>')
    parts.append(f'<rect x="{cx - 52}" y="{cy - 52}" width="104" height="104" transform="rotate(45 {cx} {cy})" '
                 f'fill="#141826" stroke="{ACCENT}" stroke-width="2"/>')
    parts.append(text(cx, cy + 30, "K", 88, "t", fill=ACCENT, anchor="middle"))
    # lock in button
    parts.append(f'<g class="p">{clipped(cx - 78, 262, 156, 38, 10, fill=ACCENT, stroke=ACCENT)}'
                 + text(cx, 289, "LOCK IN", 26, "t", fill=BG, anchor="middle", spacing=3) + '</g>')

    # identity
    lx = 80
    parts.append(f'<g class="s" {delay(0.1)}><rect x="{lx}" y="68" width="9" height="9" fill="{ACCENT}"/>'
                 + text(lx + 18, 77, f"AGENT // {LOGIN.upper()}", 12, spacing=3, fill=MUTED) + '</g>')
    parts.append(f'<g class="s" {delay(0.25)}>' + text(lx - 4, 182, "KHALIL", 118, "t") + '</g>')
    parts.append(f'<g class="s" {delay(0.4)}>' + text(lx, 236, "KAIZAKI", 58, "t", fill="none",
                                                    extra=f'stroke="{ACCENT}" stroke-width="1.6"') + '</g>')
    parts.append(f'<g class="s" {delay(0.5)}>' + text(lx + 170, 230, "// BUILDS FOR THE WEB", 13, spacing=2, fill=TEXT) + '</g>')
    fields = [("ROLE", "WEB DEVELOPER"), ("CLASS", "INFORMATICS STUDENT"), ("MAIN", "PHP · JAVASCRIPT")]
    fx = lx
    for i, (label, value) in enumerate(fields):
        parts.append(f'<g class="r" {delay(0.6 + i * 0.1)}>' + text(fx, 272, label, 10, spacing=2.5, fill=MUTED)
                     + text(fx, 292, value, 15) + '</g>')
        width = 120 if i == 0 else 170
        if i < 2:
            parts.append(f'<line x1="{fx + width - 14}" y1="262" x2="{fx + width - 14}" y2="296" stroke="{EDGE}"/>')
        fx += width
    parts.append(f'<rect class="g" x="{px}" y="{py + ph - 3}" width="{split - px - 30}" height="3" fill="{ACCENT}"/>')

    defs = (f'<linearGradient id="zoneglow" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{ACCENT_DEEP}" stop-opacity="0.35"/>'
            f'<stop offset="1" stop-color="{BG}" stop-opacity="0.2"/></linearGradient>'
            '<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>')
    return svg_document(height, "".join(parts), extra_defs=defs)


ABILITIES = [
    ("C", "BASIC", "MARKUP WALL", ["Lays down clean, semantic", "HTML that holds every", "page together."],
     "HTML · CSS", "html", 2),
    ("Q", "BASIC", "STYLE FLASH", ["Styles a layout fast with", "utility classes and ready", "components."],
     "TAILWIND · BOOTSTRAP", "tailwind", 2),
    ("E", "SIGNATURE", "SCRIPT SMOKE", ["Brings static pages to", "life with interactive", "JavaScript."],
     "JAVASCRIPT", "js", 1),
    ("X", "ULTIMATE", "DATA PROTOCOL", ["Wires the frontend to a", "PHP backend and a MySQL", "database."],
     "PHP · MYSQL · XAMPP", "php", 0),
]


def abilities_card():
    height = 364
    parts = []
    px, py, pw, ph = 40, 24, WIDTH - 80, 316
    parts.append(clipped(px, py, pw, ph, 22))
    parts.append(f'<g class="s">{title(px + 28, py + 56, "ABILITIES", "LOADOUT // KHALIL")}</g>')
    parts.append(text(px + pw - 28, py + 44, "BUILDER CLASS", 12, spacing=3, fill=ACCENT, anchor="end"))
    gap = 16
    card_w = (pw - 56 - gap * 3) / 4
    for i, (key, kind, name, lines, tech, icon_name, pips) in enumerate(ABILITIES):
        cx = px + 28 + i * (card_w + gap)
        cy = py + 100
        ultimate = kind == "ULTIMATE"
        group = [clipped(cx, cy, card_w, 192, 12, fill=CARD, stroke=ACCENT if ultimate else EDGE)]
        group.append(f'<rect x="{cx}" y="{cy}" width="44" height="3" fill="{ACCENT}"/>')
        key_fill = ACCENT if ultimate else "none"
        group.append(f'<rect x="{cx + 14}" y="{cy + 16}" width="30" height="30" fill="{key_fill}" stroke="{ACCENT}" stroke-width="1.5"/>')
        group.append(text(cx + 29, cy + 39, key, 22, "t", fill=BG if ultimate else TEXT, anchor="middle"))
        group.append(icon(icon_name, cx + card_w - 46, cy + 14, 32))
        group.append(text(cx + 14, cy + 66, kind, 9, spacing=2.5, fill=ACCENT if ultimate else MUTED))
        group.append(text(cx + 14, cy + 88, name, 24, "t"))
        for line_index, line in enumerate(lines):
            group.append(text(cx + 14, cy + 106 + line_index * 15, line, 12.5, fill="#b9bfcc"))
        group.append(text(cx + 14, cy + 151, tech, 10, spacing=1, fill=ACCENT))
        if ultimate:
            for d in range(7):
                dx = cx + 14 + d * 14
                group.append(f'<g class="r" {delay(1.0 + d * 0.15)}><rect x="{dx}" y="{cy + 170}" width="8" height="8" '
                             f'transform="rotate(45 {dx + 4} {cy + 174})" fill="{ACCENT}"/></g>')
            group.append(f'<g class="p">' + text(cx + card_w - 12, cy + 179, "READY", 11, spacing=2, fill=ACCENT, anchor="end") + '</g>')
        else:
            for d in range(2):
                fill = TEXT if d < pips else EDGE
                group.append(f'<rect x="{cx + 14 + d * 18}" y="{cy + 172}" width="13" height="3" fill="{fill}"/>')
        parts.append(f'<g class="r" {delay(0.2 + i * 0.15)}>{"".join(group)}</g>')
    return svg_document(height, "".join(parts))


ARSENAL = [
    ("SIDEARMS", "TOOLING", [("git", "GIT", 400), ("github", "GITHUB", 400), ("vscode", "VS CODE", 200)]),
    ("SMGS", "FRONTEND", [("html", "HTML", 800), ("css", "CSS", 1100), ("js", "JAVASCRIPT", 1600),
                          ("bootstrap", "BOOTSTRAP", 1200), ("tailwind", "TAILWIND", 1400)]),
    ("RIFLES", "BACKEND", [("php", "PHP", 2200), ("mysql", "MYSQL", 2000), ("xampp", "XAMPP", 900)]),
    ("SNIPERS", "DESIGN", [("figma", "FIGMA", 2500)]),
]
KILL_FEED = [("js", "UNDEFINED IS NOT A FUNCTION"), ("css", "DIV NOT CENTERED"),
             ("php", "MISSING SEMICOLON"), ("mysql", "SQL SYNTAX ERROR")]
REPORT = [("CURRENT MISSION", "Building a boarding house management app"),
          ("TRAINING", "Leveling up in PHP & MySQL"), ("COMMS", f"github.com/{LOGIN}")]


def arsenal_card():
    parts = []
    px, py, pw = 40, 24, WIDTH - 80
    inner = px + 28
    gap = 16
    col_w = (pw - 56 - gap * 3) / 4
    item_h, item_gap = 46, 8
    items_top = py + 150
    ph = items_top - py + max(len(c[2]) for c in ARSENAL) * (item_h + item_gap) + 20
    total = sum(cost for _, _, items in ARSENAL for _, _, cost in items)
    parts.append(clipped(px, py, pw, ph, 22))
    parts.append(f'<g class="s">{title(inner, py + 63, "ARSENAL", "TECH STACK // BUY PHASE")}</g>')
    rx = px + pw - 28
    parts.append(f'<g class="r" {delay(0.2)}>' + text(rx, py + 62, f"{total:,}", 40, "t", anchor="end")
                 + f'<g transform="translate({rx - 112} {py + 48}) scale(1.6)">{credit_mark(0, 0)}</g>'
                 + text(rx, py + 86, "CREDITS", 11, spacing=3, fill=MUTED, anchor="end") + '</g>')
    order = 0
    for ci, (heading, sub, items) in enumerate(ARSENAL):
        cx = inner + ci * (col_w + gap)
        parts.append(f'<g class="r" {delay(0.2 + ci * 0.08)}>' + text(cx, py + 128, heading, 28, "t")
                     + text(cx, py + 143, sub, 10, spacing=2.5, fill=ACCENT)
                     + f'<line x1="{cx + 110}" y1="{py + 119}" x2="{cx + col_w}" y2="{py + 119}" stroke="{EDGE}"/></g>')
        for ii, (icon_name, label, cost) in enumerate(items):
            iy = items_top + ii * (item_h + item_gap)
            order += 1
            parts.append(f'<g class="r" {delay(0.35 + order * 0.07)}>' + clipped(cx, iy, col_w, item_h, 8, fill=CARD)
                         + icon(icon_name, cx + 9, iy + 8, 30) + text(cx + 50, iy + 21, label, 14)
                         + credit_mark(cx + 55, iy + 33, 4) + text(cx + 64, iy + 37, f"{cost:,}", 11, fill=MUTED) + '</g>')

    ry = py + ph + 18
    rh = 236
    parts.append(clipped(px, ry, pw, rh, 22))
    parts.append(f'<g class="s" {delay(0.6)}>{title(inner, ry + 56, "COMBAT REPORT", "", size=36)}</g>')
    for i, (label, value) in enumerate(REPORT):
        y = ry + 92 + i * 46
        parts.append(f'<g class="r" {delay(0.8 + i * 0.12)}>' + text(inner, y, label, 10, spacing=2.5, fill=ACCENT)
                     + text(inner, y + 19, value, 16) + '</g>')
    divider = px + pw / 2
    parts.append(f'<line x1="{divider}" y1="{ry + 28}" x2="{divider}" y2="{ry + rh - 28}" stroke="{EDGE}"/>')
    fx = divider + 28
    fw = px + pw - 28 - fx
    for i, (icon_name, victim) in enumerate(KILL_FEED):
        y = ry + 30 + i * 46
        parts.append(f'<g class="s" {delay(1.2 + i * 0.35)}>'
                     f'<rect x="{fx}" y="{y}" width="{fw}" height="36" fill="{CARD}"/><rect x="{fx}" y="{y}" width="3" height="36" fill="{ACCENT}"/>'
                     + text(fx + 14, y + 23, "KAIZAKI", 13, fill=ACCENT) + icon(icon_name, fx + 92, y + 7, 22)
                     + f'<circle cx="{fx + 132}" cy="{y + 18}" r="7" fill="none" stroke="{ALERT}" stroke-width="1.5"/>'
                     f'<circle cx="{fx + 132}" cy="{y + 18}" r="1.8" fill="{ALERT}"/>'
                     + text(fx + 148, y + 23, victim, 13, fill=ALERT) + '</g>')
    return svg_document(int(ry + rh + 24), "".join(parts))


def range_card(stats):
    parts = []
    px, py, pw, ph = 40, 24, WIDTH - 80, 300
    parts.append(clipped(px, py, pw, ph, 22))
    parts.append(f'<g class="s">{title(px + 28, py + 56, "THE RANGE", "SHOOTING TEST // LAST 52 WEEKS")}</g>')
    figures = [("HITS", stats["total"]), ("TARGETS", stats["active_days"]), ("BEST DAY", stats["best_day"])]
    for i, (label, value) in enumerate(figures):
        x = px + pw - 28 - (len(figures) - 1 - i) * 110
        color = ACCENT if label == "BEST DAY" else TEXT
        parts.append(f'<g class="r" {delay(0.2 + i * 0.1)}>' + text(x, py + 54, f"{value:,}", 34, "t", fill=color, anchor="end")
                     + text(x, py + 72, label, 10, spacing=2.5, fill=MUTED, anchor="end") + '</g>')

    weeks = stats["weeks"]
    cell, step = 13, 16
    grid_x = px + (pw - len(weeks) * step) / 2 + 2
    grid_y = py + 116
    last_month = None
    targets = []
    peak = max(stats["best_day"], 1)
    for wi, week in enumerate(weeks):
        for day in week["contributionDays"]:
            x = grid_x + wi * step
            y = grid_y + day["weekday"] * step
            month = day["date"][5:7]
            if day["weekday"] == 0 or wi == 0:
                if month != last_month and wi < len(weeks) - 2:
                    label = dt.date.fromisoformat(day["date"]).strftime("%b").upper()
                    parts.append(text(x, grid_y - 10, label, 10, spacing=1.5, fill=MUTED))
                    last_month = month
            count = day["contributionCount"]
            if count:
                targets.append((x, y, count))
            else:
                parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{CARD}"/>')

    spacing_s, lead = 0.75, 0.8
    cycle = lead + len(targets) * spacing_s + 2.6
    rules = [f"@keyframes tg{{0%{{fill:var(--c)}}2%{{fill:#fff}}6%{{fill:#3a2a46}}94%{{fill:#3a2a46}}100%{{fill:var(--c)}}}}",
             f"@keyframes xh{{0%{{opacity:0;transform:scale(1.8)}}4%{{opacity:1;transform:scale(1)}}94%{{opacity:1}}100%{{opacity:0}}}}",
             f".tg{{animation:tg {cycle:.2f}s linear infinite}}",
             f".xh{{opacity:0;transform-box:fill-box;transform-origin:center;animation:xh {cycle:.2f}s linear infinite}}"]
    start = (grid_x - 40, grid_y + 3 * step + cell / 2)
    frames = [f"0%{{transform:translate({start[0]:.1f}px,{start[1]:.1f}px)}}"]
    for i, (x, y, count) in enumerate(targets):
        hit_at = lead + i * spacing_s
        level = 0.35 + 0.65 * (count / peak)
        parts.append(f'<g><rect class="tg" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" '
                     f'style="--c:rgba(196,113,237,{level:.2f});fill:var(--c);animation-delay:{hit_at:.2f}s"/>'
                     f'<path class="xh" d="M{x + 3} {y + 3} L{x + cell - 3} {y + cell - 3} M{x + cell - 3} {y + 3} L{x + 3} {y + cell - 3}" '
                     f'stroke="#fff" stroke-width="1.8" stroke-linecap="round" {delay(hit_at)}/></g>')
        arrive = hit_at / cycle * 100
        approach = max(arrive - spacing_s / cycle * 100 * 0.7, 0.1)
        if i == 0:
            frames.append(f"{approach:.2f}%{{transform:translate({start[0]:.1f}px,{start[1]:.1f}px)}}")
        frames.append(f"{arrive:.2f}%{{transform:translate({x + cell / 2:.1f}px,{y + cell / 2:.1f}px)}}")
    if targets:
        end_hold = (lead + (len(targets) - 1) * spacing_s + 0.4) / cycle * 100
        lx, ly, _ = targets[-1]
        frames.append(f"{end_hold:.2f}%{{transform:translate({lx + cell / 2:.1f}px,{ly + cell / 2:.1f}px)}}")
    frames.append(f"100%{{transform:translate({start[0]:.1f}px,{start[1]:.1f}px)}}")
    rules.append("@keyframes aim{" + "".join(frames) + "}")
    rules.append(f".aim{{animation:aim {cycle:.2f}s cubic-bezier(.45,0,.2,1) infinite}}")
    parts.append(f'<g class="aim"><g>'
                 f'<circle r="11" fill="none" stroke="{ALERT}" stroke-width="1.6"/>'
                 f'<path d="M-17 0h8M9 0h8M0 -17v8M0 9v8" stroke="{ALERT}" stroke-width="1.6"/>'
                 f'<circle r="1.8" fill="{ALERT}"/></g></g>')

    bar_y = py + ph - 34
    bar_x, bar_w = px + 150, 420
    progress_end = (lead + max(len(targets) - 1, 0) * spacing_s) / cycle * 100
    rules.append(f"@keyframes prog{{0%{{transform:scaleX(0)}}{progress_end:.2f}%{{transform:scaleX(1)}}96%{{transform:scaleX(1)}}100%{{transform:scaleX(0)}}}}")
    rules.append(f".prog{{transform-box:fill-box;transform-origin:left center;animation:prog {cycle:.2f}s linear infinite;animation-delay:{lead:.2f}s;transform:scaleX(0)}}")
    parts.append(text(px + 28, bar_y + 4, "TARGETS CLEARED", 10, spacing=2.5, fill=MUTED))
    parts.append(f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="3" fill="{EDGE}"/>')
    parts.append(f'<rect class="prog" x="{bar_x}" y="{bar_y}" width="{bar_w}" height="3" fill="{ACCENT}"/>')
    parts.append(text(px + pw - 28, bar_y + 6, f"{stats['active_days']} TARGETS · {stats['total']} HITS · EACH SQUARE IS ONE DAY",
                      10, spacing=1.5, fill=MUTED, anchor="end"))
    return svg_document(int(py + ph + 24), "".join(parts), extra_style="".join(rules))


def rank_of(total):
    for index in range(len(TIERS) - 1, -1, -1):
        name, minimum, color = TIERS[index]
        if total >= minimum:
            break
    if index == len(TIERS) - 1:
        return name, "", color, 100, 0, None, index
    upper = TIERS[index + 1][1]
    progress = (total - minimum) / (upper - minimum)
    division = min(int(progress * 3) + 1, 3)
    points = int((progress * 3 - (division - 1)) * 100)
    return name, str(division), color, points, upper - total, TIERS[index + 1][0], index


def emblem(cx, cy, r, color):
    outer = " ".join(f"{cx + r * __import__('math').cos(a):.1f},{cy + r * __import__('math').sin(a):.1f}"
                     for a in [__import__('math').pi / 8 + i * __import__('math').pi / 4 for i in range(8)])
    inner_r = r * 0.55
    gem = f"{cx},{cy - inner_r} {cx + inner_r * .8},{cy} {cx},{cy + inner_r} {cx - inner_r * .8},{cy}"
    return (f'<circle class="glow" cx="{cx}" cy="{cy}" r="{r * 0.9}" fill="{color}" opacity="0.45" filter="url(#blur)"/>'
            f'<polygon points="{outer}" fill="#232838" stroke="{color}" stroke-width="3"/>'
            f'<polygon points="{gem}" fill="{color}" opacity="0.9"/>'
            f'<polygon points="{cx},{cy - inner_r} {cx + inner_r * .8},{cy} {cx},{cy}" fill="#fff" opacity="0.35"/>')


def career_card(stats):
    parts = []
    px, py, pw = 40, 24, WIDTH - 80
    inner = px + 28
    ph = 390
    parts.append(clipped(px, py, pw, ph, 22))
    parts.append(f'<g class="s">{title(inner, py + 56, "CAREER", "MATCH SUMMARY // PUBLIC ACTIVITY")}</g>')
    for i, (name, rule, earned) in enumerate(stats["badges"]):
        bx = inner + 190 + i * 118
        stroke = "#f0c94d" if earned else EDGE
        fill = "#2a2416" if earned else CARD
        color = "#f0c94d" if earned else MUTED
        parts.append(f'<g class="r" {delay(0.2 + i * 0.1)}>' + clipped(bx, py + 22, 108, 40, 8, fill=fill, stroke=stroke)
                     + text(bx + 54, py + 43, name, 17, "t", fill=color, anchor="middle", spacing=1)
                     + text(bx + 54, py + 55, rule, 7.5, fill=color, anchor="middle", spacing=1) + '</g>')
    name, division, color, points, to_next, next_name, tier_index = rank_of(stats["total"])
    parts.append(f'<g class="r" {delay(0.5)}>' + text(px + pw - 80, py + 46, f"{name} {division}".strip(), 26, "t", fill=color, anchor="end")
                 + text(px + pw - 80, py + 60, f"{points} PTS · LAST 365 DAYS", 9, spacing=1.5, fill=MUTED, anchor="end")
                 + emblem(px + pw - 50, py + 44, 20, color) + '</g>')

    tile_y = py + 92
    tile_w = (pw - 56 - 32) / 3
    tiles = [("TOTAL CONTRIBUTIONS", f"{stats['total']:,}", "", "LAST 365 DAYS", False),
             ("CURRENT STREAK", str(stats["current_streak"]), "DAY" if stats["current_streak"] == 1 else "DAYS", stats["current_span"], True),
             ("LONGEST STREAK", str(stats["longest_streak"]), "DAY" if stats["longest_streak"] == 1 else "DAYS", stats["longest_span"], False)]
    for i, (label, value, unit, foot, highlight) in enumerate(tiles):
        tx = inner + i * (tile_w + 16)
        group = [clipped(tx, tile_y, tile_w, 104, 10, fill=CARD, stroke=ACCENT if highlight else EDGE),
                 f'<rect x="{tx}" y="{tile_y}" width="40" height="3" fill="{ACCENT}"/>',
                 text(tx + 18, tile_y + 26, label, 10, spacing=2.5, fill=MUTED),
                 text(tx + 18, tile_y + 72, value, 50, "t", fill=ACCENT if highlight else TEXT)]
        if unit:
            group.append(text(tx + 22 + len(value) * 22, tile_y + 72, unit, 13, spacing=2, fill=MUTED))
        group.append(text(tx + 18, tile_y + 92, foot, 10, spacing=1.5, fill=TEXT))
        if i == 0:
            weekly = stats["weekly"]
            top = max(weekly) or 1
            sx, sw, sh = tx + 130, tile_w - 150, 46
            points_list = " ".join(f"{sx + j * sw / (len(weekly) - 1):.1f},{tile_y + 74 - v / top * sh:.1f}"
                                   for j, v in enumerate(weekly))
            group.append(f'<polyline class="draw" style="--len:900;animation-delay:.6s" points="{points_list}" fill="none" '
                         f'stroke="{ACCENT}" stroke-width="2" stroke-linejoin="round"/>')
        parts.append(f'<g class="r" {delay(0.3 + i * 0.12)}>{"".join(group)}</g>')

    low_y = tile_y + 120
    left_w = (pw - 56 - 16) * 0.48
    parts.append(f'<g class="r" {delay(0.6)}>' + clipped(inner, low_y, left_w, 160, 10, fill=CARD)
                 + text(inner + 18, low_y + 24, "COMBAT STATS", 10, spacing=2.5, fill=ACCENT) + '</g>')
    rows = [("COMMITS", stats["commits"]), ("PULL REQUESTS", stats["pulls"]), ("ISSUES", stats["issues"]),
            ("STARS EARNED", stats["stars"]), ("CONTRIBUTED TO", stats["contributed_to"])]
    for i, (label, value) in enumerate(rows):
        y = low_y + 40 + i * 23
        parts.append(f'<g class="r" {delay(0.7 + i * 0.08)}><rect x="{inner + 14}" y="{y}" width="{left_w - 28}" height="19" '
                     f'fill="#202637"/>' + text(inner + 26, y + 14, label, 12) + text(inner + left_w - 26, y + 15, f"{value:,}", 18, "t", anchor="end") + '</g>')

    lang_x = inner + left_w + 16
    lang_w = pw - 56 - left_w - 16
    parts.append(f'<g class="r" {delay(0.7)}>' + clipped(lang_x, low_y, lang_w, 160, 10, fill=CARD)
                 + text(lang_x + 18, low_y + 24, "LOADOUT // LANGUAGES", 10, spacing=2.5, fill=ACCENT) + '</g>')
    bar_x, bar_w = lang_x + 18, lang_w - 36
    offset = 0
    segments = []
    for lang, share, lang_color in stats["languages"]:
        width = bar_w * share / sum(s for _, s, _ in stats["languages"])
        segments.append(f'<rect x="{bar_x + offset:.1f}" y="{low_y + 38}" width="{max(width - 2, 1):.1f}" height="8" fill="{lang_color}"/>')
        offset += width
    parts.append(f'<g class="g" {delay(0.9)}>{"".join(segments)}</g>')
    for i, (lang, share, lang_color) in enumerate(stats["languages"]):
        col, row = i % 2, i // 2
        lx = bar_x + col * (bar_w / 2 + 6)
        ly = low_y + 76 + row * 26
        parts.append(f'<g class="r" {delay(1.0 + i * 0.08)}><rect x="{lx}" y="{ly - 8}" width="8" height="8" '
                     f'transform="rotate(45 {lx + 4} {ly - 4})" fill="{lang_color}"/>' + text(lx + 16, ly, lang.upper(), 12)
                     + text(lx + bar_w / 2 - 16, ly, f"{share:.1f}%", 11, fill=MUTED, anchor="end") + '</g>')

    # competitive strip
    comp_y = py + ph + 18
    comp_h = 150
    parts.append(clipped(px, comp_y, pw, comp_h, 22))
    parts.append(f'<g class="r" {delay(1.1)}>' + emblem(inner + 70, comp_y + 75, 52, color) + '</g>')
    parts.append(f'<g class="s" {delay(1.2)}>' + text(inner + 150, comp_y + 40, "COMPETITIVE // CURRENT RANK", 10, spacing=2.5, fill=MUTED)
                 + text(inner + 150, comp_y + 82, f"{name} {division}".strip(), 48, "t", fill=color)
                 + text(inner + 150, comp_y + 104, f"{stats['total']:,} CONTRIBUTIONS IN THE LAST 365 DAYS", 12) + '</g>')
    meter_x, meter_w = inner + 520, 340
    parts.append(text(meter_x, comp_y + 46, f"{points} / 100 PTS", 14))
    if next_name:
        parts.append(text(meter_x + meter_w, comp_y + 46, f"{to_next} TO {next_name}", 11, spacing=1.5, fill=MUTED, anchor="end"))
    parts.append(f'<rect x="{meter_x}" y="{comp_y + 56}" width="{meter_w}" height="6" fill="{EDGE}"/>')
    parts.append(f'<rect class="g" {delay(1.3)} x="{meter_x}" y="{comp_y + 56}" width="{meter_w * max(points, 2) / 100:.1f}" height="6" fill="{color}"/>')
    ladder_step = meter_w / (len(TIERS) - 1)
    parts.append(f'<line x1="{meter_x}" y1="{comp_y + 100}" x2="{meter_x + meter_w}" y2="{comp_y + 100}" stroke="{EDGE}"/>')
    for i, (tier_name, _, tier_color) in enumerate(TIERS):
        dx = meter_x + i * ladder_step
        size = 12 if i == tier_index else 7
        stroke = f'stroke="#fff" stroke-width="2"' if i == tier_index else ""
        cls = 'class="p"' if i == tier_index else ""
        parts.append(f'<rect {cls} x="{dx - size / 2}" y="{comp_y + 100 - size / 2}" width="{size}" height="{size}" '
                     f'transform="rotate(45 {dx} {comp_y + 100})" fill="{tier_color}" {stroke} opacity="{1 if i <= tier_index else 0.35}"/>')
    parts.append(text(meter_x, comp_y + 128, TIERS[0][0], 9, spacing=1.5, fill=MUTED))
    parts.append(text(meter_x + meter_w, comp_y + 128, TIERS[-1][0], 9, spacing=1.5, fill=MUTED, anchor="end"))
    defs = '<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="10"/></filter>'
    return svg_document(int(comp_y + comp_h + 24), "".join(parts), extra_defs=defs)


def main():
    stats = summarize(fetch())
    OUT.mkdir(exist_ok=True)
    cards = {
        "hero.svg": hero_card(),
        "abilities.svg": abilities_card(),
        "arsenal.svg": arsenal_card(),
        "range.svg": range_card(stats),
        "career.svg": career_card(stats),
    }
    for file_name, svg in cards.items():
        (OUT / file_name).write_text(svg, encoding="utf-8")
        print(f"wrote assets/{file_name} ({len(svg) // 1024} KB)")


if __name__ == "__main__":
    main()
