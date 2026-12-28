#!/usr/bin/env python3
"""
TechByDave Weekly: the Sunday newsletter, sent through Kit.

Kit holds your subscribers, sends the email, and adds the unsubscribe link.

Every Sunday morning (when the workflow runs):
  1. finds posts in posts/ dated or published in the last 7 days, keeps the
     newest five, plus any verdict you re-checked this week (a "check:" line
     in a post's front matter), and this Sunday's issue file,
     newsletter/YYYY-MM-DD.md, if you wrote one (see newsletter/TEMPLATE.md).
     Exits quietly if there's nothing at all,
  2. skips if this week's issue was already created in Kit,
  3. creates a Kit broadcast to ALL your subscribers, scheduled to send
     15 minutes from now. Each story shows its verdict (worth it, wait, skip).

The time of day is controlled by the cron lines in the workflow, not here.

Standard library only. Environment variables:
  KIT_API_KEY   Your Kit V4 API key (GitHub secret)   [required]
  SITE_URL      default "https://techbydave.com"
  DRY_RUN       "true" = check the key and print the email, send nothing
  FORCE         "true" = ignore the duplicate check
  DIGEST_DATE   override "today" for testing (YYYY-MM-DD)
"""

import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

API = "https://api.kit.com/v4"
TIMEZONE = "America/Toronto"
SEND_DELAY_MINUTES = 15
SITE_URL = (os.environ.get("SITE_URL", "").strip() or "https://techbydave.com").rstrip("/")
KIT_API_KEY = os.environ.get("KIT_API_KEY", "").strip()
DRY_RUN = os.environ.get("DRY_RUN", "").lower() == "true"
FORCE = os.environ.get("FORCE", "").lower() == "true"
POSTS_DIR = Path("posts")

NOW_LOCAL = datetime.now(ZoneInfo(TIMEZONE))
TODAY = os.environ.get("DIGEST_DATE", "").strip() or NOW_LOCAL.strftime("%Y-%m-%d")
WEEK_START = (datetime.strptime(TODAY, "%Y-%m-%d") - timedelta(days=6)).strftime("%Y-%m-%d")
MAX_STORIES = 5


def fail(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def kit(path, method="GET", body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("X-Kit-Api-Key", KIT_API_KEY)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path} -> {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}")


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower().strip()).strip("-")


def parse_frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            fm[k.strip().lower()] = v.strip().strip('"').strip("'")
    return fm, m.group(2)


def find_weeks_posts():
    posts = []
    if not POSTS_DIR.exists():
        fail(f"posts folder not found (cwd: {os.getcwd()})")
    for f in sorted(POSTS_DIR.glob("*.md")):
        fm, body = parse_frontmatter(f.read_text(encoding="utf-8"))
        # Posts dated this week AND posts that went live this week (a draft you
        # edited and published late still makes it in).
        days = {fm.get("date", "")[:10], fm.get("published", "")[:10]} - {""}
        if not any(WEEK_START <= d <= TODAY for d in days):
            continue
        title = fm.get("title") or f.stem
        slug = fm.get("slug") or slugify(title)
        excerpt = fm.get("snippet") or fm.get("excerpt") or ""
        if not excerpt:
            for line in body.splitlines():
                line = line.strip()
                if line and not line.startswith(("#", "!", "[[", "*As an Amazon")):
                    excerpt = line[:180] + ("…" if len(line) > 180 else "")
                    break
        posts.append({
            "title": title,
            "url": f"{SITE_URL}/posts/{slug}.html",
            "excerpt": excerpt,
            "image": post_image(fm, body),
            "tag": (fm.get("tags") or "").split(",")[0].strip(),
            "verdict": (fm.get("verdict") or "").strip().upper(),
            "verdict_line": fm.get("verdict_line") or "",
            "sort": max(days),
        })
    # Newest post first, so it becomes the email's lead story and subject line.
    posts.sort(key=lambda p: p["sort"], reverse=True)
    return posts[:MAX_STORIES]


CHECK_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s*\|\s*(BUY|WAIT|SKIP)\s*(?:\|\s*(.*))?$", re.I)
PRICE_RE = re.compile(r"(?:C?\$|US\$)\s?\d[\d,]*(?:\.\d{2})?")


