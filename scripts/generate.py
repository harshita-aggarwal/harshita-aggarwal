#!/usr/bin/env python3
"""Draw terminal-styled stat cards (SVG) for a GitHub profile README.

Standard library only. Reads a token from the GH_TOKEN environment variable
(a classic PAT with `repo` and `read:user` scopes so private work is counted).

    python scripts/generate.py --user harshita-aggarwal --out metrics
    python scripts/generate.py --demo --out /tmp/demo     # sample data, no token
"""
import argparse
import datetime as dt
import json
import os
import random
import sys
import urllib.request
from html import escape

# ---- Palette (matches assets/header.svg) -----------------------------------
BG, BORDER, BAR = "#141a23", "#303a4b", "#1b2330"
TEXT, SOFT, MUTED = "#e6edf3", "#9aa7bb", "#7d8aa0"
ACCENT, TRACK = "#2dd4bf", "#222b3a"
LANG_COLORS = ["#2dd4bf", "#f4bf4f", "#6cb6ff", "#b392f0", "#ec6a5e", "#61c554"]
HEAT = ["#1c2432", "#0f3d38", "#17695f", "#1fa393", "#2dd4bf"]
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

# Languages to leave out of the charts (markup/noise). Edit freely.
EXCLUDE = {"Jupyter Notebook", "Dockerfile", "Makefile"}
TOP_N = 6

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

# ---- GitHub GraphQL ---------------------------------------------------------
LANGS = "languages(first:10, orderBy:{field:SIZE, direction:DESC}){edges{size node{name}}}"

REPOS_Q = """query($after:String){viewer{login
  repositories(first:50, after:$after, ownerAffiliations:OWNER, isFork:false){
    pageInfo{hasNextPage endCursor}
    nodes{%s}}}}""" % LANGS

CONTRIB_Q = """query($login:String!, $from:DateTime!, $to:DateTime!){
  user(login:$login){contributionsCollection(from:$from, to:$to){
    totalCommitContributions totalPullRequestContributions
    totalIssueContributions totalPullRequestReviewContributions
    contributionCalendar{weeks{contributionDays{date contributionCount contributionLevel}}}
    commitContributionsByRepository(maxRepositories:100){
      repository{%s} contributions{totalCount}}}}}""" % LANGS


def gql(token, query, variables=None):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": "bearer " + token,
                 "Content-Type": "application/json",
                 "User-Agent": "profile-stats"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
    if body.get("errors"):
        sys.exit("GitHub API error: " + json.dumps(body["errors"])[:600])
    return body["data"]


