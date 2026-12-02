# Antigravity CLI (`agy`) status line

A single-line status line for the [Antigravity CLI](https://antigravity.google) (`agy`) that shows
the Gemini model, reasoning effort, context occupancy, and every rate-limit window the CLI exposes.

```
✦ Gemini 4 Hydrogen ⚡high  ┃  ctx - 0% of 1M (c:0)  ┃  5h - 0% ↻4h58m (19:43)  ┃  7d - 87% ↻5d17h (Tue 08:38)
```

Stdlib Python only. No dependencies, no config file.

## What it shows

| Segment | Meaning |
| --- | --- |
| `✦ Gemini 4 Hydrogen` | Model, formatted from the CLI's `display_name` and coloured by a hash of its identity |
| `⚡high` | Reasoning-effort tier (`·low`, `⌁medium`, `⚡high`, `⚡xhigh`, `✸max`, or animated `✦ultracode`) |
| `ctx - 0% of 1M (c:0)` | Context window used, its size, and the number of compaction checkpoints (`c:`) |
| `5h - 0% ↻4h58m (19:43)` | Five-hour rate limit: percent used, countdown, and reset clock |
| `7d - 87% ↻5d17h (Tue 08:38)` | Seven-day rate limit |
| `gemini - 32% ↻3d1h` | Model-scoped quota bucket (`gemini`, `gemini-pro`, `gemini-flash`, …) when the CLI reports one |

Percentages are coloured on a continuous mint → lime → yellow → orange → red gradient, so the
number's colour alone tells you how close to a limit you are. Situational segments appear only when
relevant: task mode, vim mode, subagent name, active tool, worktree, PR number and review state,
remote indicator, and `⚡compact soon` / `near-compact` warnings.

## How it works

The CLI runs the configured `statusLine.command` and pipes a JSON payload to its stdin. The script
reads that payload, renders one line, and prints it. It never raises into the TUI: any unexpected
error is printed as a short `statusline error:` message instead.

Quota data is resolved from two places in the payload, in order:

1. `rate_limits` — used as-is (`five_hour`, `seven_day`, …).
2. `quota` — keys are mapped by name: anything containing `5h` / `hour` / `short` becomes
   `five_hour`, `7d` / `week` / `long` becomes `seven_day`, and `pro` / `flash` become their own
   buckets.

Each item is normalised from whichever shape it arrives in: `used_percentage`, `percent`,
`remaining_fraction`, or `used_fraction`, plus a reset time (`resets_at`, `reset_time`,
`reset_in_seconds`, or `reset_timestamp`).

When the payload carries no live limits, the last known values are read from
`~/.gemini/antigravity-cli/statusline-cache.json` and marked with a faint `~` if they are past
their reset. Compaction count comes from the session's `transcript_path` (falling back to the most
recent conversation under `~/.gemini/antigravity-cli/`), counting `CHECKPOINT` steps.

## Install

Requires Python 3.8+ and the Antigravity CLI.

```sh
git clone https://github.com/Dr-Kanso/status_line.git
cp status_line/agy/statusline.py ~/.gemini/antigravity-cli/statusline.py
chmod +x ~/.gemini/antigravity-cli/statusline.py
```

Then add the `statusLine` block to `~/.gemini/antigravity-cli/settings.json` — see
[`settings.example.json`](settings.example.json). Replace `/home/YOU` with your home directory;
the CLI does not expand `$HOME` or `~` in the command.

```json
{
  "statusLine": {
    "type": "command",
    "command": "python3 /home/YOU/.gemini/antigravity-cli/statusline.py"
  }
}
```

Merge the block into the existing settings object rather than replacing the file — the CLI stores
model, permissions and workspace trust there too.

## Configuration

Edit the `CONFIG` block at the top of the script:

| Setting | Default | Effect |
| --- | --- | --- |
| `MAX_LINES` | `3` | Wrap onto at most this many lines before dropping segments |
| `SHOW_ABSOLUTE_RESET` | `True` | Show clock time next to each countdown |

Colours live in the `PALETTE` block: `RAMPS` for the fixed label gradients, `HEAT_STOPS` for the
percentage gradient, and `HUE_RING` for the 256-colour fallback.

The script respects `NO_COLOR` and `TERM=dumb`, falls back to a 256-colour palette when truecolor
is unavailable, and reads the terminal width from `COLUMNS`, the payload's `terminal_width`, or the
TTY — shedding clock times, then reset countdowns, then whole segments to fit.

## Files it touches

| Path | Purpose |
| --- | --- |
| `~/.gemini/antigravity-cli/statusline-cache.json` | Last known rate limits, so a fresh session isn't blank |
| `~/.gemini/antigravity-cli/statusline-last.json` | Last payload, rewritten on every render (debugging) |

## Debugging

```sh
AGY_STATUSLINE_DEBUG=1   # dumps the payload + terminal-width probe to statusline-last.json
```

To preview a render without waiting for the CLI:

```sh
echo '{"model":{"id":"Gemini 4 Hydrogen","display_name":"Gemini 4 Hydrogen"},"effort":{"level":"high"},
"context_window":{"used_percentage":12,"context_window_size":1048576},
"quota":{"gemini-5h":{"used_percentage":26,"reset_in_seconds":7440},
         "gemini-weekly":{"used_percentage":52,"reset_in_seconds":240000}}}' \
  | python3 statusline.py
```