def find_weeks_checks():
    """Verdicts you re-checked this week: a 'check: YYYY-MM-DD | BUY | note' line."""
    out = []
    for f in sorted(POSTS_DIR.glob("*.md")):
        fm, _ = parse_frontmatter(f.read_text(encoding="utf-8"))
        m = CHECK_RE.match(fm.get("check", ""))
        if not m or not (WEEK_START <= m.group(1) <= TODAY):
            continue
        title = fm.get("title") or f.stem
        price = fm.get("price") or (PRICE_RE.search(title).group(0) if PRICE_RE.search(title) else "")
        out.append({
            "title": title,
            "url": f"{SITE_URL}/posts/{fm.get('slug') or slugify(title)}.html",
            "then": (fm.get("verdict") or "").strip().upper(),
            "then_date": fm.get("date", "")[:10],
            "price": price,
            "now": m.group(2).upper(),
            "note": (m.group(3) or "").strip(),
            "checked": m.group(1),
        })
    out.sort(key=lambda c: c["checked"], reverse=True)
    return out


def load_issue():
    """newsletter/<this Sunday>.md: your desk note, a reader question and a deal.
    Sections start with '## Desk', '## Question', '## Deal'. Anything left
    blank (or still in [[brackets]]) is skipped."""
    path = Path("newsletter") / f"{TODAY}.md"
    if not path.exists():
        return {}
    secs, cur = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        h = re.match(r"^##\s+(\w+)", line)
        if h:
            cur = h.group(1).lower(); secs[cur] = []
        elif cur and not line.strip().startswith("<!--"):
            secs[cur].append(line)
    def clean(lines):
        t = "\n".join(lines).strip()
        return "" if not t or "[[" in t else t
    def fields(text):
        d, last = {}, None
        for ln in text.splitlines():
            m = re.match(r"^\s*([A-Za-z ]+):\s*(.*)$", ln)
            if m and m.group(1).strip().lower() in ("asked by", "q", "a", "item", "price", "link", "why"):
                last = m.group(1).strip().lower(); d[last] = m.group(2).strip()
            elif last and ln.strip():
                d[last] += " " + ln.strip()
        return d
    issue = {}
    desk = clean(secs.get("desk", []))
    if desk:
        issue["desk"] = [p.strip() for p in re.split(r"\n\s*\n", desk) if p.strip()]
    q = fields(clean(secs.get("question", [])))
    if q.get("q") and q.get("a"):
        issue["question"] = q
    d = fields(clean(secs.get("deal", [])))
    if d.get("item") and d.get("link", "").startswith("http"):
        issue["deal"] = d
    return issue


# ---------------------------------------------------------------------------
# The email. Same colours and type as the website (dark theme). Email apps
# ignore most modern CSS, so this is plain tables with inline styles.
# ---------------------------------------------------------------------------

SITE_NAME = "TechByDave"
SOCIALS = [
    ("Instagram", "https://www.instagram.com/techby_dave"),
    ("X", "https://x.com/techby_dave"),
    ("YouTube", "https://www.youtube.com/@techby_dave"),
    ("TikTok", "https://www.tiktok.com/@techby_dave"),
    ("Pinterest", "https://ca.pinterest.com/techby_dave/"),
]

# Brass Awning look: lunar silver page, white card, midnight navy header and footer bands.
BG, PANEL, LINE = "#eceef2", "#ffffff", "#dfe2e8"
INK, INK_SOFT, MUTE = "#0a1124", "#4a5266", "#8a93a4"
TRAIL, BEACON, ON_BEACON = "#2a3a68", "#0a1124", "#ffffff"
NAVY, SILVER = "#0a1124", "#c6ccd6"
LUNAR = "linear-gradient(135deg,#ffffff 0%,#d9dee6 28%,#f4f6f9 46%,#b3bac7 72%,#eef1f5 100%)"
# No quotes in these lists: they sit inside style='...' attributes.
DISPLAY = "Fraunces,Georgia,Times New Roman,serif"
TEXT = "Source Serif 4,Georgia,Times New Roman,serif"
UI = "Geist,Segoe UI,Helvetica,Arial,sans-serif"
# Mail apps that load web fonts (Apple Mail, iOS) get the site's own fonts; others fall back.
FONT_FACE = ("<style>@font-face{font-family:Fraunces;src:url(https://techbydave.com/fonts/fraunces.woff) format('woff');font-weight:500 800}"
             "@font-face{font-family:'Source Serif 4';src:url(https://techbydave.com/fonts/source-serif-4.woff) format('woff');font-weight:400 700}"
             "@font-face{font-family:Geist;src:url(https://techbydave.com/fonts/geist.woff) format('woff');font-weight:100 900}</style>")


