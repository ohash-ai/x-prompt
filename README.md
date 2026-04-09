# x-prompt

**让小龙虾（OpenClaw）直接返回 X 上热门图片 Prompt 和对应效果图。**

![Version](https://img.shields.io/badge/version-1.0.0-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.10+-yellow)

---

## 它能做什么

- 从 X 的 `prompt` 列表抓取最新 20 条内容
- 只保留图片 Prompt（过滤纯文本/非图片提示）
- 选出最值得返回的 3 条
- 直接输出：`prompt + 对应图片效果链接`

---

## 小龙虾安装即用

### 方式一：让小龙虾安装（推荐）

对小龙虾说：

> 帮我安装 x-prompt skill，仓库地址是 `git@github.com:ohash-ai/x-prompt.git`

### 方式二：手动安装

```bash
# 1) 克隆仓库
git clone git@github.com:ohash-ai/x-prompt.git
cd x-prompt

# 2) 安装依赖（自动创建 .venv + 安装 Playwright）
bash setup.sh

# 3) 复制到小龙虾 skills 目录
cp -r . ~/.openclaw/skills/x-prompt

# 4) 首次登录 X（会弹浏览器）
.venv/bin/python scripts/login_x.py
```

---

## 使用方式

### 一键返回（默认）

```bash
.venv/bin/python scripts/run_x_prompt_now.py --headless
```

输出文件：

- `/tmp/x_prompt_return.md`（小龙虾可直接返回）
- `/tmp/x_prompt_live_posts.json`（原始抓取数据）

默认会使用内置列表 URL：

`https://x.com/i/lists/2042141582066118859`

### 指定你的真实列表 URL（推荐）

```bash
.venv/bin/python scripts/run_x_prompt_now.py \
  --headless \
  --list-url "https://x.com/i/lists/<your_list_id>"
```

### 找不到列表时允许回退搜索

```bash
.venv/bin/python scripts/run_x_prompt_now.py \
  --headless \
  --allow-search-fallback
```

---

## 返回格式（最终）

脚本最终输出为以下结构，不带评分分析，并带哨兵标记：

```markdown
<<<X_PROMPT_RESULT_START>>>
# Prompt 与图片效果

来源：...

## 1
Prompt：<完整 prompt 文本>
图片效果：
- ![effect-1-1](https://...)
- ![effect-1-2](https://...)
<<<X_PROMPT_RESULT_END>>>
```

在小龙虾中，必须要求“逐字返回 `/tmp/x_prompt_return.md` 文件内容”，不要二次改写。

---

## 常见问题

### 1) 登录后仍提示未登录

重新执行：

```bash
.venv/bin/python scripts/login_x.py
```

Cookie 保存路径：

`~/.x-content-skill/cookies/default.json`

### 2) 列表页里有 prompt 但脚本没点到

直接传 `--list-url`，避免 UI 文本匹配误差。

### 3) 想看浏览器执行过程

去掉 `--headless` 即可看到点击过程：

```bash
.venv/bin/python scripts/run_x_prompt_now.py --list-url "https://x.com/i/lists/<id>"
```

---

## 项目结构

```text
x-prompt/
├── SKILL.md
├── README.md
├── requirements.txt
├── setup.sh
├── agents/
│   └── openai.yaml
├── references/
│   └── templates.md
└── scripts/
    ├── login_x.py
    ├── run_x_prompt_now.py
    ├── run_live_x_prompt_workflow.py
    └── analyze_image_prompt_posts.py
```
