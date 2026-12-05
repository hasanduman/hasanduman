"""Render a contribution stats card (dark + light SVG) for the profile README.

Uses only the public contribution calendar, so the default GITHUB_TOKEN of a
workflow is enough. Private work is included as anonymous counts when
"Private contributions" is enabled on the profile.
"""

import datetime as dt
import json
import os
import sys
import urllib.request
from collections import Counter

LOGIN = os.environ.get("LOGIN") or os.environ.get("GITHUB_REPOSITORY_OWNER", "hasanduman")
TOKEN = os.environ["GITHUB_TOKEN"]
OUT = sys.argv[1] if len(sys.argv) > 1 else "dist"

THEMES = {
    "dark": dict(bg="#0d1117", border="#30363d", fg="#e6edf3", muted="#8b949e",
                 accent="#3fb950", bar="#238636", bar_dim="#1b2a1f"),
    "light": dict(bg="#ffffff", border="#d0d7de", fg="#1f2328", muted="#656d76",
                  accent="#1a7f37", bar="#2da44e", bar_dim="#dafbe1"),
}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]


CAL = """query($login:String!,$from:DateTime,$to:DateTime){user(login:$login){createdAt
contributionsCollection(from:$from,to:$to){contributionCalendar{totalContributions
weeks{contributionDays{date contributionCount}}}}}}"""


def calendar(frm=None, to=None):
    user = gql(CAL, login=LOGIN, **({"from": frm, "to": to} if frm else {}))["user"]
    return user["createdAt"], user["contributionsCollection"]["contributionCalendar"]


def per_year(created):
    years, year = {}, int(created[:4])
    now = dt.datetime.now(dt.timezone.utc)
    while year <= now.year:
        frm = f"{year}-01-01T00:00:00Z"
        to = min(f"{year}-12-31T23:59:59Z", now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        years[year] = calendar(frm, to)[1]["totalContributions"]
        year += 1
    return years


def pick_stats(cal, lifetime):
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    counts = [d["contributionCount"] for d in days]
    total = cal["totalContributions"]
    active = sum(1 for c in counts if c)

    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)

    best_day = max(days, key=lambda d: d["contributionCount"])
    months = Counter()
    for d in days:
        months[d["date"][:7]] += d["contributionCount"]
    best_month, best_month_n = months.most_common(1)[0]
    month_name = dt.date.fromisoformat(best_month + "-01").strftime("%B %Y")
    day_name = dt.date.fromisoformat(best_day["date"]).strftime("%b %-d, %Y")

    # Candidates in display priority. Weak numbers are left out, not shown small.
    stats = [(f"{total:,}", "contributions", "in the last 12 months")]
    if lifetime >= total * 1.25:
        stats.append((f"{lifetime:,}", "all-time", "contributions on GitHub"))
    stats.append((str(best_day["contributionCount"]), "in a single day", day_name))
    stats.append((f"{best_month_n:,}", "in one month", month_name))
    if longest >= 14:
        stats.append((str(longest), "day streak", "longest in 12 months"))
    if active and total / active >= 5:
        stats.append((f"{total / active:.1f}", "per active day", "average output"))
    return stats[:4], days


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render(stats, years, t):
    W, pad = 840, 32
    H = 160 + len(years) * 24 + 20
    col = (W - 2 * pad) / len(stats)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-label="GitHub contribution stats">',
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{t["bg"]}" stroke="{t["border"]}"/>',
        f'<g font-family="{FONT}">',
    ]
    for i, (value, label, sub) in enumerate(stats):
        x = pad + i * col
        color = t["accent"] if i == 0 else t["fg"]
        parts += [
            f'<text x="{x:.0f}" y="76" font-size="38" font-weight="700" fill="{color}" '
            f'letter-spacing="-1">{esc(value)}</text>',
            f'<text x="{x:.0f}" y="102" font-size="14" font-weight="600" fill="{t["fg"]}">{esc(label)}</text>',
            f'<text x="{x:.0f}" y="121" font-size="12" fill="{t["muted"]}">{esc(sub)}</text>',
        ]
        if i:
            parts.append(f'<line x1="{x - 16:.0f}" y1="48" x2="{x - 16:.0f}" y2="124" stroke="{t["border"]}"/>')

    # Contributions per year (years with real activity only).
    top = 160
    parts.append(f'<text x="{pad}" y="{top - 12}" font-size="12" font-weight="600" fill="{t["muted"]}" '
                 f'letter-spacing="0.5">CONTRIBUTIONS BY YEAR</text>')
    peak = max(n for _, n in years)
    label_w, value_w, row = 52, 64, 24
    track = W - 2 * pad - label_w - value_w
    for i, (year, n) in enumerate(years):
        y = top + i * row
        w = max(4, track * n / peak)
        fill = t["accent"] if n == peak else t["bar"]
        parts += [
            f'<text x="{pad}" y="{y + 13}" font-size="13" fill="{t["muted"]}">{year}</text>',
            f'<rect x="{pad + label_w}" y="{y + 2}" width="{track:.1f}" height="14" rx="3" fill="{t["bar_dim"]}"/>',
            f'<rect x="{pad + label_w}" y="{y + 2}" width="{w:.1f}" height="14" rx="3" fill="{fill}"/>',
            f'<text x="{W - pad}" y="{y + 13}" font-size="13" font-weight="600" fill="{t["fg"]}" '
            f'text-anchor="end">{n:,}</text>',
        ]
    parts += [
        "</g></svg>",
    ]
    return "\n".join(parts)


def main():
    created, cal = calendar()
    years = per_year(created)
    stats, _ = pick_stats(cal, sum(years.values()))
    shown = [(y, n) for y, n in years.items() if n >= 25]
    os.makedirs(OUT, exist_ok=True)
    for name, theme in THEMES.items():
        with open(os.path.join(OUT, f"stats-{name}.svg"), "w") as f:
            f.write(render(stats, shown, theme))
    with open(os.path.join(OUT, "stats.txt"), "w") as f:
        f.write(render_text(stats, shown))
    print(json.dumps(stats))


def render_text(stats, years):
    """Five short lines: exactly what a pinned gist shows on the profile."""
    lines = [f"{stats[0][0]} contributions in the last 12 months"]
    lines.append("  ·  ".join(f"{v} {l}" for v, l, _ in stats[1:3]))
    recent = years[-3:]
    peak = max(n for _, n in recent)
    for year, n in recent:
        filled = round(20 * n / peak)
        lines.append(f"{year}  {'█' * filled}{'░' * (20 - filled)}  {n:>5,}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