def esc(s):
    return html.escape(s or "", quote=True)


def image_url(path):
    """'photo.jpg', 'images/photo.jpg' or a full URL -> full URL on the site."""
    path = (path or "").strip().strip('"').strip("'")
    if not path:
        return ""
    if path.startswith(("http://", "https://")):
        return path
    for lead in ("./", "/", "images/"):
        while path.startswith(lead):
            path = path[len(lead):]
    return f"{SITE_URL}/images/{urllib.parse.quote(path)}"


def post_image(fm, body):
    if fm.get("image"):
        return image_url(fm["image"])
    m = re.search(r"!\[[^\]]*\]\(([^)\s]+)\)", body)
    return image_url(m.group(1)) if m else ""


def kicker(text):
    return (f"<div style='font:600 12px/1 {UI};letter-spacing:1.5px;text-transform:uppercase;"
            f"color:{TRAIL};margin:0 0 10px'>{esc(text)}</div>") if text else ""


def picture(p, radius=14):
    if not p["image"]:
        return ""
    return (f"<a href='{esc(p['url'])}' style='text-decoration:none'>"
            f"<img src='{esc(p['image'])}' alt='{esc(p['title'])}' width='536' "
            f"style='display:block;width:100%;max-width:536px;height:auto;border:1px solid {LINE};"
            f"border-radius:{radius}px;margin:0 0 18px'></a>")


VERDICTS = {"BUY": ("Worth it", "#12825a"), "WAIT": ("Wait", "#2a3a68"), "SKIP": ("Skip", "#c43d3d")}


def verdict(p):
    if p["verdict"] not in VERDICTS:
        return ""
    word, color = VERDICTS[p["verdict"]]
    line = (f" <span style='color:{INK_SOFT};font:400 15px/1.5 {TEXT}'>{esc(p['verdict_line'])}</span>"
            if p["verdict_line"] else "")
    return (f"<p style='margin:0 0 14px;font:700 14px/1.5 {UI};color:{color}'>"
            f"<span style='display:inline-block;border:1px solid {color};border-radius:99px;padding:3px 10px;margin-right:6px'>"
            f"My verdict: {word}</span>{line}</p>")


def lead_story(p, label=""):
    return (
        f"<tr><td style='padding:28px 32px 8px'>"
        + picture(p)
        + kicker(label or p["tag"])
        + f"<a href='{esc(p['url'])}' style='text-decoration:none;color:{INK}'>"
          f"<h1 style='margin:0 0 12px;font:700 30px/1.1 {DISPLAY};letter-spacing:-0.5px;color:{INK}'>"
          f"{esc(p['title'])}</h1></a>"
        + (f"<p style='margin:0 0 22px;font:400 18px/1.55 {TEXT};color:{INK_SOFT}'>{esc(p['excerpt'])}</p>"
           if p["excerpt"] else "")
        + verdict(p)
        + f"<table role='presentation' cellpadding='0' cellspacing='0' border='0'><tr>"
          f"<td style='background:{BEACON};border-radius:99px'>"
          f"<a href='{esc(p['url'])}' style='display:inline-block;padding:12px 22px;font:700 15px/1 {UI};"
          f"color:{ON_BEACON};text-decoration:none'>Read the story &rarr;</a></td></tr></table>"
        + "</td></tr>"
    )


