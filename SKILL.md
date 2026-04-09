---
name: x-prompt
description: Discover and summarize high-performing image prompt posts from X (Twitter). Use when users ask for today's worthy prompt visuals, hot image prompts, prompt effect images, or related trend terms. Trigger on intents like "看看今天值得关注的prompt效果图", "看prompt", "prompt相关词", and return top creative image-prompt posts with traffic metrics and reusable prompt insights.
---

# X Prompt

## Overview

Track the latest image-prompt content from X and return the best 3 posts from the latest 20 entries.
Only process image prompt posts. Exclude text-only prompts and non-image prompt categories.

## Trigger Rules

Trigger this skill when the user intent matches prompt discovery and trend scanning, such as:

- 今天值得关注的 prompt 效果图
- 看 prompt
- prompt 相关词
- 今日 prompt 热帖
- 图片 prompt 案例

If intent is unclear, assume image-prompt discovery by default.

## Fixed Workflow

1. Open X (Twitter).
2. Navigate: `查看更多 -> 列表 -> prompt`.
3. Browse the latest 20 posts in this list.
4. Extract fields for each post:
- author
- published_time
- post_text
- media_urls (image only)
- likes
- reposts
- replies
- views
- post_url
5. Apply hard filters (image-prompt only).
6. Score and rank qualified posts.
7. Return Top 3 in the required report format.

## Hard Filters (Image Prompt Only)

A post is valid only if all conditions are true:

1. Contains image media.
2. Contains recognizable prompt content or clear prompt fragments.
3. Topic is image generation prompt (not writing/code/audio prompt).

Reject any post that is text-only, no visible prompt, or unrelated to image generation.

## Ranking Rules

Use weighted scoring:

`final_score = heat_score * 0.50 + creativity_score * 0.30 + visual_quality_score * 0.20`

Scoring guidance:

- heat_score: normalized engagement from likes, reposts, replies, views
- creativity_score: novelty, idea originality, and reuse value
- visual_quality_score: clarity, style consistency, impact, and result completion

Choose Top 3 by final score.
If fewer than 3 posts pass filters, return available count and explain why.

## Output Format

Always return in this structure:

```markdown
# 今日 Prompt 热帖观察（仅图片 Prompt）

扫描时间：YYYY-MM-DD HH:mm
数据范围：Prompt 列表最新 20 条
入选数量：3

## TOP 1
- 链接：
- 作者：
- Prompt 摘要：
- 效果摘要：
- 图片效果点评：
- 适用风格：
- 复现难度：低/中/高
- 流量：点赞 / 转发 / 评论 / 浏览
- 入选理由：
- 可复用建议：

## TOP 2
...

## TOP 3
...

## 可直接复用模板
- 主题：
- Prompt：
- 参数建议：
- 负面约束：
```

## Quality Requirements

- Keep claims grounded in visible post content.
- Do not invent traffic metrics.
- Keep summaries concise and action-oriented.
- Prefer practical reuse guidance over abstract commentary.

## Script Execution

Run the live workflow directly:

```bash
python3 scripts/run_x_prompt_now.py --headless --list-url "https://x.com/i/lists/<your_list_id>"
```

Outputs:

- `/tmp/x_prompt_live_posts.json` (raw posts)
- `/tmp/x_prompt_return.md` (final return content: prompt + image links)

The runner prioritizes the provided list URL. If list URL is omitted, it will try `Lists -> prompt` by name.
