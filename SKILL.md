---
name: x-prompt
description: Fetch image prompt posts from X and return only prompt text with corresponding image effect links. Use when users ask to view prompt effects or return prompt+images. Use default list URL automatically; if user provides a list URL, use the user-provided URL.
---

# X Prompt

## Overview

Track the latest image-prompt content from X and return the best 3 posts from the latest 20 entries.
Only process image prompt posts. Exclude text-only prompts and non-image prompt categories.

## Trigger Rules

Trigger this skill on short intents like:

- 看 prompt
- prompt 效果图
- 返回 prompt 和图片

Default behavior:

- If user gives `list url`, use that URL.
- If user does not give URL, use built-in default prompt list URL.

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

## Output Contract (Strict)

The script output file `/tmp/x_prompt_return.md` is the final user response payload.

You must:

1. Execute script first.
2. Read `/tmp/x_prompt_return.md`.
3. Return file content **verbatim**.

You must not:

- add explanation
- add summary
- add scoring interpretation
- translate or rewrite text
- prepend/append any sentence before or after file content

Rendering rule:
- keep markdown image tags as-is: `![alt](url)`
- do not convert image tags to plain links

If script fails, return only one line:

`X_PROMPT_RUN_FAILED`

## Script Execution

Run the live workflow directly:

```bash
python3 scripts/run_x_prompt_now.py --headless
```

Optional override:

```bash
python3 scripts/run_x_prompt_now.py --headless --list-url "https://x.com/i/lists/<your_list_id>"
```

Outputs:

- `/tmp/x_prompt_live_posts.json` (raw posts)
- `/tmp/x_prompt_return.md` (final return content: prompt + image links)

The runner prioritizes the provided list URL. If list URL is omitted, it will try `Lists -> prompt` by name.