def more_story(p):
    return (
        f"<tr><td style='padding:0 32px'><div style='border-top:1px solid {LINE};height:1px;line-height:1px'>&nbsp;</div></td></tr>"
        f"<tr><td style='padding:24px 32px 22px'>"
        + picture(p, 12)
        + kicker(p["tag"])
        + f"<a href='{esc(p['url'])}' style='text-decoration:none;color:{INK}'>"
          f"<h2 style='margin:0 0 8px;font:700 22px/1.2 {DISPLAY};letter-spacing:-0.3px;color:{INK}'>"
          f"{esc(p['title'])}</h2></a>"
        + (f"<p style='margin:0 0 10px;font:400 16px/1.55 {TEXT};color:{INK_SOFT}'>{esc(p['excerpt'])}</p>"
           if p["excerpt"] else "")
        + verdict(p)
        + f"<a href='{esc(p['url'])}' style='font:600 14px/1 {UI};color:{TRAIL};text-decoration:none'>"
          f"Read more &rarr;</a></td></tr>"
    )


def section_head(label, title=""):
    return (f"<tr><td style='padding:0 32px'><div style='border-top:1px solid {LINE};height:1px;line-height:1px'>&nbsp;</div></td></tr>"
            f"<tr><td style='padding:26px 32px 4px'>" + kicker(label)
            + (f"<h2 style='margin:0 0 6px;font:700 22px/1.2 {DISPLAY};letter-spacing:-0.3px;color:{INK}'>{esc(title)}</h2>" if title else "")
            + "</td></tr>")


def chip(word):
    if word not in VERDICTS:
        return ""
    label, color = VERDICTS[word]
    return (f"<span style='display:inline-block;font:700 12px/1 {UI};letter-spacing:1px;color:#ffffff;"
            f"background:{color};border-radius:99px;padding:5px 9px'>{esc(label.upper())}</span>")


def verdict_check(c):
    same = c["now"] == c["then"]
    headline = "Still holds" if same else f"I changed my mind: now {VERDICTS[c['now']][0].lower()}"
    when = ""
    try:
        when = f" on {datetime.strptime(c['then_date'], '%Y-%m-%d'):%B} {int(c['then_date'][8:])}"
    except ValueError:
        pass
    said = f"I said {VERDICTS.get(c['then'], ('?',))[0].lower()}" + (f" at {c['price']}" if c["price"] else "") + when + "."
    return (
        section_head("Verdict check", headline)
        + f"<tr><td style='padding:6px 32px 24px'>"
          f"<a href='{esc(c['url'])}' style='font:700 17px/1.35 {DISPLAY};color:{INK};text-decoration:none'>{esc(c['title'])}</a>"
          f"<table role='presentation' cellpadding='0' cellspacing='0' border='0' style='margin:14px 0 12px'><tr>"
          f"<td style='font:600 12px/1 {UI};color:{MUTE};padding-right:8px'>THEN</td><td>{chip(c['then'])}</td>"
          f"<td style='font:700 16px/1 {DISPLAY};color:{MUTE};padding:0 12px'>&rarr;</td>"
          f"<td style='font:600 12px/1 {UI};color:{MUTE};padding-right:8px'>NOW</td><td>{chip(c['now'])}</td></tr></table>"
          f"<p style='margin:0 0 10px;font:400 16px/1.55 {TEXT};color:{INK_SOFT}'>{esc(said)} {esc(c['note'])}</p>"
          f"<a href='{esc(SITE_URL)}/verdicts.html' style='font:600 14px/1 {UI};color:{TRAIL};text-decoration:none'>"
          f"See every call I've made &rarr;</a></td></tr>"
    )


def quick_verdicts(posts):
    rows = "".join(
        f"<tr><td style='padding:14px 0;border-top:1px solid {LINE};vertical-align:top;width:86px'>{chip(p['verdict'])}</td>"
        f"<td style='padding:14px 0;border-top:1px solid {LINE};vertical-align:top'>"
        f"<a href='{esc(p['url'])}' style='font:700 16px/1.35 {DISPLAY};color:{INK};text-decoration:none'>{esc(p['title'])}</a>"
        + (f"<div style='margin-top:5px;font:400 15px/1.5 {TEXT};color:{INK_SOFT}'>{esc(p['verdict_line'] or p['excerpt'])}</div>")
        + "</td></tr>" for p in posts)
    return (section_head("60-second verdicts", "The rest of the week, fast")
            + f"<tr><td style='padding:4px 32px 22px'><table role='presentation' width='100%' cellpadding='0' cellspacing='0' border='0'>{rows}</table></td></tr>")


