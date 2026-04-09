#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import quote

from playwright.sync_api import sync_playwright

COOKIE_STATE = Path.home() / ".x-content-skill" / "cookies" / "default.json"
X_LISTS_URL = "https://x.com/i/lists"
DEFAULT_LIST_URL = "https://x.com/i/lists/2042141582066118859"
SEARCH_QUERY = '(prompt OR 提示词) (midjourney OR flux OR sdxl OR "stable diffusion") -"writing prompt" -"code prompt" filter:images'
SEARCH_URL = "https://x.com/search?q=" + quote(SEARCH_QUERY) + "&src=typed_query&f=live"

PROMPT_HINTS = {"prompt", "提示词", "midjourney", "stable diffusion", "sdxl", "flux", "dalle", "dall-e"}
NON_IMAGE_HINTS = {"writing prompt", "code prompt", "audio prompt", "music prompt", "story prompt", "chat prompt"}
CREATIVE_HINTS = {"cinematic", "isometric", "surreal", "volumetric", "macro", "editorial", "film grain", "neon", "风格", "电影感", "超现实"}
VISUAL_HINTS = {"before/after", "render", "4k", "8k", "composition", "lighting", "texture", "detail", "效果", "出图", "成片"}


@dataclass
class Scored:
    post: Dict[str, Any]
    heat: float
    creativity: float
    visual: float
    final: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch prompt posts from X list and return prompt + image URLs.")
    parser.add_argument(
        "--list-url",
        default=DEFAULT_LIST_URL,
        help="X list URL. Uses built-in default if not specified.",
    )
    parser.add_argument("--list-name", default="prompt", help="List name keyword used on lists page")
    parser.add_argument("--allow-search-fallback", action="store_true", help="Fallback to search when list is not found")
    parser.add_argument("--headless", action="store_true", help="Run browser in headless mode")
    parser.add_argument("--limit", type=int, default=20, help="Number of latest posts to collect")
    parser.add_argument("--output", default="/tmp/x_prompt_return.md", help="Final return markdown path")
    parser.add_argument("--raw-output", default="/tmp/x_prompt_live_posts.json", help="Raw collected posts JSON path")
    return parser.parse_args()


def n(v: Any) -> float:
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").strip().lower().replace(",", "")
    if not s:
        return 0.0
    m = 1.0
    if s.endswith("k"):
        m = 1000.0
        s = s[:-1]
    elif s.endswith("m"):
        m = 1_000_000.0
        s = s[:-1]
    try:
        return float(s) * m
    except ValueError:
        nums = re.findall(r"\d+(?:\.\d+)?", s)
        return float(nums[0]) * m if nums else 0.0


def norm(v: float, lo: float, hi: float) -> float:
    if math.isclose(lo, hi):
        return 0.0
    return (v - lo) / (hi - lo)


def t(locator) -> str:
    try:
        return locator.inner_text(timeout=500).strip()
    except Exception:
        return ""


def a(locator, key: str) -> str:
    try:
        return (locator.get_attribute(key, timeout=500) or "").strip()
    except Exception:
        return ""


