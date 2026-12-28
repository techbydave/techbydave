#!/usr/bin/env python3
"""
Video scripts for TechByDave, shown on the dashboard's Scripts page.

Two kinds:
  - "week":   every Monday, five scripts for Monday to Friday about the week's biggest
              consumer-tech stories (researched with web search), tied to blog posts where they fit.
  - "post":   one script for a blog post when it goes live (the publish job calls this), or for any
              post you pick on the dashboard.

Scripts are saved as JSON in video-scripts/ (week/<monday>.json, posts/<slug>.json) plus an index.json
the dashboard reads. Every script has the hook, timed lines (what to say, what's on screen, which shot),
caption keywords, title options, hashtags, a pinned comment and a description.

Usage:
  python scripts/generate_video_scripts.py week            # this week's five (skips if already made)
  python scripts/generate_video_scripts.py recent          # posts that went live in the last 3 days
  python scripts/generate_video_scripts.py post <slug>     # one post (remakes it)
Set FORCE=true to remake this week's scripts. Needs ANTHROPIC_API_KEY.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import anthropic

from generate_posts import MODEL, POSTS_DIR, _single_line, _strip_citation_tags, now_local

OUT = Path("video-scripts")
SITE = "https://techbydave.com"
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

STYLE = """TechByDave is Dave's tech channel (Toronto): "Worth it or a waste?" honest buy / wait / skip verdicts on
gadgets, deals and cheaper alternatives. Short vertical videos (TikTok, Reels, Shorts, X), 35-60 seconds.
Dave films on-camera Shorts of himself; faceless Shorts use B-roll, screenshots and big on-screen text.

How every script must work:
- First 1.5 seconds = the payoff in one sentence, with the key number or claim on screen. Never "hey guys".
- Spoken like a real person: short sentences, contractions, one idea per line. No hype words
  ("game-changer", "insane", "revolutionary"). Honest, a little dry, helpful.
- A change on screen every 2-3 seconds (cut, zoom, text pop, B-roll, photo).
- On-screen text is 1-5 words; caption keywords are the words to highlight in the captions
  (prices, numbers, product names, BUY/WAIT/SKIP).
- End with the verdict (BUY / WAIT / SKIP and who it's for), then a short call to action
  ("Full breakdown on techbydave.com" or a question for the comments). Make the last line lead back into
  the first so the video loops.
- Only use facts from the research or the blog post. Prices in USD unless the source is Canadian; say which.
- Never claim Dave tested something he hasn't. For news, say what was announced and what it means."""

SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Working title of the video, under 70 characters."},
        "format": {"type": "string", "enum": ["On-camera Short", "Faceless Short", "On-camera or faceless Short"]},
        "length_seconds": {"type": "integer"},
        "topic": {"type": "string", "description": "The product or story, in a few words."},
        "verdict": {"type": "string", "enum": ["BUY", "WAIT", "SKIP", "NONE"]},
        "hook": {"type": "string", "description": "The first line, said in the first 1.5 seconds."},
        "lines": {
            "type": "array",
            "description": "The whole script in order, 6-14 lines, including the hook as the first line.",
            "items": {
                "type": "object",
                "properties": {
                    "time": {"type": "string", "description": "Like 0-2s"},
                    "say": {"type": "string", "description": "Exactly what Dave says."},
                    "on_screen": {"type": "string", "description": "Big text on screen, 1-5 words, or empty."},
                    "shot": {"type": "string", "description": "Shot or B-roll: talking head, close-up of the product, screenshot of the price, etc."},
                },
                "required": ["time", "say", "on_screen", "shot"],
            },
        },
        "caption_keywords": {"type": "array", "items": {"type": "string"}},
        "title_options": {"type": "array", "items": {"type": "string"}, "description": "3 titles for TikTok/YouTube, under 60 characters."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "4-6 hashtags without #, including techbydave."},
        "pinned_comment": {"type": "string"},
        "description": {"type": "string", "description": "2-3 sentences for the YouTube/TikTok description."},
        "post_slug": {"type": "string", "description": "Slug of the matching TechByDave blog post, or empty."},
        "sources": {"type": "array", "items": {"type": "string"}, "description": "Source names (and URLs if known)."},
    },
    "required": ["title", "format", "length_seconds", "topic", "verdict", "hook", "lines", "caption_keywords",
                 "title_options", "hashtags", "pinned_comment", "description", "post_slug", "sources"],
}


