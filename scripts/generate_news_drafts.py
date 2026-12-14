#!/usr/bin/env python3
"""
Question-and-answer drafts for TechByDave, every weekday.

Two kinds, same format:
  - "news"  (Tuesday and Thursday, 5:00am): the TWO biggest consumer-tech
    stories of the week. Run by .github/workflows/news-drafts.yml.
  - "guide" (Monday, Wednesday and Friday, about 4am): ONE product people are
    searching for right now, as buying questions (is it worth it, X vs Y,
    should I upgrade). Run by generate_posts.py from deploy.yml.

Each draft goes into drafts/ with a search-friendly headline, tags, a verdict,
and a list of questions for YOU to answer in your own words. Under each
question are the facts the research found, so you don't have to dig. The
sources go at the bottom. There are no shopping or affiliate links.

Nothing goes live on its own. Every question is an "[[ADD YOUR ANSWER: ...]]"
line, and the 9:00am publish step (publish_drafts.py) holds a draft until all
of those lines are replaced with your answers.

Needs ANTHROPIC_API_KEY.
"""

import os
import re
import sys
from pathlib import Path

import anthropic

from generate_posts import (
    DRAFTS_DIR,
    MODEL,
    _clean_sources,
    _single_line,
    _strip_citation_tags,
    _tag_list,
    existing_titles,
    now_local,
    slugify,
)

# Which days each kind runs (Monday=0), how many drafts, and how many web searches.
KINDS = {
    "news":  {"days": {1, 3},    "stories": 2, "searches": 8, "label": "Tuesday and Thursday"},
    "guide": {"days": {0, 2, 4}, "stories": 1, "searches": 5, "label": "Monday, Wednesday and Friday"},
}

def submit_tool(num_stories):
    return {
    "name": "submit_news_drafts",
    "description": "Submit the story drafts once research is done. Call exactly once, as your final action.",
    "input_schema": {
        "type": "object",
        "properties": {
            "stories": {
                "type": "array",
                "description": f"Exactly {num_stories} different stor{'y' if num_stories == 1 else 'ies'}.",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": (
                            "The headline. Under 60 characters, one line, written the way people type it into "
                            "Google: exact product or company name first, then the key fact or question "
                            "(e.g. 'Galaxy S27 Release Date and Price: What We Know'). No puns.")},
                        "snippet": {"type": "string", "description": "Meta description: one sentence under 155 characters that answers the headline."},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "3-5 short lowercase tags (brand, product type, 'news')."},
                        "verdict": {"type": "string", "enum": ["BUY", "WAIT", "SKIP"], "description": "For a reader thinking of buying the product in the story: buy now, wait, or skip."},
                        "verdict_line": {"type": "string", "description": "One sentence under 140 characters: who should buy, wait or skip, and why."},
                        "what_happened": {"type": "string", "description": "2-3 plain sentences of the core news with the key numbers (price, date, specs). Facts only."},
                        "questions": {
                            "type": "array",
                            "description": "5-7 questions readers actually search about this story, in a sensible reading order.",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "heading": {"type": "string", "description": "The question as a '##' heading, phrased like a Google search (e.g. 'How much does the Pixel 11a cost in Canada?')."},
                                    "prompt": {"type": "string", "description": "One line telling Dave what to cover in his answer, e.g. 'Say whether you'd pay this and what you'd buy instead.'"},
                                    "facts": {"type": "array", "items": {"type": "string"}, "description": "2-5 short sourced facts he can use to answer. Each names its source in brackets, e.g. '(The Verge)'."},
                                },
                                "required": ["heading", "prompt", "facts"],
                            },
                        },
                        "sources": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {"name": {"type": "string"}, "url": {"type": "string"}},
                                "required": ["name", "url"],
                            },
                            "description": "Every page the facts came from: site name and full https URL. At least 3, from at least 2 different outlets.",
                        },
                    },
                    "required": ["title", "snippet", "tags", "verdict", "verdict_line", "what_happened", "questions", "sources"],
                },
            }
        },
        "required": ["stories"],
    },
    }


