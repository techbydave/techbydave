#!/usr/bin/env python3
"""
Monday, Wednesday and Friday drafts for TechByDave.

At about 4am Toronto time on Mondays, Wednesdays and Fridays this writes ONE
question-and-answer draft into drafts/, in the same format as the Tuesday and
Thursday news drafts: a search-friendly headline, tags, a verdict, and a list
of questions for YOU to answer in your own words, with sourced facts under
each one. You write the post; the research is done for you.

Monday/Wednesday/Friday drafts are buying questions about one product people
are searching for right now (is it worth it, X vs Y, should I upgrade).
Tuesday/Thursday drafts cover the week's two biggest news stories.
Both are written by generate_news_drafts.py; this file runs the Mon/Wed/Fri
one and holds the small helpers both share.

Nothing goes live on its own: the 9:00am publish step (publish_drafts.py)
holds a draft until every "[[ADD YOUR ...]]" line is replaced with your words.

Run by .github/workflows/deploy.yml. Needs ANTHROPIC_API_KEY (GitHub secret).
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ---- Config ----------------------------------------------------------------

POSTS_DIR = Path("posts")
DRAFTS_DIR = Path("drafts")  # new drafts land here until you answer them and they're published
TIMEZONE = "America/Toronto"

# The model that researches the drafts.
MODEL = "claude-sonnet-5-5"


# ---- Helpers shared with generate_news_drafts.py ---------------------------

def now_local():
    return datetime.now(ZoneInfo(TIMEZONE))


def slugify(text: str) -> str:
    # Same rules as build.py's slugify, so links always match.
    return re.sub(r"[^a-z0-9]+", "-", text.lower().strip()).strip("-")


def existing_titles() -> list[str]:
    titles = []
    files = []
    for d in (POSTS_DIR, DRAFTS_DIR):
        if d.exists():
            files += list(d.glob("*.md"))
    for f in sorted(files, key=lambda p: p.name)[-45:]:
        text = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'^title:\s*"?(.+?)"?\s*$', text, re.MULTILINE)
        if m:
            titles.append(m.group(1))
    return titles


def _tag_list(raw) -> list:
    """Tags as a clean list, even if the model sent them as a string ('["a","b"]' or 'a, b')."""
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (ValueError, TypeError):
            raw = raw.split(",")
    if not isinstance(raw, list):
        raw = [raw]
    out = []
    for t in raw:
        t = re.sub(r'[\[\]"\']', "", str(t)).strip()
        if t and t.lower() not in [o.lower() for o in out]:
            out.append(t)
    return out[:6]


def _strip_citation_tags(text: str) -> str:
    text = re.sub(r"<cite[^>]*>", "", text)
    return re.sub(r"</cite>", "", text)


def _clean_sources(sources):
    out = []
    for s in sources or []:
        url = str(s.get("url", "")).strip()
        name = re.sub(r"[\[\]]", "", " ".join(str(s.get("name", "source")).split()))
        if url.startswith("https://") or url.startswith("http://"):
            out.append((name or "source", url))
    return out


def _single_line(text: str) -> str:
    return " ".join(text.split())


# ---- Monday / Wednesday / Friday run -----------------------------------------

def main():
    from generate_news_drafts import run
    run("guide")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Draft generation failed: {e}", file=sys.stderr)
        sys.exit(1)
