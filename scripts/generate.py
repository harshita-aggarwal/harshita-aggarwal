#!/usr/bin/env python3
"""Draw your whole GitHub profile as ONE terminal-style SVG.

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

# ---- Edit these: the text shown in the terminal -----------------------------
NAME = "Harshita Aggarwal"
ROLE = "Backend Developer"
FOCUS = "Python  ·  AWS  ·  DevOps  ·  Open Source"
NOW = "AI Content Agent"            # e.g. "building a payments API in Python". Leave empty to hide this line.
HOST = "harshita@backend: ~"

# Languages to leave out of the charts. Edit freely.
EXCLUDE = {"Jupyter Notebook", "Dockerfile", "Makefile"}

# ---- Palette ----------------------------------------------------------------
BG, BORDER, BAR, PANE = "#141a23", "#303a4b", "#1b2330", "#10151c"
TEXT, SOFT, MUTED = "#e6edf3", "#9aa7bb", "#7d8aa0"
ACCENT, TRACK = "#2dd4bf", "#222b3a"
LANG_COLORS = ["#2dd4bf", "#f4bf4f", "#6cb6ff", "#b392f0", "#ec6a5e", "#61c554", "#f0a8c4", "#8aa0b8"]
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace"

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
    days, burst = [], 0
    for i in range(371):
        d = start + dt.timedelta(days=i)
        if d > dt.date.today():
            break
        if burst == 0 and rnd.random() < 0.05:
            burst = rnd.randint(2, 8)
        c = rnd.randint(1, 9) if burst > 0 else (1 if rnd.random() < 0.06 else 0)
        burst = max(0, burst - 1)
        days.append({"date": d.isoformat(), "count": c, "level": 0})
    for d in days[-3:]:
        d["count"] = max(d["count"], 2)
    return {
        "size": {"JavaScript": 66.67, "TypeScript": 15.08, "Go": 7.96, "MDX": 3.47,
                 "CSS": 3.37, "HTML": 2.07, "Python": 1.37},
        "activity": {"JavaScript": 39.33, "TSX": 29.12, "Go": 23.95, "TypeScript": 6.64, "Python": 0.96},
        "days": days, "commits": 154, "prs": 4, "issues": 0, "reviews": 0,
    }


# ---- Helpers ------------------------------------------------------------------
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


def top_languages(counts, n):
    """Return [(name, percent)] for the n biggest languages (percent of all included)."""
    items = sorted(((k, v) for k, v in counts.items() if k not in EXCLUDE and v > 0),
                   key=lambda kv: -kv[1])
    total = sum(v for _, v in items)
    return [(k, v / total * 100) for k, v in items[:n]] if total else []


def short(name, limit):
    return name if len(name) <= limit else name[:limit - 1] + "…"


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


def weekly_totals(days):
    first = min(dt.date.fromisoformat(d["date"]) for d in days)
    first_sunday = first - dt.timedelta(days=(first.weekday() + 1) % 7)
    totals = {}
    for d in days:
        idx = (dt.date.fromisoformat(d["date"]) - first_sunday).days // 7
        totals[idx] = totals.get(idx, 0) + d["count"]
    return [totals.get(i, 0) for i in range(max(totals) + 1)][-53:]


def cmd(x, y, command, comment=None, size=18):
    extra = f'<tspan fill="{MUTED}" dx="1.2em"># {escape(comment)}</tspan>' if comment else ""
    return (f'    <text x="{x}" y="{y}" font-size="{size}"><tspan fill="{ACCENT}">~ $</tspan>'
            f'<tspan fill="{TEXT}" dx="0.6em">{escape(command)}</tspan>{extra}</text>')


# ---- The one terminal window -------------------------------------------------
def terminal_svg(data):
    w = 900
    L = []

    # Top: who am I
    y = 84
    L.append(cmd(40, y, "whoami"))
    y += 44
    L.append(f'    <text x="40" y="{y}" font-size="28" font-weight="700" fill="{TEXT}">{escape(NAME)}'
             f'<tspan fill="{ACCENT}" font-weight="400" dx="0.6em">· {escape(ROLE)}</tspan></text>')
    y += 44
    L.append(cmd(40, y, "cat focus.txt"))
    y += 32
    L.append(f'    <text x="40" y="{y}" font-size="18" fill="{SOFT}" xml:space="preserve">{escape(FOCUS)}</text>')
    if NOW.strip():
        y += 44
        L.append(cmd(40, y, "cat now.txt"))
        y += 32
        L.append(f'    <text x="40" y="{y}" font-size="18" fill="{SOFT}">{escape(NOW)}</text>')
    y0 = y + 56                       # baseline of the first "stats" command

    # Right: preview pane for `languages --by commits`
    act = top_languages(data["activity"], 8)
    px, pw = 540, 320
    top = y0 - 22
    ph = 72 + max(len(act) - 1, 1) * 30 + 50        # pane height fits its rows
    L.append(f'    <rect x="{px}" y="{top}" width="{pw}" height="{ph}" rx="8" fill="{PANE}" stroke="{BORDER}" stroke-width="1.5"/>')
    L.append(f'    <text x="{px + 20}" y="{top + 26}" font-size="12" fill="{SOFT}">languages --by commits</text>')
    L.append(f'    <line x1="{px + 1}" y1="{top + 40}" x2="{px + pw - 1}" y2="{top + 40}" stroke="{BORDER}" stroke-width="1"/>')
    if not act:
        L.append(f'    <text x="{px + 20}" y="{top + 76}" font-size="14" fill="{MUTED}">no data yet</text>')
    for i, (name, pct) in enumerate(act):
        ry = top + 72 + i * 30
        color = LANG_COLORS[i % len(LANG_COLORS)]
        bar_w = max(3.0, pct / 100 * 120)
        L.append(
            f'    <text x="{px + 20}" y="{ry}" font-size="14" fill="{TEXT}">{escape(short(name, 10))}</text>\n'
            f'    <rect x="{px + 124}" y="{ry - 9}" width="120" height="8" rx="4" fill="{TRACK}"/>\n'
            f'    <rect x="{px + 124}" y="{ry - 9}" width="{bar_w:.1f}" height="8" rx="4" fill="{color}"/>\n'
            f'    <text x="{px + pw - 20}" y="{ry}" text-anchor="end" font-size="13" fill="{SOFT}">{pct:.1f}%</text>')
    L.append(f'    <text x="{px + 20}" y="{top + ph - 16}" font-size="10" fill="{MUTED}">last 12 months · weighted by commits</text>')

    # Left: commands
    L.append(cmd(40, y0, "languages --by commits", "preview →", size=16))

    L.append(cmd(40, y0 + 50, "languages --by size", size=16))
    sizes = top_languages(data["size"], 6)
    L.append('    <defs><clipPath id="sizeclip"><rect x="40" y="%d" width="440" height="10" rx="5"/></clipPath></defs>' % (y0 + 66))
    L.append(f'    <rect x="40" y="{y0 + 66}" width="440" height="10" rx="5" fill="{TRACK}"/>')
    x = 40.0
    segs = []
    for i, (name, pct) in enumerate(sizes):
        seg = pct / 100 * 440
        segs.append(f'<rect x="{x:.1f}" y="{y0 + 66}" width="{seg + 0.5:.1f}" height="10" fill="{LANG_COLORS[i % len(LANG_COLORS)]}"/>')
        x += seg
    L.append('    <g clip-path="url(#sizeclip)">' + "".join(segs) + '</g>')
    for i, (name, pct) in enumerate(sizes):
        lx = 40 + (i % 3) * 150
        ly = y0 + 100 + (i // 3) * 22
        L.append(f'    <text x="{lx}" y="{ly}" font-size="13"><tspan fill="{LANG_COLORS[i % len(LANG_COLORS)]}">●</tspan>'
                 f'<tspan fill="{TEXT}" dx="0.5em">{escape(short(name, 10))}</tspan>'
                 f'<tspan fill="{MUTED}" dx="0.5em">{pct:.0f}%</tspan></text>')

    L.append(cmd(40, y0 + 172, "activity --year", "weekly", size=16))
    current, longest = streaks(data["days"])
    stats = [("commits", f'{data["commits"]:,}', TEXT), ("PRs", f'{data["prs"]:,}', TEXT),
             ("issues", f'{data["issues"]:,}', TEXT), ("reviews", f'{data["reviews"]:,}', TEXT),
             ("streak", f"{current}d", ACCENT)]
    for i, (label, value, color) in enumerate(stats):
        sx = 40 + i * 92
        L.append(f'    <text x="{sx}" y="{y0 + 212}" font-size="26" font-weight="700" fill="{color}">{value}</text>')
        L.append(f'    <text x="{sx}" y="{y0 + 230}" font-size="11" fill="{MUTED}">{label}</text>')
    L.append(f'    <text x="{40 + 4 * 92}" y="{y0 + 244}" font-size="10" fill="{MUTED}">best {longest}d</text>')

    weeks = weekly_totals(data["days"])
    mx = max(weeks) if weeks else 0
    step = 440 / max(len(weeks), 1)
    base = y0 + 296
    for i, v in enumerate(weeks):
        hgt = max(2.0, v / mx * 36) if mx else 2.0
        L.append(f'    <rect x="{40 + i * step:.1f}" y="{base - hgt:.1f}" width="{step - 1.6:.1f}" height="{hgt:.1f}" '
                 f'rx="1.5" fill="{ACCENT if v else TRACK}"><title>{v}</title></rect>')

    # Final prompt with a blinking cursor
    py = y0 + 336
    L.append(f'    <text x="40" y="{py}" font-size="18"><tspan fill="{ACCENT}">~ $</tspan></text>')
    L.append(f'    <rect x="84" y="{py - 15}" width="10" height="20" fill="{ACCENT}">'
             f'<animate attributeName="opacity" values="1;0" dur="1.2s" calcMode="discrete" repeatCount="indefinite"/></rect>')

    return window(w, py + 30, HOST, "\n".join(L))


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
    path = os.path.join(args.out, "terminal.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write(terminal_svg(data))
    print("wrote", path)


if __name__ == "__main__":
    main()