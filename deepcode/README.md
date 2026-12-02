# Deep Code status line

A multi-segment status line for [Deep Code](https://deepinfra.com) that shows the model, context
occupancy, per-session spend, this month's spend and remaining DeepInfra credit.

```
✦ DeepSeek-V4.1-Flash-1017 ⚡high
144.3K/1M [▓░░░░░░░░░] 14%  ┃  $0.016 sess ($0.005 c · $0.012 raw)  ┃  $0.39 mo (95% saved · 99% hit)  ┃  $31.12 bal
```

Node ESM modules plus one stdlib Python fetcher. No npm dependencies.

## What it shows

| Segment | Example | Meaning |
| --- | --- | --- |
| `model` | `✦ DeepSeek-V4.1-Flash-1017 ⚡high` | Model id as the provider bills it, plus the reasoning-effort tier |
| `ctx` | `144.3K/1M [▓░░░░░░░░░] 14%` | Context window occupancy, with the CLI's 10-block bar (starts a new line) |
| `sess` | `$0.016 sess ($0.005 c · $0.012 raw)` | This conversation's spend, split into cache hits (`c`) and full-rate tokens (`raw`) |
| `month` | `$0.39 mo (95% saved · 99% hit)` | Current billing month: cost, saving vs. no cache hits, and cache-hit rate |
| `bal` | `$31.12 bal` | Remaining DeepInfra credit |

A trailing `~` marks a value older than its cache TTL, so stale meters are visible rather than
silently wrong.

Effort glyphs: `·low`, `⚡high`, `✸max`. If thinking is disabled the model segment appends
` no-think` instead.

## How it works

Deep Code calls every provider listed in `statusline.providers` as:

```js
providerFn({ projectRoot, session })
```

where `session` is the CLI's `getSessionInfo()` snapshot:

```js
{ activeSessionId, messageCount, requestCount, totalTokens, activeTokens,
  maxContextTokens, model, thinkingEnabled, reasoningEffort, toolUsage }
```

That snapshot has no cost figures, so the modules read:

| Path | Purpose |
| --- | --- |
| `~/.deepcode/projects/<slug>/sessions-index.json` | Per-session `usage` block written by the CLI (tokens + `estimated_cost`) |
| `~/.deepinfra/.usage_cache.json` | Current month from `/payment/usage` (written by `fetch.py`) |
| `~/.deepinfra/.balance_cache.json` | Remaining credit from `/payment/checklist` (written by `fetch.py`) |
| `~/.deepinfra/.pricing_cache.json` | Per-model rates from `/models/<id>` (written by `fetch.py`) |
| `~/.deepinfra/api_key` | DeepInfra API key, read by `fetch.py` only |

`fetch.py` is spawned detached by the meters at most once every 120 s, so the account-wide figures
stay fresh without blocking a render. It refreshes usage every 120 s, pricing hourly
(`PRICING_TTL`), and only rewrites a cache file on success — a failed fetch keeps the last known
values and records `last_error`.

The two cache files use the same names and schema as the Claude status line in the repository root,
so either tool can read them.

## Install

Requires Node 18+ and Python 3.8+.

```sh
git clone https://github.com/Dr-Kanso/status_line.git
mkdir -p ~/.deepcode
cp -r status_line/deepcode ~/.deepcode/statusline
printf '%s' 'YOUR_DEEPINFRA_API_KEY' > ~/.deepinfra/api_key
chmod 600 ~/.deepinfra/api_key
```

Then add the `statusline` block to `~/.deepcode/settings.json` — see
[`settings.example.json`](settings.example.json). The provider `path` values must be **absolute
paths**; replace `/home/YOU` with your home directory (Deep Code does not expand `$HOME` or `~`
there).

```json
{
  "contextWindow": "1M",
  "statusline": {
    "enabled": true,
    "refreshMs": 2000,
    "separator": " ┃ ",
    "providers": [
      { "id": "model", "type": "module", "path": "/home/YOU/.deepcode/statusline/model.mjs",  "color": "#c084fc", "maxLength": 48 },
      { "id": "ctx",   "type": "module", "path": "/home/YOU/.deepcode/statusline/ctx.mjs",    "color": "#22d3ee", "newLine": true },
      { "id": "sess",  "type": "module", "path": "/home/YOU/.deepcode/statusline/sess.mjs",   "color": "#fbbf24", "maxLength": 60 },
      { "id": "month", "type": "module", "path": "/home/YOU/.deepcode/statusline/meters.mjs", "color": "#4ade80", "maxLength": 60 },
      { "id": "bal",   "type": "module", "path": "/home/YOU/.deepcode/statusline/balance.mjs","color": "#fb7185", "maxLength": 40 }
    ]
  }
}
```

`ctx` sets `"newLine": true`, so the line breaks after the model segment. Drop it for a single line.

## Configuration

| Setting | Effect |
| --- | --- |
| `refreshMs` | How often Deep Code re-renders. `2000` keeps the token counts current |
| `separator` | Text between segments (` ┃ ` by default) |
| `color` | Per-provider colour; each segment owns its own hue |
| `maxLength` | Truncation limit per segment — `sess` and `month` need ~60 |
| `newLine` | Start a new line before this provider |

Provider order is the array order. Because each segment is independent, you can drop any of them
(for example, remove `bal` to hide credit) without touching the others.

## Debugging

Render a segment without waiting for Deep Code:

```sh
node -e "import('./model.mjs').then(m => console.log(m.default({ projectRoot: process.cwd(), session: { model: 'deepseek-ai/DeepSeek-V4.1-Flash-1017', reasoningEffort: 'high' } })))"
```

Refresh the billing caches by hand:

```sh
python3 ~/.deepcode/statusline/fetch.py deepseek-ai/DeepSeek-V4.1-Flash-1017
```

`fetch.py` never raises into the status line: a missing API key or network failure exits `0` and
leaves the previous cache values in place.

## Files it touches

| Path | Purpose |
| --- | --- |
| `~/.deepinfra/api_key` | Read only — DeepInfra API key |
| `~/.deepinfra/.usage_cache.json` | Written — current month usage |
| `~/.deepinfra/.balance_cache.json` | Written — credit balance |
| `~/.deepinfra/.pricing_cache.json` | Written — per-model rates |
| `~/.deepcode/projects/*/sessions-index.json` | Read only — per-session cost |
