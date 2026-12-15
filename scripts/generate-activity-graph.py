#!/usr/bin/env python3
"""Draw activity-graph.svg: contributions per day for the last 30 days.

Source 1 (preferred): GraphQL contributionsCollection (public calendar,
aggregate daily counts only).
Source 2 (fallback): REST public events (PushEvent commit counts).
Only aggregate numbers are written. No repository names, no external
references, no fonts to load. Python 3 standard library only.

Usage: generate-activity-graph.py USER OUTPUT.svg   (token in GITHUB_TOKEN)
"""
import datetime as dt
import json
import os
import sys
import urllib.request

DAYS = 30
API = "https://api.github.com"


def call(url, data=None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-activity-graph",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def from_graphql(user, days):
    query = (
        "query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){"
        "contributionsCollection(from:$f,to:$t){contributionCalendar{"
        "weeks{contributionDays{date contributionCount}}}}}}"
    )
    start = dt.datetime.combine(days[0], dt.time.min, dt.timezone.utc)
    end = dt.datetime.combine(days[-1], dt.time.max, dt.timezone.utc)
    body = json.dumps({
        "query": query,
        "variables": {
            "u": user,
            "f": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "t": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    }).encode()
    res = call(API + "/graphql", body)
    if res.get("errors") or not res.get("data", {}).get("user"):
        raise RuntimeError("graphql unavailable")
    cal = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    counts = {}
    for week in cal["weeks"]:
        for d in week["contributionDays"]:
            counts[d["date"]] = d["contributionCount"]
    return [counts.get(d.isoformat(), 0) for d in days]


def from_events(user, days):
    counts = {d.isoformat(): 0 for d in days}
    for page in (1, 2, 3):
        events = call("%s/users/%s/events/public?per_page=100&page=%d" % (API, user, page))
        if not events:
            break
        for ev in events:
            day = ev["created_at"][:10]
            if day in counts:
                n = len(ev.get("payload", {}).get("commits", [])) if ev["type"] == "PushEvent" else 1
                counts[day] += max(n, 1)
    return [counts[d.isoformat()] for d in days]


def render(days, values, source):
    w, h = 800, 300
    left, right, top, bottom = 50, 20, 50, 50
    pw, ph = w - left - right, h - top - bottom
    ymax = max(max(values), 1)
    step = pw / (len(values) - 1)
    pts = [(left + i * step, top + ph - v / ymax * ph) for i, v in enumerate(values)]
    line = " ".join("%.1f,%.1f" % p for p in pts)
    area = "%.1f,%d %s %.1f,%d" % (pts[0][0], top + ph, line, pts[-1][0], top + ph)
    font = "font-family=\"-apple-system,Segoe UI,Helvetica,Arial,sans-serif\" fill=\"#8b949e\" font-size=\"11\""
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-labelledby="t d">' % (w, h, w, h),
        "<title id=\"t\">Contribution activity, last %d days</title>" % len(values),
        "<desc id=\"d\">Daily contributions from %s to %s, total %d (%s).</desc>" % (days[0], days[-1], sum(values), source),
        '<rect width="100%" height="100%" rx="8" fill="#0d1117"/>',
        '<text x="%d" y="30" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="14" fill="#c9d1d9">Contributions, last %d days (total %d)</text>' % (left, len(values), sum(values)),
    ]
    for i in range(5):
        y = top + ph - i * ph / 4
        out.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#21262d"/>' % (left, y, w - right, y))
        out.append('<text x="%d" y="%.1f" text-anchor="end" %s>%d</text>' % (left - 6, y + 4, font, round(ymax * i / 4)))
    for i in range(0, len(days), 5):
        out.append('<text x="%.1f" y="%d" text-anchor="middle" %s>%s</text>' % (pts[i][0], h - 28, font, days[i].strftime("%b %d")))
    out.append('<polygon points="%s" fill="#58a6ff" fill-opacity="0.15"/>' % area)
    out.append('<polyline points="%s" fill="none" stroke="#58a6ff" stroke-width="2" stroke-linejoin="round"/>' % line)
    for x, y in pts:
        out.append('<circle cx="%.1f" cy="%.1f" r="2.5" fill="#58a6ff"/>' % (x, y))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    user, path = sys.argv[1], sys.argv[2]
    today = dt.datetime.now(dt.timezone.utc).date()
    days = [today - dt.timedelta(days=i) for i in range(DAYS - 1, -1, -1)]
    try:
        values, source = from_graphql(user, days), "contribution calendar"
    except Exception as exc:
        print("GraphQL calendar unavailable (%s); falling back to public events" % exc, file=sys.stderr)
        values, source = from_events(user, days), "public events fallback"
    print("source: " + source, file=sys.stderr)
    with open(path, "w", encoding="utf-8") as f:
        f.write(render(days, values, source))


if __name__ == "__main__":
    main()
