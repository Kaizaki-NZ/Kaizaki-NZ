"""Generate the animated profile cards in assets/.

Usage: GITHUB_TOKEN=... python scripts/generate.py
Only the standard library is used, so it runs as-is in GitHub Actions.
"""
import base64
import datetime as dt
import hashlib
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
RAW_BASE = f"https://raw.githubusercontent.com/{LOGIN}/{LOGIN}/main/assets"

# Notebook outputs inflate byte counts, so they would drown out the languages actually written.
EXCLUDED_LANGUAGES = {"Jupyter Notebook"}

ACCENT = "#ff4d5e"
ACCENT_DEEP = "#b3263a"
ALERT = "#ff4d5e"
TEAL = "#3fe0b0"
BG = "#0f1620"
PANEL = "#131b26"
CARD = "#18212e"
EDGE = "#283445"
TEXT = "#ece8e1"
MUTED = "#7f8a99"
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
  repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC){
    totalCount nodes{ stargazerCount languages(first:10, orderBy:{field:SIZE,direction:DESC}){ edges{ size node{ name color } } } } }
  pinnedItems(first:6, types:REPOSITORY){ nodes{ ... on Repository{ name description primaryLanguage{ name } } } }
  recent: repositories(first:8, ownerAffiliations:OWNER, privacy:PUBLIC, orderBy:{field:PUSHED_AT, direction:DESC}){
    nodes{ name description primaryLanguage{ name } } }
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
        return (f"{start:%b %d}" if start == end else f"{start:%b %d} - {end:%b %d}").upper()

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
        "repos": user["repositories"]["totalCount"],
        "languages": [(n, s / total_bytes * 100, colors[n]) for n, s in languages.most_common(6)],
        "badges": [
            ("FLAWLESS", "7-DAY STREAK", longest >= 7),
            ("ACE", "5+ IN ONE DAY", max(counts, default=0) >= 5),
            ("CLUTCH", "BACK AFTER 30+ DAYS", any(g > 30 for g in gaps)),
            ("GRINDER", "10+ ON A WEEKEND", weekend_best >= 10),
        ],
        "weekly": [sum(d["contributionCount"] for d in w["contributionDays"]) for w in weeks],
        **match_history(user),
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