def deal_block(d):
    return (
        section_head("A deal that's actually good", d["item"])
        + f"<tr><td style='padding:6px 32px 24px'>"
        + (f"<p style='margin:0 0 10px;font:700 20px/1.2 {DISPLAY};color:{BEACON}'>{esc(d.get('price', ''))}</p>" if d.get("price") else "")
        + (f"<p style='margin:0 0 16px;font:400 16px/1.55 {TEXT};color:{INK_SOFT}'>{esc(d.get('why', ''))}</p>" if d.get("why") else "")
        + f"<a href='{esc(d['link'])}' style='display:inline-block;padding:11px 20px;border:1px solid {BEACON};border-radius:99px;"
          f"font:700 14px/1 {UI};color:{BEACON};text-decoration:none'>See the deal &rarr;</a></td></tr>"
    )


def question_block(q):
    who = f" from {q['asked by']}" if q.get("asked by") else ""
    return (
        section_head("Ask Dave", f"A question{who}")
        + f"<tr><td style='padding:6px 32px 8px'>"
          f"<p style='margin:0 0 14px;padding:14px 16px;border-left:3px solid {TRAIL};background:{BG};border-radius:0 12px 12px 0;"
          f"font:italic 400 17px/1.5 {TEXT};color:{INK}'>{esc(q['q'])}</p>"
          f"<p style='margin:0 0 8px;font:400 16px/1.6 {TEXT};color:{INK_SOFT}'>{esc(q['a'])}</p></td></tr>"
    )


def ask_box():
    return (f"<tr><td style='padding:14px 32px 24px'><div style='padding:16px 18px;border:1px dashed {LINE};border-radius:14px;"
            f"font:400 15px/1.55 {TEXT};color:{INK_SOFT}'><b style='font-family:{DISPLAY};color:{INK}'>Thinking of buying something?</b> "
            f"Hit reply and tell me what it is. I answer one reader question every Sunday.</div></td></tr>")


def desk_block(paras):
    body = "".join(f"<p style='margin:0 0 12px;font:400 17px/1.6 {TEXT};color:{INK_SOFT}'>{esc(p)}</p>" for p in paras)
    return (section_head("From Dave's desk")
            + f"<tr><td style='padding:4px 32px 10px'>{body}"
              f"<p style='margin:4px 0 0;font:700 15px/1 {UI};color:{INK}'>Dave</p></td></tr>")


def week_label():
    a = datetime.strptime(WEEK_START, "%Y-%m-%d"); b = datetime.strptime(TODAY, "%Y-%m-%d")
    first = f"{a:%B} {a.day}" if a.month != b.month else f"{a:%B} {a.day}"
    last = f"{b.day}" if a.month == b.month else f"{b:%B} {b.day}"
    return f"The week of {first} to {last}, {b.year}"