def build_prompt(kind, today, avoid_titles):
    avoid = ""
    if avoid_titles:
        avoid = "The blog already covered these, so pick different stories:\n" + "\n".join(f"- {t}" for t in avoid_titles[-30:]) + "\n\n"
    if kind == "guide":
        return build_guide_prompt(today, avoid)
    NUM_STORIES = KINDS["news"]["stories"]
    MAX_SEARCHES = KINDS["news"]["searches"]
    return f"""You are the research assistant for "TechByDave", a consumer tech blog whose angle is
"Worth it or a waste? Honest gadget verdicts and smarter buys." Today is {today:%A, %B %d, %Y}.

Your job: find the {NUM_STORIES} BIGGEST consumer-tech stories of the past 7 days and prepare a
question-and-answer draft for each. Dave (the editor) writes every answer himself; you supply the
headline, tags, verdict, the questions and the sourced facts he needs.

What counts as big: major launches and openings (a new phone, laptop, console, headset, wearable or
service going on sale or opening pre-orders), confirmed prices and release dates, big price drops,
and announcements people will search for this week. Stick to things readers can buy or will soon be
able to buy. Skip enterprise software, funding rounds, lawsuits and research papers unless they change
what a shopper should do. Pick two DIFFERENT companies or product types.

{avoid}You have {MAX_SEARCHES} web searches. Use the first two to find this week's biggest stories
(for example "biggest tech news this week" and "new gadget launch this week"), then about three per
story for the exact facts: price (US first; Canadian price only if a source states it), release or
opening date, key specs, what changed from the last model, and the best cheaper alternative.

Rules:
- Only state facts your search results confirm. If something is rumoured, say "rumoured" and name who reported it.
- Every fact names its source in brackets.
- The headline is for Google: exact product name first, the key fact or question after, under 60 characters.
- Questions are what real people search: price, release date, "is it worth it", "should I upgrade from X",
  "X vs Y", Canada availability, what's new. 5-7 per story.
- Never write as if you used the product. Never invent quotes.

Research first, then call submit_news_drafts exactly once."""


def build_guide_prompt(today, avoid):
    searches = KINDS["guide"]["searches"]
    return f"""You are the research assistant for "TechByDave", a consumer tech blog whose angle is
"Worth it or a waste? Honest gadget verdicts and smarter buys." Today is {today:%A, %B %d, %Y}.

Your job: pick ONE consumer-tech product that people are searching for right now and prepare a
question-and-answer buying draft about it. Dave (the editor) writes every answer himself; you supply
the headline, tags, verdict, the questions and the sourced facts he needs.

Pick something a small, new site can rank for: a product that just launched or got a price, a big
price drop or deal, or a comparison people are weighing (the new model against last year's or its main
rival). Phones, laptops, tablets, wearables, headphones, smart home, gaming hardware, cameras and
everyday-carry gadgets. Skip enterprise software, funding rounds, lawsuits and research papers.

{avoid}You have {searches} web searches. Plan them like this:
1. What's trending in consumer tech right now, to pick the product.
2. Its exact facts: model name, price (US first), release date, key specs, what changed.
3. Current deals or the best price for it.
4. The best alternatives: a cheaper rival or the older model, with prices and the key differences.
5. Its Canadian price or availability if a source lists it, or the next fact you still need.

Rules:
- Only state facts your search results confirm. If something is rumoured, say "rumoured" and name who reported it.
- Every fact names its source in brackets.
- The headline is for Google: exact product name first, then the question or key fact, under 60
  characters (for example "Pixel 11a vs Pixel 10a: Is It Worth the Upgrade?"). No puns.
- 5-7 questions real buyers search, in a sensible reading order: price and where to buy, what's new,
  "is it worth it", "X vs Y", "should I upgrade from X", the cheaper alternative, Canada availability.
- Never write as if you used the product. Never invent quotes.

Research first, then call submit_news_drafts exactly once, with exactly 1 story."""