def svg_document(height, body, extra_style="", extra_defs="", width=WIDTH, plain=True):
    background = (
        f'<defs><pattern id="stripes" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        f'<line x1="0" y1="0" x2="0" y2="14" stroke="#fff" stroke-opacity="0.025" stroke-width="2"/></pattern>'
        f'<radialGradient id="glowbg" cx="100%" cy="0%" r="75%"><stop offset="0" stop-color="{ACCENT_DEEP}" stop-opacity="0.32"/>'
        f'<stop offset="1" stop-color="{ACCENT_DEEP}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="gunfill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f1f3f6"/>'
        f'<stop offset=".55" stop-color="#b8c0cc"/><stop offset="1" stop-color="#6f7887"/></linearGradient>{extra_defs}</defs>'
    )
    if not plain:
        background += (f'<rect width="{width}" height="{height}" rx="14" fill="{BG}"/>'
                       f'<rect width="{width}" height="{height}" rx="14" fill="url(#stripes)"/>'
                       f'<rect width="{width}" height="{height}" rx="14" fill="url(#glowbg)"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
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


# Original weapon silhouettes, drawn on a 120 x 36 grid (muzzle at the right edge).
GUN_SHAPES = {
    "pistol": [
        "M4 8h62l4 3v7H4z", "M70 12h8v4h-8z", "M18 18h16l-4 16H16z", "M34 18c0 6 4 8 10 8v-3c-4 0-6-2-6-5z",
    ],
    "smg": [
        "M0 10h4v10H0z", "M4 12h16v3H4z", "M4 18h16v2H4z", "M20 8h50l4 3v9H20z", "M74 12h24v5H74z", "M98 13h10v3H98z",
        "M44 20h8l2 15h-8z", "M28 20h8l-3 12h-8z", "M30 4h22v4H30z",
    ],
    "rifle": [
        "M0 11l22-3 4 4v10L4 26 0 24z", "M24 8h50v12H24z", "M74 10h28v8H74z", "M102 12h18v3h-18z", "M54 20h10l5 14-9 1z",
        "M34 20h8l-4 12-8-1z", "M38 3h20v5H38z", "M80 18h14v3H80z",
    ],
    "sniper": [
        "M0 12l20-3 4 3v10L4 26 0 24z", "M22 10h40v11H22z", "M62 13h58v3H62z", "M30 2h34v6H30z", "M26 3h4v4h-4z",
        "M64 3h4v4h-4z", "M42 21h8l2 9h-8z", "M30 21h7l-3 10h-7z", "M84 16l-6 18M88 16l6 18",
    ],
    "shotgun": [
        "M0 12l24-4 4 4v10L4 26 0 24z", "M28 8h44v12H28z", "M72 9h44v5H72z", "M74 15h30v5H74z", "M38 20h8l-4 12-8-1z",
        "M44 3h12v5H44z",
    ],
}


WEAPON_IMAGES = ASSETS / "weapons"


def weapon_vector(path, kind, x, y, width, extra):
    """Inline a single-colour SVG silhouette and paint it with the silver gradient."""
    raw = path.read_text(encoding="utf-8")
    view_box = re.search(r'viewBox="([^"]+)"', raw).group(1)
    body = re.search(r"<svg[^>]*>(.*)</svg>", raw, re.S).group(1)
    body = re.sub(r"<metadata.*?</metadata>", "", body, flags=re.S)
    body = re.sub(r"<sodipodi:[^>]*/>", "", body)
    body = re.sub(r'style="[^"]*"', 'fill="url(#gunfill)"', body)
    body = re.sub(r'\s(?:inkscape|sodipodi):[\w-]+="[^"]*"', "", body)
    body = re.sub(r'id="([^"]+)"', lambda m: f'id="{kind}_{m.group(1)}"', body)
    body = re.sub(r"url\(#(?!gunfill)([^)]+)\)", lambda m: f"url(#{kind}_{m.group(1)})", body)
    _, _, vb_w, vb_h = (float(v) for v in view_box.split())
    height = width * vb_h / vb_w
    return (f'<g {extra}><svg x="{x:.1f}" y="{y - height * 0.3:.1f}" width="{width:.1f}" height="{height:.1f}" '
            f'viewBox="{view_box}" preserveAspectRatio="xMaxYMid meet">{body}</svg></g>')


def gun(kind, x, y, width, extra=""):
    """Draw a weapon: a picture from scripts/assets/weapons/<kind>.png if one is there, else the silhouette."""
    vector = WEAPON_IMAGES / f"{kind}.svg"
    if vector.exists():
        return weapon_vector(vector, kind, x, y, width, extra)
    picture = WEAPON_IMAGES / f"{kind}.png"
    if picture.exists():
        data = base64.b64encode(picture.read_bytes()).decode()
        height = width * 0.36
        return (f'<g {extra}><image x="{x:.1f}" y="{y - height * 0.2:.1f}" width="{width:.1f}" height="{height * 1.4:.1f}" '
                f'preserveAspectRatio="xMaxYMid meet" href="data:image/png;base64,{data}"/></g>')
    scale = width / 120
    shapes = "".join(f'<path d="{d}"/>' if not d.startswith("M84") else
                     f'<path d="{d}" fill="none" stroke="url(#gunfill)" stroke-width="3"/>' for d in GUN_SHAPES[kind])
    return (f'<g transform="translate({x:.1f} {y:.1f}) scale({scale:.3f})" fill="url(#gunfill)" {extra}>{shapes}'
            f'<path d="M24 14h48" stroke="#0f1620" stroke-opacity=".35" stroke-width="1.5"/></g>')


# ---------------------------------------------------------------- cards

def avatar_data_uri():
    """The account's current GitHub profile picture as a data URI, or None when it can't be fetched."""
    try:
        with urllib.request.urlopen(f"https://github.com/{LOGIN}.png?size=240", timeout=30) as response:
            content_type = response.headers.get_content_type()
            image_bytes = response.read()
    except OSError:
        return None
    if not content_type.startswith("image/"):
        return None
    return f"data:{content_type};base64,{base64.b64encode(image_bytes).decode()}"


def hero_card():
    height = 360
    parts = []
    px, py, pw, ph = 40, 30, WIDTH - 80, 300
    split = 600
    parts.append(clipped(px, py, pw, ph, 24))
    # right "agent portrait" zone
    parts.append(f'<clipPath id="zone"><polygon points="{split + 40},{py} {px + pw},{py} {px + pw},{py + ph - 24} '
                 f'{px + pw - 24},{py + ph} {split - 10},{py + ph}"/></clipPath>')
    portrait = ASSETS / "agent.png"
    portrait_svg = ""
    if portrait.exists():  # optional picture behind the emblem
        data = base64.b64encode(portrait.read_bytes()).decode()
        portrait_svg = (f'<image x="{split - 20}" y="{py}" width="{px + pw - split + 20}" height="{ph}" opacity="0.55" '
                        f'preserveAspectRatio="xMidYMin slice" href="data:image/png;base64,{data}"/>')
    parts.append(f'<g clip-path="url(#zone)"><rect x="{split - 20}" y="{py}" width="{pw}" height="{ph}" fill="url(#zoneglow)"/>{portrait_svg}'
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
    avatar = avatar_data_uri()
    if avatar:  # GitHub profile picture inside the diamond, with the red edge redrawn on top
        half = 52 * 1.4142
        parts.append(f'<clipPath id="diamond"><polygon points="{cx},{cy - half} {cx + half},{cy} {cx},{cy + half} {cx - half},{cy}"/></clipPath>'
                     f'<image x="{cx - half}" y="{cy - half}" width="{half * 2}" height="{half * 2}" clip-path="url(#diamond)" '
                     f'preserveAspectRatio="xMidYMid slice" href="{avatar}"/>'
                     f'<rect x="{cx - 52}" y="{cy - 52}" width="104" height="104" transform="rotate(45 {cx} {cy})" '
                     f'fill="none" stroke="{ACCENT}" stroke-width="3"/>')
    else:
        parts.append(text(cx, cy + 30, "K", 88, "t", fill=ACCENT, anchor="middle"))
    # lock in button
    parts.append(f'<g class="p">{clipped(cx - 78, 262, 156, 38, 10, fill=ACCENT, stroke=ACCENT)}'
                 + text(cx, 289, "LOCK IN", 26, "t", fill=BG, anchor="middle", spacing=3) + '</g>')

    # identity
    lx = 80
    parts.append(f'<g class="s" {delay(0.1)}><rect x="{lx}" y="68" width="9" height="9" fill="{ACCENT}"/>'
                 + text(lx + 18, 77, f"AGENT // {LOGIN.upper()}", 12, spacing=3, fill=MUTED) + '</g>')
    parts.append(f'<g class="s" {delay(0.25)}>' + text(lx - 4, 182, "KHALIL", 118, "t") + '</g>')
    parts.append(f'<g class="s" {delay(0.4)}>' + text(lx, 236, "AMIN", 58, "t", fill="none",
                                                    extra=f'stroke="{ACCENT}" stroke-width="1.6"') + '</g>')
    parts.append(f'<g class="s" {delay(0.5)}>' + text(lx + 104, 230, "// BUILDS FOR THE WEB", 13, spacing=2, fill=TEXT) + '</g>')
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
    ("E", "SIGNATURE", "SCRIPT SMOKE", ["Brings pages to life with", "JavaScript, TypeScript,", "React and Next.js."],
     "JS · TS · REACT · NEXT.JS", "react", 1),
    ("X", "ULTIMATE", "DATA PROTOCOL", ["Wires the frontend to PHP", "or Supabase, backed by", "MySQL and PostgreSQL."],
     "PHP · SQL · SUPABASE", "php", 0),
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


ARSENAL_GUNS = {"SIDEARMS": "pistol", "SMGS": "smg", "RIFLES": "rifle", "SNIPERS": "sniper"}
ARSENAL = [
    ("SIDEARMS", "TOOLING & NETWORK", [("git", "GIT", 400), ("github", "GITHUB", 400), ("vscode", "VS CODE", 200),
                                       ("linux", "LINUX", 900), ("network", "PACKET TRACER", 700),
                                       ("vlan", "SUBNET · VLAN", 800)]),
    ("SMGS", "FRONTEND", [("html", "HTML", 800), ("css", "CSS", 1100), ("js", "JAVASCRIPT", 1600),
                          ("ts", "TYPESCRIPT", 1800), ("react", "REACT", 2000), ("nextjs", "NEXT.JS", 2300)]),
    ("RIFLES", "BACKEND", [("php", "PHP", 2200), ("mysql", "MYSQL", 2000), ("postgres", "POSTGRESQL", 2100),
                          ("supabase", "SUPABASE", 1800), ("xampp", "XAMPP", 900)]),
    ("SNIPERS", "STYLE & DESIGN", [("figma", "FIGMA", 2500), ("tailwind", "TAILWIND", 1400),
                                   ("bootstrap", "BOOTSTRAP", 1200)]),
]
KILL_FEED = [("js", "UNDEFINED IS NOT A FUNCTION"), ("css", "DIV NOT CENTERED"),
             ("php", "MISSING SEMICOLON"), ("mysql", "SQL SYNTAX ERROR")]
REPORT = [("CURRENT MISSION", "Building a boarding house management app"),
          ("TRAINING", "Leveling up in PHP & MySQL"),
          ("STATUS", "Open to collaborate on web projects")]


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
                     + gun(ARSENAL_GUNS[heading], cx + col_w - (60 if heading == "SIDEARMS" else 96), py + 106,
                           60 if heading == "SIDEARMS" else 96) + '</g>')
        for ii, (icon_name, label, cost) in enumerate(items):
            iy = items_top + ii * (item_h + item_gap)
            order += 1
            parts.append(f'<g class="r" {delay(0.35 + order * 0.07)}>' + clipped(cx, iy, col_w, item_h, 8, fill=CARD)
                         + icon(icon_name, cx + 9, iy + 8, 30) + text(cx + 50, iy + 21, label, 14)
                         + credit_mark(cx + 55, iy + 33, 4) + text(cx + 64, iy + 37, f"{cost:,}", 11, fill=MUTED) + '</g>')

    return svg_document(int(py + ph + 24), "".join(parts))


def range_card(stats):
    parts = []
    px, py, pw, ph = 40, 24, WIDTH - 80, 360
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
    rules = [f"@keyframes tg{{0%{{fill:var(--c)}}2%{{fill:#fff}}6%{{fill:#3a1c24}}94%{{fill:#3a1c24}}100%{{fill:var(--c)}}}}",
             f"@keyframes xh{{0%{{opacity:0;transform:scale(1.8)}}4%{{opacity:1;transform:scale(1)}}94%{{opacity:1}}100%{{opacity:0}}}}",
             f".tg{{animation:tg {cycle:.2f}s linear infinite}}",
             f".xh{{opacity:0;transform-box:fill-box;transform-origin:center;animation:xh {cycle:.2f}s linear infinite}}"]
    start = (grid_x - 40, grid_y + 3 * step + cell / 2)
    frames = [f"0%{{transform:translate({start[0]:.1f}px,{start[1]:.1f}px)}}"]
    for i, (x, y, count) in enumerate(targets):
        hit_at = lead + i * spacing_s
        level = 0.35 + 0.65 * (count / peak)
        parts.append(f'<g><rect class="tg" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" '
                     f'style="--c:rgba(255,77,94,{level:.2f});fill:var(--c);animation-delay:{hit_at:.2f}s"/>'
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

    bar_y = py + ph - 30
    bar_x, bar_w = px + 150, 380
    progress_end = (lead + max(len(targets) - 1, 0) * spacing_s) / cycle * 100
    rules.append(f"@keyframes prog{{0%{{transform:scaleX(0)}}{progress_end:.2f}%{{transform:scaleX(1)}}96%{{transform:scaleX(1)}}100%{{transform:scaleX(0)}}}}")
    rules.append(f".prog{{transform-box:fill-box;transform-origin:left center;animation:prog {cycle:.2f}s linear infinite;animation-delay:{lead:.2f}s;transform:scaleX(0)}}")
    parts.append(text(px + 28, bar_y + 4, "TARGETS CLEARED", 10, spacing=2.5, fill=MUTED))
    parts.append(f'<rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="3" fill="{EDGE}"/>')
    parts.append(f'<rect class="prog" x="{bar_x}" y="{bar_y}" width="{bar_w}" height="3" fill="{ACCENT}"/>')
    parts.append(text(px + 28, bar_y - 22, "EACH SQUARE IS ONE DAY · EACH TARGET IS A DAY WITH CONTRIBUTIONS", 10, spacing=1.5, fill=MUTED))

    # ammo counter: one number per window between shots
    hits = [(lead + i * spacing_s) / cycle * 100 for i in range(len(targets))]
    edges = [0.0] + hits + [99.0]
    ammo_x = px + pw - 270
    for k in range(len(targets) + 1):
        a, b = edges[k], edges[k + 1]
        if k == len(targets):
            b = 99.0
        frames_k = (f"0%{{opacity:{1 if k == 0 else 0}}}" + (f"{a:.2f}%{{opacity:1}}" if k else "")
                    + f"{b - 0.01:.2f}%{{opacity:1}}{b:.2f}%{{opacity:0}}" + f"100%{{opacity:{1 if k == 0 else 0}}}")
        rules.append(f"@keyframes am{k}{{{frames_k}}}.am{k}{{animation:am{k} {cycle:.2f}s steps(1,end) infinite}}")
        parts.append(f'<g class="am{k}">' + text(ammo_x, bar_y + 6, str(len(targets) - k), 40, "t", anchor="end") + '</g>')
    parts.append(text(ammo_x + 6, bar_y + 6, f"/ {len(targets)}", 14, fill=MUTED))

    # rifle with recoil and muzzle flash on each hit
    recoil = 7 if (WEAPON_IMAGES / "rifle.svg").exists() else -7
    kick, flash = ["0%{transform:none}"], ["0%{opacity:0}"]
    for h in hits:
        kick += [f"{h:.2f}%{{transform:translateX({recoil}px) rotate({-recoil / 3.5:.0f}deg)}}", f"{min(h + 1.6, 99.9):.2f}%{{transform:none}}"]
        flash += [f"{max(h - 0.01, 0):.2f}%{{opacity:0}}", f"{h:.2f}%{{opacity:1}}", f"{min(h + 0.9, 99.9):.2f}%{{opacity:0}}"]
    kick.append("100%{transform:none}")
    flash.append("100%{opacity:0}")
    rules.append("@keyframes kick{" + "".join(kick) + "}.kick{transform-box:fill-box;transform-origin:30% 60%;"
                 f"animation:kick {cycle:.2f}s linear infinite}}")
    rules.append("@keyframes flash{" + "".join(flash) + "}.flash{opacity:0;animation:flash " + f"{cycle:.2f}s linear infinite}}")
    rifle_x, rifle_w = px + pw - 238, 200
    rifle_y = py + ph - 82
    faces_left = (WEAPON_IMAGES / "rifle.svg").exists()  # the Commons silhouettes point left, toward the targets
    direction = -1 if faces_left else 1
    if faces_left:
        muzzle_x, muzzle_y = rifle_x + rifle_w * 0.105, rifle_y + 6
    else:
        muzzle_x, muzzle_y = rifle_x + rifle_w, rifle_y + 13.5 * rifle_w / 120
    parts.append(f'<g class="kick">{gun("rifle", rifle_x, rifle_y, rifle_w)}</g>')
    parts.append(f'<g class="flash"><polygon points="{muzzle_x},{muzzle_y - 7} {muzzle_x + 22 * direction},{muzzle_y} {muzzle_x},{muzzle_y + 7} '
                 f'{muzzle_x + 8 * direction},{muzzle_y}" fill="#ffd27a"/><circle cx="{muzzle_x + 4 * direction}" cy="{muzzle_y}" r="5" fill="#fff"/></g>')
    parts.append(text(px + pw - 28, py + ph - 14, "RIFLE", 10, spacing=3, fill=MUTED, anchor="end"))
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

    defs = '<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="10"/></filter>'
    return svg_document(int(py + ph + 24), "".join(parts), extra_defs=defs)


def killfeed_card():
    parts = []
    px, py, pw, ph = 40, 24, WIDTH - 80, 236
    inner = px + 28
    parts.append(clipped(px, py, pw, ph, 22))
    parts.append(f'<g class="s">{title(inner, py + 56, "COMBAT REPORT", "", size=36)}</g>')
    for i, (label, value) in enumerate(REPORT):
        y = py + 92 + i * 46
        parts.append(f'<g class="r" {delay(0.3 + i * 0.12)}>' + text(inner, y, label, 10, spacing=2.5, fill=ACCENT)
                     + text(inner, y + 19, value, 16) + '</g>')
    divider = px + pw / 2
    parts.append(f'<line x1="{divider}" y1="{py + 28}" x2="{divider}" y2="{py + ph - 28}" stroke="{EDGE}"/>')
    fx = divider + 28
    fw = px + pw - 28 - fx
    cycle = 7.0
    rules = ["@keyframes feed{0%{opacity:0;transform:translateX(30px)}6%{opacity:1;transform:none}"
             "88%{opacity:1;transform:none}94%{opacity:0;transform:none}100%{opacity:0}}",
             f".feed{{opacity:0;animation:feed {cycle}s cubic-bezier(.2,.7,.2,1) infinite}}"]
    for i, (icon_name, victim) in enumerate(KILL_FEED):
        y = py + 30 + i * 46
        parts.append(f'<g class="feed" {delay(0.6 + i * 0.45)}>'
                     f'<rect x="{fx}" y="{y}" width="{fw}" height="36" fill="{CARD}"/><rect x="{fx}" y="{y}" width="3" height="36" fill="{TEAL}"/>'
                     + text(fx + 14, y + 23, "KAIZAKI", 13, fill=TEAL) + icon(icon_name, fx + 92, y + 7, 22)
                     + f'<circle cx="{fx + 132}" cy="{y + 18}" r="7" fill="none" stroke="{ALERT}" stroke-width="1.5"/>'
                     f'<path d="M{fx + 132} {y + 7}v5M{fx + 132} {y + 24}v5M{fx + 121} {y + 18}h5M{fx + 138} {y + 18}h5" stroke="{ALERT}" stroke-width="1.5"/>'
                     + text(fx + 150, y + 23, victim, 13, fill=ALERT) + '</g>')
    return svg_document(int(py + ph + 24), "".join(parts), extra_style="".join(rules))


HALF = 600


def rank_card(stats):
    parts = []
    px, py, pw, ph = 24, 24, HALF - 48, 320
    inner = px + 28
    parts.append(clipped(px, py, pw, ph, 20))
    parts.append(f'<rect x="{inner}" y="{py + 26}" width="4" height="16" fill="{ACCENT}"/>')
    parts.append(text(inner + 14, py + 40, "COMPETITIVE", 14, spacing=3))
    parts.append(text(px + pw - 28, py + 40, "LAST 365 DAYS", 11, spacing=2.5, fill=MUTED, anchor="end"))
    name, division, color, points, to_next, next_name, tier_index = rank_of(stats["total"])
    parts.append(f'<g class="r" {delay(0.2)}>' + emblem(inner + 92, py + 150, 74, color) + '</g>')
    tx = inner + 200
    parts.append(f'<g class="s" {delay(0.35)}>' + text(tx, py + 112, "CURRENT RANK", 11, spacing=2.5, fill=MUTED)
                 + text(tx, py + 156, f"{name} {division}".strip(), 50, "t", fill=color)
                 + text(tx, py + 182, f"{stats['total']:,} CONTRIBUTIONS", 14) + '</g>')
    meter_w = px + pw - 28 - tx
    parts.append(f'<rect x="{tx}" y="{py + 200}" width="{meter_w}" height="6" fill="{EDGE}"/>')
    parts.append(f'<rect class="g" {delay(0.6)} x="{tx}" y="{py + 200}" width="{meter_w * max(points, 2) / 100:.1f}" height="6" fill="{color}"/>')
    parts.append(text(tx, py + 226, f"{points} / 100 PTS", 13))
    if next_name:
        parts.append(text(tx + meter_w, py + 226, f"{to_next} TO {next_name}", 11, spacing=1.5, fill=MUTED, anchor="end"))
    ladder_x, ladder_w = inner + 10, pw - 76
    ladder_y = py + 278
    step = ladder_w / (len(TIERS) - 1)
    parts.append(f'<line x1="{ladder_x}" y1="{ladder_y}" x2="{ladder_x + ladder_w}" y2="{ladder_y}" stroke="{EDGE}"/>')
    for i, (tier_name, _, tier_color) in enumerate(TIERS):
        dx = ladder_x + i * step
        current = i == tier_index
        size = 14 if current else 8
        stroke = 'stroke="#fff" stroke-width="2"' if current else ""
        parts.append(f'<g class="{"p" if current else "r"}" {delay(0.8 + i * 0.06)}><rect x="{dx - size / 2}" y="{ladder_y - size / 2}" '
                     f'width="{size}" height="{size}" transform="rotate(45 {dx} {ladder_y})" fill="{tier_color}" {stroke} '
                     f'opacity="{1 if i <= tier_index else 0.35}"/></g>')
    defs = '<filter id="blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="12"/></filter>'
    return svg_document(int(py + ph + 24), "".join(parts), extra_defs=defs, width=HALF)


MATCH_SLOTS = 4


def shorten(value, limit):
    return value if len(value) <= limit else value[:limit - 1].rstrip(" _-.") + "…"


def match_history(user):
    """Pinned repositories, or the most recently pushed ones when nothing is pinned."""
    pinned = [node for node in user["pinnedItems"]["nodes"] if node]
    source = pinned or [node for node in user["recent"]["nodes"] if node["name"] != LOGIN]
    matches = []
    for repo in source[:MATCH_SLOTS]:
        language = (repo["primaryLanguage"] or {}).get("name") or "MIXED"
        description = repo["description"] or f"{language} project"
        matches.append((shorten(repo["name"].replace("_", " "), 30), shorten(description, 52), language.upper()))
    return {"matches": matches, "matches_label": "PINNED" if pinned else "RECENT"}


def matches_card(stats):
    parts = []
    px, py, pw, ph = 24, 24, HALF - 48, 320
    inner = px + 28
    parts.append(clipped(px, py, pw, ph, 20))
    parts.append(f'<rect x="{inner}" y="{py + 26}" width="4" height="16" fill="{ACCENT}"/>')
    parts.append(text(inner + 14, py + 40, "MATCH HISTORY", 14, spacing=3))
    parts.append(text(px + pw - 28, py + 40, stats["matches_label"], 11, spacing=2.5, fill=MUTED, anchor="end"))
    for i, (repo, desc, tech) in enumerate(stats["matches"]):
        y = py + 62 + i * 62
        parts.append(f'<g class="s" {delay(0.2 + i * 0.12)}>' + clipped(inner, y, pw - 56, 52, 8, fill=CARD)
                     + f'<rect x="{inner}" y="{y}" width="4" height="52" fill="{TEAL if i < 2 else EDGE}"/>'
                     + text(inner + 18, y + 22, repo.upper(), 15)
                     + text(inner + 18, y + 40, desc, 12, fill=MUTED)
                     + text(inner + pw - 70, y + 31, tech, 11, spacing=1.5, fill=ACCENT, anchor="end") + '</g>')
    return svg_document(int(py + ph + 24), "".join(parts), width=HALF)


def comms_button(kicker, label, glyph, suffix=""):
    width, height = 280, 64
    parts = [clipped(1, 1, width - 2, height - 2, 10, fill=PANEL),
             f'<rect x="1" y="1" width="62" height="{height - 2}" fill="{ACCENT}"/>',
             glyph,
             text(80, 25, kicker, 9, spacing=2.5, fill=MUTED),
             text(80, 50, label, 26, "t", spacing=1)]
    if suffix:
        parts.append(f'<g class="p"><circle cx="{width - 56}" cy="{height / 2}" r="4" fill="{TEAL}"/></g>'
                     + text(width - 46, height / 2 + 4, suffix, 11, spacing=2, fill=TEAL))
    else:
        parts.append(f'<g class="p"><path d="M{width - 48} 22l10 10-10 10M{width - 36} 22l10 10-10 10" fill="none" '
                     f'stroke="{ACCENT}" stroke-width="3"/></g>')
    return svg_document(height, "".join(parts), width=width, plain=True)


def github_glyph():
    return (f'<g transform="translate(14 15)">{icon("github", 0, 0, 34)}</g>')


def globe_glyph():
    return ('<g fill="none" stroke="#fff" stroke-width="2.4"><circle cx="32" cy="32" r="14"/><ellipse cx="32" cy="32" rx="6" ry="14"/>'
            '<path d="M18 32h28M20 25h24M20 39h24"/></g>')


def linkedin_glyph():
    """Plain "in" mark drawn from shapes."""
    return ('<rect x="16" y="16" width="32" height="32" rx="6" fill="#fff"/>'
            f'<g fill="{ACCENT}"><circle cx="24.5" cy="23.5" r="2.8"/><rect x="22" y="28" width="5" height="13"/>'
            '<path d="M30 28h4.6v2c1-1.6 2.7-2.4 4.6-2.4 3.5 0 4.8 2.2 4.8 5.8V41h-5v-6.8c0-1.8-.6-2.8-2.1-2.8s-2 1-2 2.8V41H30z"/></g>')


def eye_glyph():
    return ('<path d="M14 32c6-9 12-12 18-12s12 3 18 12c-6 9-12 12-18 12s-12-3-18-12z" fill="#fff"/>'
            f'<circle cx="32" cy="32" r="6" fill="{ACCENT}"/>')


DIVIDER_WORDS = "HTML · CSS · JAVASCRIPT · TYPESCRIPT · REACT · NEXT.JS · PHP · MYSQL · POSTGRESQL · SUPABASE · TAILWIND · BOOTSTRAP · FIGMA · GIT · LINUX · NETWORKING · "


def divider_card():
    width, height = WIDTH, 34
    loop = 1400
    cy = height / 2
    strip = (text(0, cy + 4, DIVIDER_WORDS * 2, 10, spacing=0, fill=MUTED,
                  extra=f'textLength="{loop}" lengthAdjust="spacing"')
             + text(loop, cy + 4, DIVIDER_WORDS * 2, 10, fill=MUTED, extra=f'textLength="{loop}" lengthAdjust="spacing"'))
    rules = [f"@keyframes marquee{{to{{transform:translateX(-{loop}px)}}}}", ".mq{animation:marquee 40s linear infinite}"]
    defs = ('<linearGradient id="fade" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
            '<stop offset=".15" stop-color="#fff"/><stop offset=".42" stop-color="#fff"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/>'
            '<stop offset=".55" stop-color="#fff" stop-opacity="0"/><stop offset=".58" stop-color="#fff"/><stop offset=".85" stop-color="#fff"/>'
            '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
            f'<mask id="m"><rect width="{width}" height="{height}" fill="url(#fade)"/></mask>')
    mid = width / 2
    body = (f'<g mask="url(#m)"><g class="mq">{strip}</g></g>'
            f'<path d="M{mid - 48} {cy}h30M{mid + 18} {cy}h30" stroke="{ACCENT}" stroke-width="2"/>'
            f'<rect class="p" x="{mid - 6}" y="{cy - 6}" width="12" height="12" transform="rotate(45 {mid} {cy})" fill="{ACCENT}"/>')
    return svg_document(height, body, extra_style="".join(rules), extra_defs=defs, plain=True)


def footer_card():
    height = 230
    parts = []
    mid = WIDTH / 2
    parts.append(f'<rect class="g" x="{mid - 300}" y="60" width="600" height="1" fill="{EDGE}"/>')
    parts.append(f'<g class="r" {delay(0.2)}>' + text(mid, 52, "MATCH COMPLETE", 12, spacing=6, fill=ACCENT, anchor="middle") + '</g>')
    parts.append(f'<g class="r" {delay(0.4)}>' + text(mid, 150, "GG", 110, "t", anchor="middle", spacing=8) + '</g>')
    parts.append(f'<g class="glow">' + text(mid, 150, "GG", 110, "t", fill="none", anchor="middle", spacing=8,
                                             extra=f'stroke="{ACCENT}" stroke-width="1.5" transform="translate(6 6)"') + '</g>')
    parts.append(f'<g class="r" {delay(0.7)}>' + text(mid, 186, "THANKS FOR STOPPING BY // QUEUE UP AGAIN SOON", 13, spacing=3,
                                                    fill=MUTED, anchor="middle") + '</g>')
    parts.append(f'<rect class="g" {delay(0.5)} x="{mid - 40}" y="200" width="80" height="3" fill="{ACCENT}"/>')
    return svg_document(height, "".join(parts))


def main():
    stats = summarize(fetch())
    OUT.mkdir(exist_ok=True)
    cards = {
        "hero.svg": hero_card(),
        "abilities.svg": abilities_card(),
        "arsenal.svg": arsenal_card(),
        "range.svg": range_card(stats),
        "career.svg": career_card(stats),
        "killfeed.svg": killfeed_card(),
        "rank.svg": rank_card(stats),
        "matches.svg": matches_card(stats),
        "divider.svg": divider_card(),
        "footer.svg": footer_card(),
        "comms-github.svg": comms_button("COMMS // 01", "GITHUB", github_glyph()),
        "comms-linkedin.svg": comms_button("COMMS // 02", "LINKEDIN", linkedin_glyph()),
        "comms-portfolio.svg": comms_button("COMMS // 03", "PORTFOLIO", globe_glyph()),
        "intel-repos.svg": comms_button("INTEL // 04", f"{stats['repos']} REPOS", eye_glyph(), suffix="LIVE"),
    }
    for file_name, svg in cards.items():
        (OUT / file_name).write_text(svg, encoding="utf-8")
        print(f"wrote assets/{file_name} ({len(svg) // 1024} KB)")
    stamp_readme(cards)


def stamp_readme(cards):
    """Tag each card link in README with a short content hash so GitHub's image cache refreshes on change."""
    readme_path = ROOT / "README.md"
    readme = readme_path.read_text(encoding="utf-8")

    def versioned(match):
        file_name = match.group(1)
        if file_name not in cards:
            return match.group(0)
        version = hashlib.sha1(cards[file_name].encode("utf-8")).hexdigest()[:8]
        # Point straight at raw.githubusercontent: a relative link redirects there and drops the ?v=,
        # so browsers would keep showing their cached copy.
        return f'src="{RAW_BASE}/{file_name}?v={version}"'

    card_link = r'src="(?:\./assets|' + re.escape(RAW_BASE) + r')/([\w.-]+\.svg)(?:\?v=\w+)?"'
    updated = re.sub(card_link, versioned, readme)
    if updated != readme:
        readme_path.write_text(updated, encoding="utf-8")
        print("stamped README card versions")


if __name__ == "__main__":
    main()