def build_html(posts, checks=None, issue=None):
    socials = " &nbsp;&middot;&nbsp; ".join(
        f"<a href='{esc(u)}' style='color:#c6ccd6;text-decoration:none'>{esc(n)}</a>" for n, u in SOCIALS)
    checks, issue = checks or [], issue or {}
    parts = []
    if posts:
        parts.append(lead_story(posts[0], "The big call"))
    if checks:
        parts.append(verdict_check(checks[0]))
    if len(posts) > 1:
        parts.append(quick_verdicts(posts[1:]))
    if issue.get("deal"):
        parts.append(deal_block(issue["deal"]))
    if issue.get("question"):
        parts.append(question_block(issue["question"]))
    parts.append(ask_box())
    if issue.get("desk"):
        parts.append(desk_block(issue["desk"]))
    sections = "\n  ".join(parts)
    bits = (["the week's biggest call"] if posts else []) + (["a verdict I went back and checked"] if checks else []) \
        + (["the rest of the week in 60 seconds"] if len(posts) > 1 else [])
    intro = "Hey, it's Dave. Inside: " + (", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0]) + "."
    return f"""{FONT_FACE}<div style="margin:0;padding:24px 0;background:{BG}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{BG}">
<tr><td align="center" style="padding:0 12px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"
       style="width:100%;max-width:600px;background:{PANEL};border-radius:28px;overflow:hidden">
  <tr><td style="padding:28px 32px 26px;background:{NAVY}">
    <table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
      <td style="vertical-align:middle;padding-right:12px"><a href="{esc(SITE_URL)}/newsletter.html"><img src="{esc(SITE_URL)}/email-logo.png" width="40" height="40" alt="TechByDave" style="display:block;width:40px;height:40px;border:0"></a></td>
      <td style="vertical-align:middle;font:600 13px/1.3 {UI};color:{SILVER}">{esc(week_label())}</td>
    </tr></table>
    <a href="{esc(SITE_URL)}/newsletter.html" style="text-decoration:none">
      <div style="margin:22px 0 0;font:650 34px/1.05 {DISPLAY};letter-spacing:-0.5px;color:#ffffff">TechByDave <span style="color:#8a93a4">Weekly</span></div>
    </a>
    <p style="margin:12px 0 0;font:400 16px/1.55 {TEXT};color:{SILVER}">{esc(intro)}</p>
  </td></tr>
  {sections}
  <tr><td style="height:24px;line-height:24px">&nbsp;</td></tr>
  <tr><td style="padding:24px 32px 28px;background:{NAVY};font:500 14px/1.7 {UI};color:#a8b0bd">
    <a href="{esc(SITE_URL)}/" style="color:#ffffff;text-decoration:none;font-weight:700">{SITE_NAME}</a>
    &nbsp;&middot;&nbsp; <a href="{esc(SITE_URL)}/" style="color:{SILVER};text-decoration:none">{esc(SITE_URL.split('//')[-1])}</a><br>
    {socials}<br>
    <span style="font-size:13px;color:#8a93a4">You're getting TechByDave Weekly because you subscribed at {esc(SITE_URL.split('//')[-1])}. See you next Sunday.</span>
  </td></tr>
</table>
</td></tr>
</table>
</div>"""


def already_created(subject):
    data = kit("/broadcasts?per_page=50")
    return any((b or {}).get("subject") == subject for b in data.get("broadcasts", []))


def main():
    if not KIT_API_KEY:
        fail("KIT_API_KEY is not set.")

    posts = find_weeks_posts()
    checks = find_weeks_checks()
    issue = load_issue()
    if not posts and not checks:
        print(f"No posts or re-checked verdicts from {WEEK_START} to {TODAY}. Nothing to send.")
        return

    if posts:
        subject = f"TechByDave Weekly: {posts[0]['title']}"
        preview = posts[0]["excerpt"][:140]
    else:
        c = checks[0]
        subject = f"TechByDave Weekly: I re-checked my {VERDICTS[c['then']][0].lower()} call on {c['title']}"
        preview = (c["note"] or "A verdict I went back and checked.")[:140]
    send_at = (datetime.now(timezone.utc) + timedelta(minutes=SEND_DELAY_MINUTES)).strftime("%Y-%m-%dT%H:%M:%SZ")

    if DRY_RUN:
        acct = kit("/account")  # proves the API key works
        print(f"DRY RUN: Kit key OK ({json.dumps(acct)[:120]}).")
        print(f"Would send '{subject}' with {len(posts)} post(s) at {send_at}:")
        for p in posts:
            print(f"  - {p['title']}  {p['url']}")
        print(f"  re-checks: {len(checks)}, issue file sections: {sorted(issue) or 'none'}")
        Path("digest-preview.html").write_text(build_html(posts, checks, issue), encoding="utf-8")
        print("Saved the email to digest-preview.html so you can open it in a browser.")
        return

    if not FORCE and already_created(subject):
        print("This week's issue was already created. Skipping.")
        return

    result = kit("/broadcasts", method="POST", body={
        "subject": subject,
        "preview_text": preview,
        "content": build_html(posts, checks, issue),
        "description": f"TechByDave Weekly {TODAY}",
        "public": False,
        "send_at": send_at,
    })
    bid = (result.get("broadcast") or {}).get("id")
    print(f"Created Kit broadcast {bid}: '{subject}', {len(posts)} post(s), scheduled for {send_at}.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"Weekly newsletter failed: {e}", file=sys.stderr)
        sys.exit(1)