def call_claude(prompt, num_stories, max_searches):
    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=12000,
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}, submit_tool(num_stories)],
        messages=[{"role": "user", "content": prompt}],
    )
    call = next((b for b in response.content if b.type == "tool_use" and b.name == "submit_news_drafts"), None)
    if call is None:
        raise RuntimeError(f"Claude didn't call submit_news_drafts (stop_reason={response.stop_reason!r}).")
    stories = call.input.get("stories") or []
    if not stories:
        raise ValueError("No stories returned.")
    return stories[:num_stories]


def clean(text):
    return _single_line(_strip_citation_tags(str(text or "")))


def render_story(story, today, kind):
    title = clean(story["title"])
    slug = slugify(title)
    if not slug:
        raise ValueError("Empty headline.")
    sources = _clean_sources(story.get("sources"))
    if not sources:
        raise ValueError(f"'{title}' has no sources.")

    parts = [
        "[[ADD YOUR HOOK: 2-3 sentences in your own words. Open with the most interesting fact, then say "
        "what you think in one line. What happened: " + clean(story.get("what_happened")) + "]]",
        "[[ADD YOUR PHOTO: an official product image (from the maker's press page) or your own photo or "
        "screenshot, saved in images/. Write it as ![What it shows](../images/your-file.jpg). Delete this "
        "line if you have none.]]",
    ]
    for q in story.get("questions", []):
        heading = clean(q.get("heading")).lstrip("#").strip()
        if not heading:
            continue
        facts = "\n".join(f"- {clean(f)}" for f in q.get("facts", []) if clean(f))
        parts.append(f"## {heading}")
        parts.append(f"[[ADD YOUR ANSWER: {clean(q.get('prompt'))}\nFacts you can use:\n{facts}]]")

    parts.append("## My take")
    parts.append("[[ADD YOUR TAKE: 2-3 sentences. Is it worth it or a waste, and who should buy, wait or skip? "
                 "Change the verdict at the top of this file if you disagree with it. Delete this whole line when done.]]")

    body = "\n\n".join(parts)
    body += "\n\n## Sources\n\n" + "\n".join(f"- [{n}]({u})" for n, u in sources)

    verdict = clean(story.get("verdict")).upper()
    if verdict not in ("BUY", "WAIT", "SKIP"):
        verdict = "WAIT"
    front = "\n".join([
        "---",
        f"title: {title}",
        f"date: {today.isoformat()}",
        f"slug: {slug}",
        f"type: {kind}",
        f"tags: {', '.join(_tag_list(story.get('tags')))}",
        f"snippet: {clean(story.get('snippet'))}",
        f"verdict: {verdict}",
        f"verdict_line: {clean(story.get('verdict_line'))}",
        "---",
    ])
    return slug, front + "\n\n" + body + "\n"


def run(kind):
    cfg = KINDS[kind]
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY is not set.", file=sys.stderr)
        sys.exit(1)
    today = now_local().date()
    force = os.environ.get("FORCE", "").lower() == "true"
    if not force and today.weekday() not in cfg["days"]:
        print(f"No {kind} drafts today: they're written on {cfg['label']}.")
        return
    if not force and any(f"type: {kind}" in f.read_text(errors="ignore") for f in Path(DRAFTS_DIR).glob(f"{today.isoformat()}-*.md")):
        print(f"Today's {kind} draft already exists. Skipping.")
        return

    stories = call_claude(build_prompt(kind, today, existing_titles()), cfg["stories"], cfg["searches"])
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    written = 0
    for story in stories:
        try:
            slug, text = render_story(story, today, kind)
        except ValueError as e:
            print(f"  skipped a story: {e}", file=sys.stderr)
            continue
        path = DRAFTS_DIR / f"{today.isoformat()}-{slug}.md"
        path.write_text(text, encoding="utf-8")
        written += 1
        print(f"  wrote {path}")
    if not written:
        raise RuntimeError("No drafts were written.")
    print(f"Done: {written} {kind} draft(s).")


def main():
    run("news")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"News draft generation failed: {e}", file=sys.stderr)
        sys.exit(1)