def open_prompt_source(page, list_name: str, list_url: str, allow_search_fallback: bool) -> tuple[str, str]:
    if list_url:
        page.goto(list_url, wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        return "list", page.url

    page.goto(X_LISTS_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    # Prefer visible list card text over href matching to avoid missing list names rendered in nested nodes.
    link_candidates = [
        page.locator('a:has-text("' + list_name + '")'),
        page.locator('[role="link"]:has-text("' + list_name + '")'),
        page.locator('a[href*="/i/lists/"]').filter(has_text=re.compile(list_name, re.IGNORECASE)),
    ]
    link = link_candidates[0].first
    for candidate in link_candidates:
        if candidate.count() > 0:
            link = candidate.first
            break

    try:
        link.wait_for(state="visible", timeout=7000)
        href = a(link, "href")
        link.click(timeout=5000)
        page.wait_for_timeout(2000)
        if href and href.startswith("/"):
            return "list", "https://x.com" + href
        return "list", page.url
    except Exception:
        if not allow_search_fallback:
            raise RuntimeError(
                f"Cannot find list '{list_name}' on {X_LISTS_URL}. "
                "Use --list-url to force a specific list."
            )
        page.goto(SEARCH_URL, wait_until="domcontentloaded")
        page.wait_for_timeout(5000)
        return "search", page.url


def metric(article, key: str) -> str:
    for sel in [
        f'[data-testid="{key}"] span[data-testid="app-text-transition-container"]',
        f'[data-testid="{key}"] span',
        f'button[data-testid="{key}"] span',
    ]:
        v = t(article.locator(sel).first)
        if v:
            return v
    return "0"


def read_posts(page, limit: int = 20) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    idle = 0

    # First-load stabilization for list timelines in headless mode.
    try:
        page.locator('article[data-testid="tweet"]').first.wait_for(state="visible", timeout=12000)
    except Exception:
        page.wait_for_timeout(3000)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

    while len(out) < limit and idle < 8:
        cards = page.locator('article[data-testid="tweet"]').all()
        before = len(out)
        for card in cards:
            link = card.locator('a[href*="/status/"]').first
            url = a(link, "href")
            if not url:
                continue
            if url.startswith("/"):
                url = "https://x.com" + url
            if url in seen:
                continue
            seen.add(url)
            imgs = []
            for img in card.locator('img[src*="twimg.com/media"]').all():
                src = a(img, "src")
                if src and src not in imgs:
                    imgs.append(src)
            out.append(
                {
                    "post_url": url,
                    "author": t(card.locator('div[data-testid="User-Name"] a').first),
                    "post_text": t(card.locator('[data-testid="tweetText"]').first),
                    "media_urls": imgs,
                    "likes": metric(card, "like"),
                    "reposts": metric(card, "retweet"),
                    "replies": metric(card, "reply"),
                    "views": metric(card, "viewCount"),
                    "published_time": a(card.locator("time").first, "datetime"),
                }
            )
            if len(out) >= limit:
                break
        idle = idle + 1 if len(out) == before else 0
        page.mouse.wheel(0, 2600)
        page.wait_for_timeout(1400)
    return out[:limit]


def prompt_text(post: Dict[str, Any]) -> str:
    txt = str(post.get("post_text", "")).strip()
    if not txt:
        return ""
    m = re.search(r"(?:prompt|提示词)\s*[:：]\s*(.+)", txt, flags=re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()
    return txt if any(k in txt.lower() for k in PROMPT_HINTS) else ""


def keep(post: Dict[str, Any], ptxt: str) -> bool:
    if not post.get("media_urls"):
        return False
    hay = f"{post.get('post_text', '')} {ptxt}".lower()
    if any(b in hay for b in NON_IMAGE_HINTS):
        return False
    return any(k in hay for k in PROMPT_HINTS)


def creativity(post: Dict[str, Any], ptxt: str) -> float:
    hay = f"{post.get('post_text', '')} {ptxt}".lower()
    score = 0.45
    if len(ptxt) > 120:
        score += 0.1
    if len(ptxt) > 260:
        score += 0.05
    score += min(0.3, sum(1 for k in CREATIVE_HINTS if k in hay) * 0.05)
    return max(0.0, min(1.0, score))


def visual(post: Dict[str, Any], ptxt: str) -> float:
    hay = f"{post.get('post_text', '')} {ptxt}".lower()
    score = 0.4 + min(0.2, len(post.get("media_urls", [])) * 0.05)
    score += min(0.35, sum(1 for k in VISUAL_HINTS if k in hay) * 0.06)
    return max(0.0, min(1.0, score))


def heat_scores(posts: List[Dict[str, Any]]) -> List[float]:
    ls = [n(p.get("likes")) for p in posts]
    rs = [n(p.get("reposts")) for p in posts]
    cs = [n(p.get("replies")) for p in posts]
    vs = [n(p.get("views")) for p in posts]
    l0, l1 = min(ls, default=0), max(ls, default=0)
    r0, r1 = min(rs, default=0), max(rs, default=0)
    c0, c1 = min(cs, default=0), max(cs, default=0)
    v0, v1 = min(vs, default=0), max(vs, default=0)
    out = []
    for p in posts:
        s = (
            norm(n(p.get("likes")), l0, l1) * 0.30
            + norm(n(p.get("reposts")), r0, r1) * 0.25
            + norm(n(p.get("replies")), c0, c1) * 0.15
            + norm(n(p.get("views")), v0, v1) * 0.30
        )
        out.append(max(0.0, min(1.0, s)))
    return out


def style_hint(txt: str) -> str:
    t = txt.lower()
    if "cinematic" in t or "电影" in t:
        return "电影感"
    if "isometric" in t:
        return "等距风"
    if "retro" in t or "vintage" in t:
        return "复古风"
    if "anime" in t or "cartoon" in t:
        return "动漫风"
    if "realistic" in t or "photoreal" in t:
        return "写实风"
    return "通用图像风格"


def short(txt: str, nmax: int = 160) -> str:
    s = re.sub(r"\s+", " ", txt.strip())
    return s if len(s) <= nmax else s[: nmax - 1] + "…"


def difficulty(ptxt: str) -> str:
    if len(ptxt) < 120:
        return "低"
    if len(ptxt) < 260:
        return "中"
    return "高"


def build_xlx_output(top: List[Scored], source_url: str) -> str:
    lines = [
        "<<<X_PROMPT_RESULT_START>>>",
        "# Prompt 与图片效果",
        "",
        f"来源：{source_url}",
        "",
    ]
    for i, s in enumerate(top, start=1):
        p = s.post
        ptxt = str(p.get("_prompt_text", "")).strip()
        media_urls = p.get("media_urls") or []
        lines.append(f"## {i}")
        lines.append("Prompt：")
        lines.append("```text")
        lines.append(ptxt)
        lines.append("```")
        lines.append("图片效果：")
        for idx, url in enumerate(media_urls, start=1):
            lines.append(f"- ![effect-{i}-{idx}]({url})")
        lines.append("")
    lines.append("<<<X_PROMPT_RESULT_END>>>")
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    args = parse_args()
    if not COOKIE_STATE.exists():
        raise RuntimeError(f"Missing cookie state: {COOKIE_STATE}")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=args.headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(storage_state=str(COOKIE_STATE), viewport={"width": 1440, "height": 960})
        page = context.new_page()

        source, source_url = open_prompt_source(
            page,
            list_name=args.list_name,
            list_url=args.list_url,
            allow_search_fallback=args.allow_search_fallback,
        )
        posts = read_posts(page, args.limit)

        browser.close()

    Path(args.raw_output).write_text(
        json.dumps({"source": source, "source_url": source_url, "posts": posts}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    kept: List[Dict[str, Any]] = []
    for post in posts:
        ptxt = prompt_text(post)
        if not ptxt:
            continue
        if not keep(post, ptxt):
            continue
        post["_prompt_text"] = ptxt
        kept.append(post)

    if not kept:
        report = (
            "<<<X_PROMPT_RESULT_START>>>\n"
            + "# Prompt 与图片效果\n\n"
            + f"来源：{source_url}\n\n"
            + "未找到满足条件的图片 Prompt 帖子。\n"
            + "<<<X_PROMPT_RESULT_END>>>\n"
        )
        Path(args.output).write_text(report, encoding="utf-8")
        return

    hs = heat_scores(kept)
    scored: List[Scored] = []
    for i, post in enumerate(kept):
        ptxt = str(post.get("_prompt_text", ""))
        c = creativity(post, ptxt)
        v = visual(post, ptxt)
        h = hs[i]
        f = h * 0.50 + c * 0.30 + v * 0.20
        scored.append(Scored(post=post, heat=h, creativity=c, visual=v, final=f))

    top = sorted(scored, key=lambda x: x.final, reverse=True)[:3]
    report = build_xlx_output(top, source_url)
    Path(args.output).write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
