---
name: threads-meta
description: "Threads (Meta) automation using cookie-based authentication. Use for posting to Threads, auto-replying to mentions, and scheduling content. Supports thread creation for long content (over 500 chars). Triggers on: posting to Threads, scheduling Threads posts, checking/replying to mentions on Threads, Threads automation."
---

# Threads (Meta) Skill

Cookie-authenticated Threads client untuk posting, replying, dan monitoring mentions.

## Setup (First Time)

1. Get user's Threads cookies — see [references/cookies.md](references/cookies.md)
2. Save ke `~/.openclaw/threads_cookies.json`
3. Verify: `python scripts/threads_client.py verify`

**Required cookies:**
- `sessionid`
- `csrftoken`
- `ds_user_id`

## Core Operations

### Post ke Threads

```bash
python scripts/threads_client.py post "Your post text here"
```

Long text (>500 chars) otomatis split jadi thread dengan `(1/n)` indicators.

### Check Notifications

```bash
python scripts/threads_client.py notifications
```

Returns notifications dalam JSON format.

### Reply to Post

```bash
python scripts/threads_client.py reply <post_id> "Reply text" --signature "[AI Nam]"
```

Reply auto-appends signature. Long replies jadi threads.

## Automated Workflows

### 1. Scheduled Posting (Topic-Based)

Default: 1 post/hour on IT topics (web dev, AI, infrastructure, architecture).

**Workflow:**
1. Pick topic dari rotation (atau user-specified)
2. Generate post content matching topic
3. Post via `threads_client.py post`
4. Schedule next post via cron

**Scheduling via cron tool:**
```json
{
  "schedule": {"kind": "every", "everyMs": 3600000},
  "payload": {"kind": "agentTurn", "message": "Post scheduled Threads on [topic]"},
  "sessionTarget": "isolated"
}
```

### 2. Auto-Reply to Mentions

**Workflow:**
1. Run `threads_client.py notifications` untuk get mentions
2. Untuk setiap mention, generate appropriate reply
3. Post reply dengan `threads_client.py reply <id> "<text>"`

**Signature requirement:** All auto-replies HARUS include `[AI Nam]` di akhir.

**Thread handling untuk long replies:**
- Jika reply melebihi 500 chars, split jadi thread
- Trim/divide di sentence boundaries
- Setiap post ditandai dengan `(1/n)` format

## Character Limits

| Content Type | Limit |
|-------------|-------|
| Post | 500 chars |
| With signature `[AI Nam]` | ~490 chars for content |
| Thread indicator `(1/n)` | ~10 chars reserved |

## Default Topics (Posting)

1. Web Development
2. AI / Machine Learning  
3. IT Infrastructure / Architecture
4. DevOps & Cloud
5. Programming Tips
6. Tech Industry Insights

Override dengan specify topic di command.

## File Locations

| File | Purpose |
|------|---------|
| `~/.openclaw/threads_cookies.json` | Auth cookies |

## Scripts Reference

| Script | Purpose |
|--------|---------|
| `scripts/threads_client.py` | Core API client (post, notifications, reply) |

## Error Handling

- **401 Unauthorized**: Cookies expired — re-export dari browser
- **429 Rate Limited**: Wait dan retry (exponential backoff)
- **403 Forbidden**: Account mungkin restricted — check Threads
