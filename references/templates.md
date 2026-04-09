# X Prompt Templates

## 1) Topic Research Prompt

```text
You are a senior social media researcher.
Goal: find high-signal angles for <topic> for <audience>.
Constraints:
- Language: <language>
- Time horizon: <last N days / evergreen>
- Avoid speculation and unsupported claims
Output:
1) Top 5 angles with rationale
2) For each angle: key hook, core insight, risk note
3) Recommended post type: single post or thread
```

## 2) Thread Draft Prompt

```text
You are an X thread strategist.
Create a <N>-tweet thread about <topic> for <audience>.
Tone: <tone>
Constraints:
- Each tweet <= <max chars>
- Tweet 1 must be a strong hook
- Final tweet includes CTA
- No fabricated statistics
Output JSON:
{
  "title": "",
  "tweets": ["", ""],
  "cta": "",
  "hashtags": [""]
}
```

## 3) Rewrite Prompt (Style Transfer)

```text
You are an editor specialized in style transfer.
Rewrite the draft below for X.
Target style: <style>
Audience: <audience>
Constraints:
- Keep original meaning
- Improve clarity and rhythm
- Keep length within <range>
Output:
- Revised version
- 3 key edits and why
- Optional shorter version for mobile readers

Draft:
<draft>
```

## 4) Repurpose Prompt (Long-form to X)

```text
You are a content repurposing expert.
Convert the source article into:
1) One single post
2) One thread (6-10 tweets)
Constraints:
- Preserve factual integrity
- Separate facts from opinions
- Add explicit CTA options (soft/hard)
Output:
- Version A: authority-first
- Version B: engagement-first
- Hashtag set for each version
```
