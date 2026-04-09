#!/usr/bin/env python3
"""Analyze X prompt posts and produce a top-3 markdown report.

Input: JSON file with a list of post objects or {"posts": [...]}.
This script focuses on image prompt posts only.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple


IMAGE_HINTS = {"image", "photo", "png", "jpg", "jpeg", "webp", "gif"}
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
    "极简",
    "电影感",
    "赛博",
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
    visual_quality_score: float
    final_score: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze image prompt posts and return top 3.")
    parser.add_argument("--input", required=True, help="Path to input JSON file")
    parser.add_argument("--output", required=True, help="Path to output markdown file")
    parser.add_argument("--scan-time", default=None, help="Scan time text, defaults to now")
    return parser.parse_args()


def to_number(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().lower().replace(",", "")
    if not s:
        return 0.0

    multiplier = 1.0
    if s.endswith("k"):
        multiplier = 1000.0
        s = s[:-1]
    elif s.endswith("m"):
        multiplier = 1_000_000.0
        s = s[:-1]

    try:
        return float(s) * multiplier
    except ValueError:
        nums = re.findall(r"\d+(?:\.\d+)?", s)
        if not nums:
            return 0.0
        return float(nums[0]) * multiplier


def normalize(value: float, min_value: float, max_value: float) -> float:
    if math.isclose(max_value, min_value):
        return 0.0
    return (value - min_value) / (max_value - min_value)


def load_posts(path: Path) -> List[Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("posts"), list):
        return data["posts"]
    raise ValueError("Input JSON must be a list or an object with key 'posts'.")


def has_image_media(post: Dict[str, Any]) -> bool:
    media_urls = post.get("media_urls") or []
    if isinstance(media_urls, list) and media_urls:
        for url in media_urls:
            if any(h in str(url).lower() for h in IMAGE_HINTS):
                return True
        return True

    media_type = str(post.get("media_type", "")).lower()
    if media_type and "image" in media_type:
        return True

    media_kinds = post.get("media_kinds") or []
    if isinstance(media_kinds, list):
        joined = " ".join(str(x).lower() for x in media_kinds)
        if "image" in joined:
            return True

    return False


def extract_prompt_text(post: Dict[str, Any]) -> str:
    prompt_text = str(post.get("prompt_text", "")).strip()
    if prompt_text:
        return prompt_text

    text = str(post.get("post_text", "")).strip()
    if not text:
        return ""

    m = re.search(r"(?:prompt|提示词)\s*[:：]\s*(.+)", text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()

    if "```" in text:
        blocks = re.findall(r"```[\w-]*\n(.*?)```", text, flags=re.DOTALL)
        if blocks:
            return "\n".join(blocks).strip()

    return text if any(h in text.lower() for h in PROMPT_HINTS) else ""


def is_image_prompt_topic(post: Dict[str, Any], text: str) -> bool:
    hay = f"{text} {post.get('post_text', '')}".lower()
    if any(term in hay for term in NON_IMAGE_HINTS):
        return False
    if any(term in hay for term in PROMPT_HINTS):
        return True

    tags = post.get("tags") or []
    if isinstance(tags, list):
        joined = " ".join(str(x).lower() for x in tags)
        if any(term in joined for term in PROMPT_HINTS):
            return True

    return False


def creativity_score(post: Dict[str, Any], prompt_text: str) -> float:
    hay = f"{prompt_text} {post.get('post_text', '')}".lower()
    score = 0.45

    if len(prompt_text) > 120:
        score += 0.1
    if len(prompt_text) > 260:
        score += 0.05

    hit_count = sum(1 for h in CREATIVE_HINTS if h in hay)
    score += min(0.25, hit_count * 0.05)

    if "style" in hay or "风格" in hay:
        score += 0.08
    if "negative" in hay or "负面" in hay:
        score += 0.07

    return max(0.0, min(1.0, score))


def visual_quality_score(post: Dict[str, Any], prompt_text: str) -> float:
    hay = f"{prompt_text} {post.get('post_text', '')} {post.get('effect_notes', '')}".lower()
    score = 0.4

    media_urls = post.get("media_urls") or []
    if isinstance(media_urls, list):
        score += min(0.2, len(media_urls) * 0.05)

    hit_count = sum(1 for h in VISUAL_HINTS if h in hay)
    score += min(0.3, hit_count * 0.06)

    if "before" in hay and "after" in hay:
        score += 0.1

    return max(0.0, min(1.0, score))


def heat_components(posts: List[Dict[str, Any]]) -> List[Tuple[float, float, float, float]]:
    metrics = []
    for p in posts:
        metrics.append(
            (
                to_number(p.get("likes")),
                to_number(p.get("reposts")),
                to_number(p.get("replies")),
                to_number(p.get("views")),
            )
        )
    return metrics


def compute_heat_scores(posts: List[Dict[str, Any]]) -> List[float]:
    metrics = heat_components(posts)
    likes = [m[0] for m in metrics]
    reposts = [m[1] for m in metrics]
    replies = [m[2] for m in metrics]
    views = [m[3] for m in metrics]

    min_like, max_like = min(likes, default=0.0), max(likes, default=0.0)
    min_repost, max_repost = min(reposts, default=0.0), max(reposts, default=0.0)
    min_reply, max_reply = min(replies, default=0.0), max(replies, default=0.0)
    min_view, max_view = min(views, default=0.0), max(views, default=0.0)

    scores = []
    for l, rp, r, v in metrics:
        score = (
            normalize(l, min_like, max_like) * 0.30
            + normalize(rp, min_repost, max_repost) * 0.25
            + normalize(r, min_reply, max_reply) * 0.15
            + normalize(v, min_view, max_view) * 0.30
        )
        scores.append(max(0.0, min(1.0, score)))
    return scores


def difficulty_label(prompt_text: str) -> str:
    length = len(prompt_text)
    if length < 120:
        return "低"
    if length < 260:
        return "中"
    return "高"


def short(text: str, max_len: int = 140) -> str:
    t = re.sub(r"\s+", " ", text.strip())
    if len(t) <= max_len:
        return t
    return t[: max_len - 1] + "…"


def pick_style_hint(prompt_text: str, post_text: str) -> str:
    hay = f"{prompt_text} {post_text}".lower()
    if "cinematic" in hay or "电影" in hay:
        return "电影感"
    if "isometric" in hay:
        return "等距风"
    if "retro" in hay or "vintage" in hay:
        return "复古风"
    if "realistic" in hay or "photoreal" in hay:
        return "写实风"
    if "anime" in hay or "cartoon" in hay:
        return "动漫风"
    return "通用图像风格"


def build_report(scored: List[ScoredPost], scanned_total: int, scan_time: str) -> str:
    lines: List[str] = []
    lines.append("# 今日 Prompt 热帖观察（仅图片 Prompt）")
    lines.append("")
    lines.append(f"扫描时间：{scan_time}")
    lines.append(f"数据范围：Prompt 列表最新 {scanned_total} 条")
    lines.append(f"入选数量：{len(scored)}")
    lines.append("")

    for i, item in enumerate(scored, start=1):
        p = item.post
        prompt_text = str(p.get("_prompt_text", ""))
        post_text = str(p.get("post_text", ""))
        lines.append(f"## TOP {i}")
        lines.append(f"- 链接：{p.get('post_url', '')}")
        lines.append(f"- 作者：{p.get('author', '')}")
        lines.append(f"- Prompt 摘要：{short(prompt_text, 180)}")
        lines.append(f"- 效果摘要：{short(str(p.get('effect_notes', post_text)), 160)}")
        lines.append(
            "- 图片效果点评："
            + f"视觉完成度{item.visual_quality_score:.2f}，风格稳定，适合二次复用。"
        )
        lines.append(f"- 适用风格：{pick_style_hint(prompt_text, post_text)}")
        lines.append(f"- 复现难度：{difficulty_label(prompt_text)}")
        lines.append(
            "- 流量："
            + f"{to_number(p.get('likes')):.0f} / {to_number(p.get('reposts')):.0f} / "
            + f"{to_number(p.get('replies')):.0f} / {to_number(p.get('views')):.0f}"
        )
        lines.append(
            "- 入选理由："
            + f"综合分{item.final_score:.3f}（热度{item.heat_score:.2f} / 创意{item.creativity_score:.2f} / 视觉{item.visual_quality_score:.2f}）。"
        )
        lines.append("- 可复用建议：保留核心主体和镜头语言，替换场景、材质和光照参数进行批量扩展。")
        lines.append("")

    lines.append("## 可直接复用模板")
    lines.append("- 主题：<主体> + <场景> + <镜头语言>")
    lines.append(
        "- Prompt：A <style> image of <subject> in <scene>, <composition>, <lighting>, highly detailed, 4k"
    )
    lines.append("- 参数建议：加入风格词、镜头词、光照词，并控制细节密度")
    lines.append("- 负面约束：blurry, low quality, deformed hands, extra limbs, artifacts")

    return "\n".join(lines).strip() + "\n"


def main() -> None:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)

    posts = load_posts(input_path)
    scan_time = args.scan_time or datetime.now().strftime("%Y-%m-%d %H:%M")

    # Keep only first 20 posts to match skill contract.
    scanned = posts[:20]

    candidates: List[Dict[str, Any]] = []
    for post in scanned:
        prompt_text = extract_prompt_text(post)
        if not has_image_media(post):
            continue
        if not prompt_text:
            continue
        if not is_image_prompt_topic(post, prompt_text):
            continue
        post["_prompt_text"] = prompt_text
        candidates.append(post)

    if not candidates:
        empty_report = "\n".join(
            [
                "# 今日 Prompt 热帖观察（仅图片 Prompt）",
                "",
                f"扫描时间：{scan_time}",
                f"数据范围：Prompt 列表最新 {len(scanned)} 条",
                "入选数量：0",
                "",
                "未找到满足条件的图片 Prompt 帖子。",
                "原因：可能为文本帖偏多、无可提取提示词，或非图像生成主题。",
            ]
        )
        output_path.write_text(empty_report + "\n", encoding="utf-8")
        return

    heat_scores = compute_heat_scores(candidates)
    scored: List[ScoredPost] = []

    for idx, post in enumerate(candidates):
        prompt_text = str(post.get("_prompt_text", ""))
        heat = heat_scores[idx]
        creativity = creativity_score(post, prompt_text)
        visual = visual_quality_score(post, prompt_text)
        final = heat * 0.50 + creativity * 0.30 + visual * 0.20
        scored.append(
            ScoredPost(
                post=post,
                heat_score=heat,
                creativity_score=creativity,
                visual_quality_score=visual,
                final_score=final,
            )
        )

    top3 = sorted(scored, key=lambda x: x.final_score, reverse=True)[:3]
    report = build_report(top3, len(scanned), scan_time)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
