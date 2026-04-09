#!/usr/bin/env python3
"""Run live X prompt workflow end-to-end.

Workflow:
1) Open X and ensure logged in via stored cookie state.
2) Navigate to Lists and open the list whose title includes "prompt".
3) Read latest tweets from the list, collect up to 20.
4) Keep image-prompt posts only.
5) Rank and output top 3 as markdown report.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

COOKIE_STATE = Path.home() / ".x-content-skill" / "cookies" / "default.json"
X_HOME_URL = "https://x.com/home"
X_LISTS_URL = "https://x.com/i/lists"

PROMPT_HINTS = {
    "prompt",
    "提示词",
    "midjourney",
    "stable diffusion",
    "sdxl",
    "flux",
    "dalle",
    "dall-e",
    "negative prompt",
}
NON_IMAGE_HINTS = {
    "code prompt",
    "coding prompt",
    "audio prompt",
    "music prompt",
    "writing prompt",
    "story prompt",
    "chat prompt",
    "sql prompt",
}
CREATIVE_HINTS = {
    "cinematic",
    "hyperreal",
    "isometric",
    "surreal",
    "volumetric",
    "bokeh",
    "low poly",
    "macro",
    "editorial",
    "film grain",
    "double exposure",
    "neon",
    "style",
    "风格",
    "电影感",
    "超现实",
}
VISUAL_HINTS = {
    "before/after",
    "before after",
    "result",
    "render",
    "4k",
    "8k",
    "composition",
    "lighting",
    "texture",
    "detail",
    "效果",
    "出图",
    "成片",
}


@dataclass
class ScoredPost:
    post: Dict[str, Any]
    heat_score: float
    creativity_score: float
    visual_score: float
    final_score: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run live X prompt top3 workflow")
    parser.add_argument("--output", default="/tmp/x_prompt_live_report.md")
    parser.add_argument("--dump-json", default="/tmp/x_prompt_live_posts.json")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--list-keyword", default="prompt")
    parser.add_argument("--max-posts", type=int, default=20)
    return parser.parse_args()


def to_number(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().lower().replace(",", "")
    if not s:
        return 0.0
    mul = 1.0
    if s.endswith("k"):
        mul = 1000.0
        s = s[:-1]
    elif s.endswith("m"):
        mul = 1_000_000.0
        s = s[:-1]
    elif s.endswith("b"):
        mul = 1_000_000_000.0
        s = s[:-1]
    try:
        return float(s) * mul
    except ValueError:
        nums = re.findall(r"\d+(?:\.\d+)?", s)
        return float(nums[0]) * mul if nums else 0.0


def normalize(v: float, lo: float, hi: float) -> float:
    if math.isclose(lo, hi):
        return 0.0
    return (v - lo) / (hi - lo)


def text_or_empty(locator) -> str:
    try:
        return locator.inner_text(timeout=500).strip()
    except Exception:
        return ""


def attr_or_empty(locator, attr: str) -> str:
    try:
        return (locator.get_attribute(attr, timeout=500) or "").strip()
    except Exception:
        return ""


def ensure_logged_in(page) -> None:
    page.goto(X_HOME_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    url = page.url
    if "login" in url or "flow" in url:
        raise RuntimeError(
            f"X login required. Current URL: {url}. Please run login with content-base first."
        )


def open_prompt_list(page, keyword: str) -> str:
    page.goto(X_LISTS_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)

    list_link = page.locator('a[href*="/i/lists/"]').filter(
        has_text=re.compile(keyword, re.IGNORECASE)
    ).first

    try:
        list_link.wait_for(state="visible", timeout=12000)
        href = attr_or_empty(list_link, "href")
        list_link.click(timeout=5000)
        page.wait_for_timeout(2000)
        return href or page.url
    except PlaywrightTimeoutError:
        raise RuntimeError(
            f"Cannot find list with keyword '{keyword}' on {X_LISTS_URL}."
        )


def extract_metric(article, testid: str) -> str:
    candidates = [
        f'[data-testid="{testid}"] span[data-testid="app-text-transition-container"]',
        f'[data-testid="{testid}"] span',
        f'button[data-testid="{testid}"] span',
    ]
    for sel in candidates:
        txt = text_or_empty(article.locator(sel).first)
        if txt:
            return txt
    return "0"


def extract_post(article) -> Optional[Dict[str, Any]]:
    url_loc = article.locator('a[href*="/status/"]').first
    post_url = attr_or_empty(url_loc, "href")
    if not post_url:
        return None
    if post_url.startswith("/"):
        post_url = "https://x.com" + post_url

    author = text_or_empty(article.locator('div[data-testid="User-Name"] a').first)
    post_text = text_or_empty(article.locator('[data-testid="tweetText"]').first)

    image_urls: List[str] = []
    imgs = article.locator('img[src*="twimg.com/media"]').all()
    for img in imgs:
        src = attr_or_empty(img, "src")
        if src and src not in image_urls:
            image_urls.append(src)

    replies = extract_metric(article, "reply")
    reposts = extract_metric(article, "retweet")
    likes = extract_metric(article, "like")
    views = extract_metric(article, "viewCount")

    time_iso = attr_or_empty(article.locator("time").first, "datetime")

    return {
        "author": author,
        "published_time": time_iso,
        "post_text": post_text,
        "media_urls": image_urls,
        "likes": likes,
        "reposts": reposts,
        "replies": replies,
        "views": views,
        "post_url": post_url,
    }


def collect_latest_posts(page, max_posts: int) -> List[Dict[str, Any]]:
    seen_urls = set()
    posts: List[Dict[str, Any]] = []

    idle_rounds = 0
    while len(posts) < max_posts and idle_rounds < 8:
        articles = page.locator('article[data-testid="tweet"]').all()
        before = len(posts)

        for art in articles:
            post = extract_post(art)
            if not post:
                continue
            if post["post_url"] in seen_urls:
                continue
            seen_urls.add(post["post_url"])
            posts.append(post)
            if len(posts) >= max_posts:
                break

        if len(posts) == before:
            idle_rounds += 1
        else:
            idle_rounds = 0

        page.mouse.wheel(0, 2600)
        page.wait_for_timeout(1400)

    return posts[:max_posts]


def extract_prompt_text(post: Dict[str, Any]) -> str:
    text = str(post.get("post_text", "")).strip()
    if not text:
        return ""
    m = re.search(r"(?:prompt|提示词)\s*[:：]\s*(.+)", text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()
    return text if any(h in text.lower() for h in PROMPT_HINTS) else ""


def is_image_prompt(post: Dict[str, Any], prompt_text: str) -> bool:
    media_urls = post.get("media_urls") or []
    if not isinstance(media_urls, list) or not media_urls:
        return False
    hay = f"{post.get('post_text', '')} {prompt_text}".lower()
    if any(bad in hay for bad in NON_IMAGE_HINTS):
        return False
    return any(k in hay for k in PROMPT_HINTS)


def creativity_score(post: Dict[str, Any], prompt_text: str) -> float:
    hay = f"{prompt_text} {post.get('post_text', '')}".lower()
    score = 0.45
    if len(prompt_text) > 120:
        score += 0.1
    if len(prompt_text) > 260:
        score += 0.05
    score += min(0.3, sum(1 for h in CREATIVE_HINTS if h in hay) * 0.05)
    return max(0.0, min(1.0, score))


def visual_score(post: Dict[str, Any], prompt_text: str) -> float:
    hay = f"{prompt_text} {post.get('post_text', '')}".lower()
    score = 0.4
    score += min(0.2, len(post.get("media_urls", [])) * 0.05)
    score += min(0.35, sum(1 for h in VISUAL_HINTS if h in hay) * 0.06)
    return max(0.0, min(1.0, score))


def compute_heat_scores(posts: List[Dict[str, Any]]) -> List[float]:
    likes = [to_number(p.get("likes")) for p in posts]
    reposts = [to_number(p.get("reposts")) for p in posts]
    replies = [to_number(p.get("replies")) for p in posts]
    views = [to_number(p.get("views")) for p in posts]

    l0, l1 = min(likes, default=0.0), max(likes, default=0.0)
    r0, r1 = min(reposts, default=0.0), max(reposts, default=0.0)
    c0, c1 = min(replies, default=0.0), max(replies, default=0.0)
    v0, v1 = min(views, default=0.0), max(views, default=0.0)

    out = []
    for p in posts:
        s = (
            normalize(to_number(p.get("likes")), l0, l1) * 0.30
            + normalize(to_number(p.get("reposts")), r0, r1) * 0.25
            + normalize(to_number(p.get("replies")), c0, c1) * 0.15
            + normalize(to_number(p.get("views")), v0, v1) * 0.30
        )
        out.append(max(0.0, min(1.0, s)))
    return out


def short(text: str, max_len: int = 160) -> str:
    t = re.sub(r"\s+", " ", text.strip())
    if len(t) <= max_len:
        return t
    return t[: max_len - 1] + "…"


def difficulty(prompt_text: str) -> str:
    n = len(prompt_text)
    if n < 120:
        return "低"
    if n < 260:
        return "中"
    return "高"


def style_hint(text: str) -> str:
    t = text.lower()
    if "cinematic" in t or "电影" in t:
        return "电影感"
    if "isometric" in t:
        return "等距风"
    if "vintage" in t or "retro" in t:
        return "复古风"
    if "anime" in t or "cartoon" in t:
        return "动漫风"
    if "realistic" in t or "photoreal" in t:
        return "写实风"
    return "通用图像风格"


def build_report(top3: List[ScoredPost], scanned_total: int, list_url: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines: List[str] = []
    lines.append("# 今日 Prompt 热帖观察（仅图片 Prompt）")
    lines.append("")
    lines.append(f"扫描时间：{now}")
    lines.append(f"数据范围：Prompt 列表最新 {scanned_total} 条")
    lines.append(f"列表地址：{list_url}")
    lines.append(f"入选数量：{len(top3)}")
    lines.append("")

    for idx, item in enumerate(top3, start=1):
        p = item.post
        prompt_text = str(p.get("_prompt_text", ""))
        full = f"{prompt_text} {p.get('post_text', '')}"
        lines.append(f"## TOP {idx}")
        lines.append(f"- 链接：{p.get('post_url', '')}")
        lines.append(f"- 作者：{p.get('author', '')}")
        lines.append(f"- Prompt 摘要：{short(prompt_text, 180)}")
        lines.append(f"- 效果摘要：{short(p.get('post_text', ''), 150)}")
        lines.append(f"- 图片效果点评：视觉完成度{item.visual_score:.2f}，风格表达清晰，适合复用。")
        lines.append(f"- 适用风格：{style_hint(full)}")
        lines.append(f"- 复现难度：{difficulty(prompt_text)}")
        lines.append(
            "- 流量："
            + f"{to_number(p.get('likes')):.0f} / {to_number(p.get('reposts')):.0f} / "
            + f"{to_number(p.get('replies')):.0f} / {to_number(p.get('views')):.0f}"
        )
        lines.append(
            "- 入选理由："
            + f"综合分{item.final_score:.3f}（热度{item.heat_score:.2f} / 创意{item.creativity_score:.2f} / 视觉{item.visual_score:.2f}）。"
        )
        lines.append("- 可复用建议：保留主体与镜头描述，替换场景、材质和光照参数生成变体。")
        lines.append("")

    lines.append("## 可直接复用模板")
    lines.append("- 主题：<主体> + <场景> + <镜头语言>")
    lines.append("- Prompt：A <style> image of <subject> in <scene>, <composition>, <lighting>, highly detailed, 4k")
    lines.append("- 参数建议：补充风格词、镜头词、光照词；逐步微调权重")
    lines.append("- 负面约束：blurry, low quality, deformed hands, extra limbs, artifacts")
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    args = parse_args()

    if not COOKIE_STATE.exists():
        raise RuntimeError(
            f"Missing cookie state: {COOKIE_STATE}. Run login/check-login in content-base first."
        )

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=args.headless,
            args=["--disable-blink-features=AutomationControlled", "--no-first-run"],
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 960},
            storage_state=str(COOKIE_STATE),
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )

        page = context.new_page()
        ensure_logged_in(page)
        list_url = open_prompt_list(page, args.list_keyword)
        posts = collect_latest_posts(page, args.max_posts)

        browser.close()

    Path(args.dump_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.dump_json).write_text(
        json.dumps({"list_url": list_url, "posts": posts}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Image-prompt filtering
    candidates: List[Dict[str, Any]] = []
    for post in posts:
        prompt_text = extract_prompt_text(post)
        if not prompt_text:
            continue
        if not is_image_prompt(post, prompt_text):
            continue
        post["_prompt_text"] = prompt_text
        candidates.append(post)

    if not candidates:
        report = (
            "# 今日 Prompt 热帖观察（仅图片 Prompt）\n\n"
            + f"扫描时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
            + f"数据范围：Prompt 列表最新 {len(posts)} 条\n"
            + f"列表地址：{list_url}\n"
            + "入选数量：0\n\n"
            + "未找到满足条件的图片 Prompt 帖子。\n"
        )
        Path(args.output).write_text(report, encoding="utf-8")
        return

    heat = compute_heat_scores(candidates)
    scored: List[ScoredPost] = []
    for idx, post in enumerate(candidates):
        ptxt = str(post.get("_prompt_text", ""))
        c = creativity_score(post, ptxt)
        v = visual_score(post, ptxt)
        h = heat[idx]
        final = h * 0.50 + c * 0.30 + v * 0.20
        scored.append(ScoredPost(post=post, heat_score=h, creativity_score=c, visual_score=v, final_score=final))

    top3 = sorted(scored, key=lambda x: x.final_score, reverse=True)[:3]
    report = build_report(top3, len(posts), list_url)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