def submit_tool(n):
    return {
        "name": "submit_scripts",
        "description": f"Submit exactly {n} finished script{'s' if n > 1 else ''}. Call once, as your final action.",
        "input_schema": {"type": "object", "properties": {"scripts": {"type": "array", "items": SCRIPT_SCHEMA}}, "required": ["scripts"]},
    }


def clean(v):
    if isinstance(v, str):
        return _single_line(_strip_citation_tags(v))
    if isinstance(v, list):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    return v


def frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    out = {}
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip().lower()] = v.strip().strip("\"'")
    return out, text[m.end():] if m else text


def posts():
    out = []
    for f in sorted(POSTS_DIR.glob("*.md")):
        fm, body = frontmatter(f.read_text(encoding="utf-8"))
        slug = fm.get("slug") or re.sub(r"^\d{4}-\d{2}-\d{2}-", "", f.stem)
        out.append({"file": f, "slug": slug, "title": fm.get("title", slug), "date": fm.get("date", ""),
                    "published": fm.get("published", ""), "verdict": fm.get("verdict", ""), "body": body})
    return out


def _scripts_from(use):
    raw = use.input.get("scripts") if isinstance(use.input, dict) else None
    if isinstance(raw, str):  # sometimes the list arrives as JSON text
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = []
    if isinstance(raw, dict):
        raw = [raw]
    return [clean(s) for s in (raw or []) if isinstance(s, dict) and s.get("lines")]


def call(prompt, n, searches=0):
    client = anthropic.Anthropic()
    tools = [submit_tool(n)]
    if searches:
        tools.insert(0, {"type": "web_search_20250305", "name": "web_search", "max_uses": searches})
    messages = [{"role": "user", "content": prompt}]
    for attempt in range(3):
        with client.messages.stream(model=MODEL, max_tokens=32000, tools=tools, messages=messages) as st:
            r = st.get_final_message()
        use = next((b for b in r.content if b.type == "tool_use" and b.name == "submit_scripts"), None)
        scripts = _scripts_from(use) if use else []
        if len(scripts) >= n:
            return scripts[:n]
        print(f"Attempt {attempt + 1}: got {len(scripts)} of {n} scripts (stop_reason={r.stop_reason!r}).")
        messages.append({"role": "assistant", "content": r.content})
        if use:
            messages.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": use.id, "is_error": True,
                "content": f"That had {len(scripts)} complete scripts. Call submit_scripts again with exactly {n} complete scripts "
                           "in the scripts array (a real JSON array of objects, each with its lines). No more searching."}]})
        else:
            messages.append({"role": "user", "content": f"Now call submit_scripts with exactly {n} complete scripts. No more searching."})
    raise RuntimeError(f"Expected {n} scripts after 3 tries.")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_index():
    items = []
    for f in sorted((OUT / "week").glob("*.json"), reverse=True)[:12]:
        d = json.loads(f.read_text(encoding="utf-8"))
        items.append({"kind": "week", "id": f.stem, "file": f"week/{f.name}", "week_of": d.get("week_of"), "made": d.get("made"),
                      "titles": [s.get("title") for s in d.get("scripts", [])]})
    for f in sorted((OUT / "posts").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:60]:
        d = json.loads(f.read_text(encoding="utf-8"))
        s = (d.get("scripts") or [{}])[0]
        items.append({"kind": "post", "id": f.stem, "file": f"posts/{f.name}", "made": d.get("made"), "post_title": d.get("post_title"),
                      "post_url": d.get("post_url"), "titles": [s.get("title")]})
    posts_sorted = sorted([i for i in items if i["kind"] == "post"], key=lambda i: i.get("made") or "", reverse=True)
    save(OUT / "index.json", {"updated": now_local().isoformat(timespec="seconds"),
                              "weeks": [i for i in items if i["kind"] == "week"], "posts": posts_sorted})


