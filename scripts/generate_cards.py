#!/usr/bin/env python3
"""Render the profile README's SVG cards from the GitHub API (stdlib only)."""
import datetime as dt
import json
import os
import textwrap
import urllib.request
from html import escape
from pathlib import Path

USER = "EMMD474"
FEATURED = ["study-tracker", "devlog", "mdgraph", "fortress-key",
            "zambian-wordlist-gen", "computer-architecture-hardware"]
OUT = Path(__file__).resolve().parent.parent / "assets"

BG, BORDER, TEXT, MUTED, ACCENT = "#0d1117", "#21314f", "#e6edf3", "#8b949e", "#5b8def"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]


def fetch():
    user = gql("""query($u:String!){ user(login:$u){
      createdAt followers{totalCount} pullRequests{totalCount} issues{totalCount}
      repositories(first:100, ownerAffiliations:OWNER, privacy:PUBLIC){ nodes{
        name description isFork stargazerCount forkCount
        primaryLanguage{name color}
        languages(first:10){edges{size node{name color}}} }}
    }}""", u=USER)["user"]

    days, commits, reviews = {}, 0, 0
    now = dt.datetime.now(dt.timezone.utc)
    for year in range(int(user["createdAt"][:4]), now.year + 1):
        c = gql("""query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){
          contributionsCollection(from:$f,to:$t){
            totalCommitContributions totalPullRequestReviewContributions
            contributionCalendar{weeks{contributionDays{date contributionCount}}}
          }}}""", u=USER, f=f"{year}-01-01T00:00:00Z",
                t=min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc)).isoformat(),
                )["user"]["contributionsCollection"]
        commits += c["totalCommitContributions"]
        reviews += c["totalPullRequestReviewContributions"]
        for week in c["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
    return user, days, commits, reviews


def streaks(days):
    longest = run = 0
    for date in sorted(days):
        run = run + 1 if days[date] else 0
        longest = max(longest, run)
    date = max(days)
    if not days[date]:  # today isn't over yet
        date -= dt.timedelta(1)
    current = 0
    while days.get(date):
        current += 1
        date -= dt.timedelta(1)
    return current, longest


def text(x, y, value, size=13, fill=TEXT, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def card(name, width, height, title, body):
    (OUT / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}" role="img" aria-label="{escape(title)}">'
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="12" fill="{BG}" stroke="{BORDER}"/>'
        f'{text(24, 34, title, 15, ACCENT, 600)}{"".join(body)}</svg>\n')


def grade(commits, prs, issues, reviews, stars, followers):
    """Letter grade and percentile, using the github-readme-stats formula."""
    def exp(x):
        return 1 - 2 ** -x

    def soft(x):
        return x / (1 + x)

    parts = [(2, exp(commits / 1000)), (3, exp(prs / 50)), (1, exp(issues / 25)),
             (1, exp(reviews / 2)), (4, soft(stars / 50)), (1, soft(followers / 10))]
    percentile = 100 * (1 - sum(w * v for w, v in parts) / sum(w for w, _ in parts))
    levels = zip((1, 12.5, 25, 37.5, 50, 62.5, 75, 87.5, 100),
                 ("S", "A+", "A", "A-", "B+", "B", "B-", "C+", "C"))
    return next(level for limit, level in levels if percentile <= limit), percentile


def ring(letter, percentile):
    length = 2 * 3.14159 * 36
    return [f'<circle cx="760" cy="62" r="36" fill="none" stroke="{BORDER}" stroke-width="7"/>',
            f'<circle cx="760" cy="62" r="36" fill="none" stroke="{ACCENT}" stroke-width="7" '
            f'stroke-linecap="round" stroke-dasharray="{length * (100 - percentile) / 100:.1f} {length:.1f}" '
            'transform="rotate(-90 760 62)"/>',
            text(760, 71, letter, 26, TEXT, 700, "middle"),
            text(760, 118, "Grade", 12, MUTED, anchor="middle")]


def tiles(name, title, items, badge=None, width=840):
    step = (width - (160 if badge else 0)) / len(items)
    body = list(badge or [])
    for i, (value, label) in enumerate(items):
        x = step * i + step / 2
        body += [text(x, 82, f"{value:,}", 30, TEXT, 700, "middle"),
                 text(x, 106, label, 12, MUTED, anchor="middle")]
    card(name, width, 130, title, body)


def languages(repos):
    sizes, colors = {}, {}
    for repo in repos:
        for e in repo["languages"]["edges"]:
            lang = e["node"]["name"]
            sizes[lang] = sizes.get(lang, 0) + e["size"]
            colors[lang] = e["node"]["color"] or MUTED
    top = sorted(sizes.items(), key=lambda kv: -kv[1])[:8]
    total = sum(s for _, s in top) or 1
    body, x = [], 24.0
    for i, (lang, size) in enumerate(top):
        w = 792 * size / total
        body.append(f'<rect x="{x:.2f}" y="52" width="{w:.2f}" height="10" fill="{colors[lang]}"/>')
        x += w
        lx, ly = 24 + (i % 4) * 200, 92 + (i // 4) * 26
        body += [f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{colors[lang]}"/>',
                 text(lx + 18, ly, f"{lang}  {100 * size / total:.1f}%", 12)]
    card("languages", 840, 140, "Most used languages (public repos)", body)


def activity(days):
    last = [(d, days[d]) for d in sorted(days)][-31:]
    peak = max(max(n for _, n in last), 1)
    pts = [(48 + i * 768 / max(len(last) - 1, 1), 190 - 130 * n / peak)
           for i, (_, n) in enumerate(last)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    body = []
    for frac in (0, .5, 1):
        y = 190 - 130 * frac
        body += [f'<line x1="48" y1="{y}" x2="816" y2="{y}" stroke="{BORDER}"/>',
                 text(38, y + 4, round(peak * frac), 11, MUTED, anchor="end")]
    body += [f'<polygon points="48,190 {line} {pts[-1][0]:.1f},190" fill="{ACCENT}" opacity=".18"/>',
             f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>']
    for i in range(0, len(last), 5):
        body.append(text(f"{pts[i][0]:.1f}", 212, last[i][0].strftime("%d %b"), 11, MUTED, anchor="middle"))
    card("activity", 840, 228, "Contributions, last 31 days", body)


def trophies(items):
    body = []
    for i, (label, value, steps) in enumerate(items):
        reached = sum(value >= s for s in steps)
        color = [BORDER, "#cd7f32", "#c0c7d1", "#f2c94c"][reached]
        tier = ["Locked", "Bronze", "Silver", "Gold"][reached]
        goal = f"{value:,} / {steps[reached]:,}" if reached < 3 else f"{value:,}"
        x = 84 + i * 168
        body += [f'<g transform="translate({x - 20},52)" fill="{color}">'
                 '<path d="M8 0h24v14a12 12 0 0 1-24 0z"/><path d="M17 24h6v10h-6z"/><path d="M9 34h22v5H9z"/>'
                 f'<path d="M8 4H1v5a9 9 0 0 0 9 9M32 4h7v5a9 9 0 0 1-9 9" fill="none" stroke="{color}" stroke-width="3"/></g>',
                 text(x, 112, label, 13, TEXT, 600, "middle"),
                 text(x, 130, f"{tier} · {goal}", 11, MUTED, anchor="middle")]
    card("trophies", 840, 148, "Trophies", body)


def repo_card(repo):
    lines = textwrap.wrap(repo["description"] or "No description yet.", 56,
                          max_lines=2, placeholder="…")
    body = [text(24, 60 + i * 18, line, 12, MUTED) for i, line in enumerate(lines)]
    lang = repo["primaryLanguage"]
    x = 24
    if lang:
        body += [f'<circle cx="29" cy="106" r="5" fill="{lang["color"] or MUTED}"/>',
                 text(40, 110, lang["name"], 12)]
        x = 180
    body.append(text(x, 110, f'★ {repo["stargazerCount"]}   ⑂ {repo["forkCount"]}', 12, MUTED))
    card(f"repo-{repo['name']}", 416, 128, repo["name"], body)


def main():
    user, days, commits, reviews = fetch()
    OUT.mkdir(exist_ok=True)
    repos = user["repositories"]["nodes"]
    own = [r for r in repos if not r["isFork"]]
    total = sum(days.values())
    stars = sum(r["stargazerCount"] for r in own)
    prs = user["pullRequests"]["totalCount"]
    current, longest = streaks(days)

    tiles("stats", "GitHub stats", [
        (total, "Contributions"), (commits, "Commits"), (prs, "Pull requests"),
        (user["issues"]["totalCount"], "Issues"), (stars, "Stars earned")],
        badge=ring(*grade(commits, prs, user["issues"]["totalCount"], reviews,
                          stars, user["followers"]["totalCount"])))
    tiles("streak", "Streak", [
        (current, "Current streak (days)"), (longest, "Longest streak (days)"),
        (sum(1 for n in days.values() if n), "Active days")])
    languages(own)
    activity(days)
    trophies([("Commits", commits, (100, 500, 1000)),
              ("Pull requests", prs, (10, 50, 100)),
              ("Repositories", len(own), (10, 25, 50)),
              ("Stars", stars, (5, 25, 100)),
              ("Streak", longest, (7, 30, 100))])
    by_name = {r["name"]: r for r in repos}
    for name in FEATURED:
        if name in by_name:
            repo_card(by_name[name])
        else:
            print(f"warning: {name} is not a public repo, skipped")


if __name__ == "__main__":
    main()