def fetch(token, user):
    # Language bytes across repositories you own (private included, forks skipped)
    size, after = {}, None
    while True:
        data = gql(token, REPOS_Q, {"after": after})
        viewer = data["viewer"]
        if viewer["login"].lower() != user.lower():
            sys.exit(f"Token belongs to '{viewer['login']}', not '{user}'.")
        page = viewer["repositories"]
        for repo in page["nodes"]:
            for e in repo["languages"]["edges"]:
                size[e["node"]["name"]] = size.get(e["node"]["name"], 0) + e["size"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]

    # Last 12 months of contributions
    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    frm = today - dt.timedelta(days=364)
    cc = gql(token, CONTRIB_Q, {
        "login": user,
        "from": frm.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": (today + dt.timedelta(days=1) - dt.timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })["user"]["contributionsCollection"]

    # Activity: each repo's language mix, weighted by how many commits you made there
    activity = {}
    for item in cc["commitContributionsByRepository"]:
        edges = item["repository"]["languages"]["edges"]
        total = sum(e["size"] for e in edges)
        if not total:
            continue
        for e in edges:
            activity[e["node"]["name"]] = activity.get(e["node"]["name"], 0) + \
                item["contributions"]["totalCount"] * e["size"] / total

    days = [{"date": d["date"], "count": d["contributionCount"],
             "level": LEVELS.get(d["contributionLevel"], 0)}
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return {
        "size": size, "activity": activity, "days": days,
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "reviews": cc["totalPullRequestReviewContributions"],
    }


def demo_data():
    rnd = random.Random(7)
    start = dt.date.today() - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)   # back to a Sunday
    days = []
    for i in range(371):
        d = start + dt.timedelta(days=i)
        if d > dt.date.today():
            break
        c = 0 if rnd.random() < 0.35 else rnd.randint(1, 14)
        lvl = 0 if c == 0 else 1 if c < 3 else 2 if c < 6 else 3 if c < 10 else 4
        days.append({"date": d.isoformat(), "count": c, "level": lvl})
    days[-1]["count"], days[-1]["level"] = 4, 2
    return {
        "size": {"Python": 612000, "TypeScript": 140000, "Go": 96000, "Shell": 41000, "SQL": 22000, "HCL": 9000},
        "activity": {"Python": 520, "Go": 140, "TypeScript": 90, "Shell": 55, "SQL": 31, "HCL": 12},
        "days": days, "commits": 612, "prs": 74, "issues": 19, "reviews": 48,
    }


# ---- SVG helpers ------------------------------------------------------------
def window(w, h, title, body):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}">
  <title>{escape(title)}</title>
  <rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="12" fill="{BG}" stroke="{BORDER}" stroke-width="2"/>
  <path d="M1 13a12 12 0 0 1 12-12h{w - 26}a12 12 0 0 1 12 12v23H1z" fill="{BAR}"/>
  <line x1="1" y1="36" x2="{w - 1}" y2="36" stroke="{BORDER}" stroke-width="1"/>
  <circle cx="24" cy="19" r="5.5" fill="#ec6a5e"/>
  <circle cx="42" cy="19" r="5.5" fill="#f4bf4f"/>
  <circle cx="60" cy="19" r="5.5" fill="#61c554"/>
  <text x="{w / 2}" y="23" text-anchor="middle" font-family="{MONO}" font-size="12" fill="{MUTED}">{escape(title)}</text>
  <g font-family="{MONO}">
{body}
  </g>
</svg>
'''


def language_card(counts, title, note):
    w, h = 440, 268
    items = sorted(((k, v) for k, v in counts.items() if k not in EXCLUDE and v > 0),
                   key=lambda kv: -kv[1])
    total = sum(v for _, v in items)
    rows = []
    if not total:
        rows.append(f'    <text x="24" y="76" font-size="14" fill="{MUTED}">no data yet</text>')
    for i, (name, val) in enumerate(items[:TOP_N]):
        pct = val / total * 100
        y = 74 + i * 30
        color = LANG_COLORS[i % len(LANG_COLORS)]
        label = name if len(name) <= 12 else name[:11] + "…"
        bar_w = max(3.0, pct / 100 * 220)
        rows.append(
            f'    <text x="24" y="{y}" font-size="14" fill="{TEXT}">{escape(label)}</text>\n'
            f'    <rect x="140" y="{y - 9}" width="220" height="8" rx="4" fill="{TRACK}"/>\n'
            f'    <rect x="140" y="{y - 9}" width="{bar_w:.1f}" height="8" rx="4" fill="{color}"/>\n'
            f'    <text x="416" y="{y}" text-anchor="end" font-size="13" fill="{SOFT}">{pct:.1f}%</text>')
    rows.append(f'    <text x="24" y="{h - 16}" font-size="10" fill="{MUTED}">{escape(note)}</text>')
    return window(w, h, title, "\n".join(rows))


def streaks(days):
    days = sorted(days, key=lambda d: d["date"])
    longest = run = 0
    for d in days:
        run = run + 1 if d["count"] > 0 else 0
        longest = max(longest, run)
    current, seq = 0, list(reversed(days))
    if seq and seq[0]["count"] == 0:      # today may not have a contribution yet
        seq = seq[1:]
    for d in seq:
        if d["count"] > 0:
            current += 1
        else:
            break
    return current, longest


def contributions_card(data):
    w, h = 900, 328
    current, longest = streaks(data["days"])
    stats = [("commits", data["commits"], TEXT), ("pull requests", data["prs"], TEXT),
             ("issues", data["issues"], TEXT), ("reviews", data["reviews"], TEXT),
             ("current streak", f"{current}d", ACCENT)]
    parts = []
    for i, (label, value, color) in enumerate(stats):
        x = 40 + i * 172
        parts.append(f'    <text x="{x}" y="88" font-size="30" font-weight="700" fill="{color}">{value}</text>')
        parts.append(f'    <text x="{x}" y="110" font-size="12" fill="{MUTED}">{label}</text>')
    parts.append(f'    <text x="{40 + 4 * 172}" y="128" font-size="11" fill="{MUTED}">longest {longest}d</text>')

    # Calendar heatmap: columns are weeks, rows are Sunday..Saturday
    first = dt.date.fromisoformat(min(d["date"] for d in data["days"]))
    first_sunday = first - dt.timedelta(days=(first.weekday() + 1) % 7)
    cell, gap = 13, 3
    weeks = max(((dt.date.fromisoformat(d["date"]) - first_sunday).days // 7 for d in data["days"]), default=0) + 1
    x0 = (w - (weeks * (cell + gap) - gap)) / 2
    y0 = 158
    for d in data["days"]:
        date = dt.date.fromisoformat(d["date"])
        col = (date - first_sunday).days // 7
        row = (date.weekday() + 1) % 7
        parts.append(
            f'    <rect x="{x0 + col * (cell + gap):.1f}" y="{y0 + row * (cell + gap)}" width="{cell}" height="{cell}" '
            f'rx="2.5" fill="{HEAT[d["level"]]}"><title>{d["date"]}: {d["count"]}</title></rect>')

    ly = y0 + 7 * (cell + gap) + 22
    parts.append(f'    <text x="{w - 40}" y="{ly}" text-anchor="end" font-size="11" fill="{MUTED}">more</text>')
    for i, c in enumerate(HEAT):
        parts.append(f'    <rect x="{w - 40 - 36 - (5 - i) * 16 + 3}" y="{ly - 11}" width="12" height="12" rx="2.5" fill="{c}"/>')
    parts.append(f'    <text x="{w - 40 - 36 - 5 * 16 - 2}" y="{ly}" text-anchor="end" font-size="11" fill="{MUTED}">less</text>')
    parts.append(f'    <text x="40" y="{ly}" font-size="10" fill="{MUTED}">last 12 months · private activity included</text>')
    return window(w, h, "~/contributions", "\n".join(parts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default="harshita-aggarwal")
    ap.add_argument("--out", default="metrics")
    ap.add_argument("--demo", action="store_true", help="use sample data (no token needed)")
    args = ap.parse_args()

    if args.demo:
        data = demo_data()
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            sys.exit("Set GH_TOKEN to a personal access token.")
        data = fetch(token, args.user)

    os.makedirs(args.out, exist_ok=True)
    outputs = {
        "languages-size.svg": language_card(data["size"], "~/languages --by size", "share of code in your repositories"),
        "languages-activity.svg": language_card(data["activity"], "~/languages --by activity", "weighted by commits · last 12 months"),
        "contributions.svg": contributions_card(data),
    }
    for name, svg in outputs.items():
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote", os.path.join(args.out, name))


if __name__ == "__main__":
    main()