def for_post(p):
    body = re.sub(r"\[\[ADD YOUR [A-Z ]+:.*?\]\]", "", p["body"], flags=re.S)[:14000]
    prompt = f"""{STYLE}

Write ONE short-video script based on this TechByDave blog post, which just went live at
{SITE}/posts/{p['slug']}.html. Use only what the post says (Dave wrote the answers himself, so keep his opinions
and his verdict). post_slug is "{p['slug']}".

Title: {p['title']}
Verdict: {p['verdict'] or 'none'}

{body}

Call submit_scripts with exactly 1 script."""
    s = call(prompt, 1)[0]
    s["post_slug"] = p["slug"]
    data = {"kind": "post", "made": now_local().isoformat(timespec="seconds"), "post_title": p["title"],
            "post_url": f"{SITE}/posts/{p['slug']}.html", "scripts": [s]}
    save(OUT / "posts" / f"{p['slug']}.json", data)
    print(f"Script for {p['slug']}: {s['title']}")


def week():
    today = now_local().date()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:  # made on the weekend: plan next week
        monday += timedelta(days=7)
    path = OUT / "week" / f"{monday.isoformat()}.json"
    if path.exists() and os.environ.get("FORCE", "").lower() != "true":
        print(f"{path} already exists; set FORCE=true to remake it.")
        return
    recent = [p for p in posts() if p["date"] >= (today - timedelta(days=21)).isoformat()]
    post_list = "\n".join(f"- {p['title']} (verdict {p['verdict'] or 'none'}) -> slug {p['slug']}" for p in recent[-15:]) or "(none)"
    prompt = f"""{STYLE}

Plan and write FIVE short-video scripts for the week of {monday:%B %d, %Y}, one for each weekday (Monday to Friday,
in that order). Research the biggest consumer-tech stories and deals of the past 7 days with web search:
launches, price drops, leaks people are searching for, "is it worth it" questions. Mix the formats: at least two
on-camera (Dave talking to camera), at least one faceless. Monday should be the strongest story of the week.

Where a story matches one of Dave's recent blog posts, tie the script to it (set post_slug and end with
"Full breakdown on techbydave.com"):
{post_list}

Call submit_scripts with exactly 5 scripts, Monday first."""
    scripts = call(prompt, 5, searches=10)
    for d, s in zip(DAYS, scripts):
        s["day"] = d
    save(path, {"kind": "week", "week_of": monday.isoformat(), "made": now_local().isoformat(timespec="seconds"), "scripts": scripts})
    print(f"Wrote {path}: " + " | ".join(s["title"] for s in scripts))


def recent():
    cutoff = now_local() - timedelta(days=3)
    done = {f.stem for f in (OUT / "posts").glob("*.json")}
    todo = []
    for p in posts():
        if p["slug"] in done:
            continue
        when = None
        try:
            when = datetime.fromisoformat(p["published"]) if p["published"] else None
        except ValueError:
            when = None
        if when and when >= cutoff:
            todo.append(p)
    if not todo:
        print("No new posts need a script.")
    for p in todo[:4]:
        try:
            for_post(p)
        except Exception as e:  # one bad post shouldn't stop the others
            print(f"Couldn't script {p['slug']}: {e}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "week"
    if mode == "week":
        week()
    elif mode == "recent":
        recent()
    elif mode == "post":
        slug = (sys.argv[2] if len(sys.argv) > 2 else "").strip()
        match = next((p for p in posts() if p["slug"] == slug), None)
        if not match:
            raise SystemExit(f"No post with slug '{slug}'.")
        for_post(match)
    else:
        raise SystemExit(f"Unknown mode '{mode}'. Use week, recent or post <slug>.")
    write_index()


if __name__ == "__main__":
    main()
