#!/usr/bin/env python3
"""
Antigravity CLI (Gemini) status line — single line, gradient percentages.

  ✦ Gemini 3.7 Flash ⚡high ┃ ctx - 12% of 1M ┃ 5h - 26% ↻2h04m ┃ 7d - 52% ↻3d1h ┃ gemini - 32% ↻3d1h

Percentages are coloured on a smooth mint → lime → yellow → orange → red
gradient by how high they are. The model name takes its own colour from a
hash of its identity, so any model — Gemini, Claude, or custom — gets a
distinct, stable hue with nothing hardcoded.

Stdlib only. Configured for Antigravity CLI and Gemini models.
"""

import colorsys
import glob
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
import zlib
from datetime import datetime

# ─────────────────────────────── CONFIG ────────────────────────────────

MAX_LINES = 3  # wrap onto up to this many lines before dropping segments
SHOW_ABSOLUTE_RESET = True  # clock time next to the countdown (first thing shed when narrow)

CACHE_DIR = os.path.expanduser("~/.gemini/antigravity-cli")
CACHE_FILE = os.path.join(CACHE_DIR, "statusline-cache.json")
DEBUG_FILE = os.path.join(CACHE_DIR, "statusline-last.json")

# ─────────────────────────────── PALETTE ───────────────────────────────

NO_COLOR = bool(os.environ.get("NO_COLOR")) or os.environ.get("TERM") == "dumb"
_CT = os.environ.get("COLORTERM", "").lower()
TRUECOLOR = not NO_COLOR and (
    "truecolor" in _CT
    or "24bit" in _CT
    or os.environ.get("TERM_PROGRAM") in ("iTerm.app", "WezTerm", "ghostty", "vscode")
    or any(t in os.environ.get("TERM", "") for t in ("kitty", "alacritty", "ghostty", "wezterm", "direct"))
)


def c(code):
    return "" if NO_COLOR else f"\033[{code}m"


def rgb(r, g, b):
    return "" if NO_COLOR else f"\033[38;2;{r};{g};{b}m"


R = c("0")
B = c("1")

GOLD = c("38;5;220")  # effort / flags
SLATE = c("38;5;250")  # secondary text
FAINT = c("38;5;244")  # punctuation, clocks
TEAL = c("38;5;44")  # situational extras
SEP = f"{c('38;5;255')}{B}┃{R}"
DASH = f"{FAINT}-{R}"

TANGERINE = c("38;5;208")
CRIMSON = c("38;5;197")

# Heat gradient for the % numbers: calm mint -> lime -> yellow -> orange -> red.
# Truecolor interpolates smoothly between stops; 256-colour steps every ~10%.
HEAT_STOPS = [
    (0, (62, 220, 170)),  # mint
    (30, (140, 225, 95)),  # lime
    (55, (240, 220, 75)),  # yellow
    (75, (255, 165, 55)),  # orange
    (90, (255, 105, 65)),  # hot orange
    (100, (255, 55, 95)),  # red-pink
]
HEAT_256 = [48, 84, 118, 154, 190, 226, 220, 214, 208, 202, 197]


def heat(pct):
    if pct is None:
        return SLATE
    pct = max(0.0, min(100.0, float(pct)))
    if NO_COLOR:
        return ""
    if not TRUECOLOR:
        return c(f"38;5;{HEAT_256[min(len(HEAT_256) - 1, int(pct // 10))]}")
    for (p1, c1), (p2, c2) in zip(HEAT_STOPS, HEAT_STOPS[1:]):
        if pct <= p2:
            t = (pct - p1) / (p2 - p1)
            return rgb(*(int(a + (b - a) * t) for a, b in zip(c1, c2)))
    return rgb(*HEAT_STOPS[-1][1])


# Gradient ramps: truecolor endpoints + 256-colour fallback stops.
RAMPS = {
    "cyan": {"tc": ((90, 245, 255), (120, 190, 255)), "x256": [51, 87, 117, 111]},
    "azure": {"tc": ((110, 185, 255), (165, 150, 255)), "x256": [75, 111, 141, 147]},
    "teal": {"tc": ((70, 255, 210), (80, 210, 255)), "x256": [49, 50, 86, 80]},
    "violet": {"tc": ((220, 155, 255), (255, 150, 220)), "x256": [177, 183, 219, 218]},
    # effort tiers: calm -> plasma
    "e_low": {"tc": ((150, 195, 225), (125, 165, 225)), "x256": [110, 111]},
    "e_med": {"tc": ((110, 230, 185), (95, 205, 255)), "x256": [85, 86]},
    "e_high": {"tc": ((255, 215, 95), (255, 175, 65)), "x256": [220, 214]},
    "e_xhigh": {"tc": ((255, 175, 65), (255, 100, 150)), "x256": [214, 204]},
    "e_max": {"tc": ((255, 95, 95), (205, 95, 255)), "x256": [203, 135]},
}

# effort tier -> (glyph, ramp)
EFFORT_STYLES = {
    "low": ("·", "e_low"),
    "medium": ("⌁", "e_med"),
    "med": ("⌁", "e_med"),
    "high": ("⚡", "e_high"),
    "xhigh": ("⚡", "e_xhigh"),
    "max": ("✸", "e_max"),
}


SPARKLES = "✦✧⋆✶✷✸"


def foil_text(s, tick):
    """Holographic foil: a pale iridescent sheen drifting under the letters."""
    if NO_COLOR:
        return s
    rnd = random.Random(tick)
    glints = set(rnd.sample(range(len(s)), min(2, len(s))))
    if not TRUECOLOR:
        sheen = [231, 189, 159, 183, 225, 195]
        return "".join(
            f"{c('38;5;231')}{ch}" if i in glints else f"{c(f'38;5;{sheen[(tick + i) % len(sheen)]}')}{ch}"
            for i, ch in enumerate(s)
        )
    out = []
    for i, ch in enumerate(s):
        if i in glints:
            out.append(f"{rgb(255, 255, 255)}{ch}")
            continue
        hue = (0.55 + 0.5 * math.sin(tick * 0.6 + i * 0.5)) % 1.0
        r, g, b = colorsys.hsv_to_rgb(hue, 0.4, 1.0)
        out.append(f"{rgb(int(r * 255), int(g * 255), int(b * 255))}{ch}")
    return "".join(out)


def ultra_text():
    """Ultracode animated flag."""
    tick = int(time.time() / 2)
    return foil_text(f"{SPARKLES[tick % len(SPARKLES)]}ultracode", tick)


def ramp_color(ramp, t):
    """Colour at position t∈[0,1] along a ramp."""
    if NO_COLOR:
        return ""
    r = RAMPS[ramp]
    if TRUECOLOR:
        (r1, g1, b1), (r2, g2, b2) = r["tc"]
        return rgb(int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t))
    stops = r["x256"]
    return c(f"38;5;{stops[min(len(stops) - 1, int(t * len(stops)))]}")


def ramp_start(ramp):
    return ramp_color(ramp, 0.0)


def grad_text(s, ramp):
    """Text with a horizontal colour gradient (truecolor only)."""
    if not TRUECOLOR or NO_COLOR:
        return f"{ramp_start(ramp)}{s}"
    n = max(1, len(s) - 1)
    return "".join(f"{ramp_color(ramp, i / n)}{ch}" for i, ch in enumerate(s))


# ─────────────────────── MODEL-INDEPENDENT COLOURING ───────────────────

HUE_STEPS = 18
HUE_RING = [210, 216, 222, 228, 192, 156, 120, 121, 122, 123, 117, 111, 105, 141, 177, 213, 212, 211]

_BRACKETED = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_REGION = re.compile(r"^(us|eu|apac|global)\.")
_VENDOR = re.compile(r"^(google|gemini|anthropic|openai|meta|mistral|cohere|xai|deepseek|qwen|azure|bedrock)[\.\-_/]")
_NOISE = re.compile(r"(latest|preview|thinking|context|\bv\d+\b)")


def model_key(model):
    """Normalize model identifier so variations share a consistent hue."""
    if isinstance(model, dict):
        raw = model.get("id") or model.get("display_name") or ""
    else:
        raw = str(model or "")
    s = raw.lower()
    s = _BRACKETED.sub(" ", s)
    s = s.split("/")[-1]
    s = _REGION.sub("", s)
    s = _VENDOR.sub("", s)
    s = re.sub(r":\d+$", "", s)
    s = re.sub(r"-\d{6,8}$", "", s)
    s = re.sub(r"-v\d+$", "", s)
    s = s.replace("gemini", "").replace("claude", "")
    s = _NOISE.sub("", s)
    return re.sub(r"[^a-z0-9]", "", s) or "model"


def model_hue(model):
    """(hue, sweep_direction) — stable for a given model."""
    h = zlib.crc32(model_key(model).encode())
    return (h % HUE_STEPS) / HUE_STEPS, 1 if (h // HUE_STEPS) % 2 else -1


def hue_color(hue, sat=0.5):
    if NO_COLOR:
        return ""
    hue %= 1.0
    if not TRUECOLOR:
        return c(f"38;5;{HUE_RING[int(hue * len(HUE_RING)) % len(HUE_RING)]}")
    r, g, b = colorsys.hsv_to_rgb(hue, sat, 1.0)
    return rgb(int(r * 255), int(g * 255), int(b * 255))


def hue_grad_text(s, hue, sweep=0.16, sat=0.5):
    """Gradient text sweeping from hue to hue + sweep."""
    if NO_COLOR:
        return s
    if not TRUECOLOR:
        return f"{hue_color(hue, sat)}{s}"
    n = max(1, len(s) - 1)
    return "".join(f"{hue_color(hue + sweep * i / n, sat)}{ch}" for i, ch in enumerate(s))


def format_gemini_model_name(raw_name):
    """Format model name cleanly for display (e.g., 'Gemini 3.7 Flash', 'Gemini 2.5 Pro')."""
    if not raw_name:
        return "Gemini"
    s = raw_name.strip()
    # Strip parenthesized effort annotations like (High) or (1M context)
    s = re.sub(r"\s*\((?:High|Medium|Low|Max|1M|2M|context)[^\)]*\)", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"\s*\[(?:1m|2m)[^\]]*\]", "", s, flags=re.IGNORECASE).strip()
    # Normalize slug like 'gemini-3.7-flash' or 'gemini-for-google-2p5-pro'
    s = s.replace("gemini-for-google-", "gemini-")
    if s.startswith("gemini-"):
        parts = s.split("-")[1:]
        parts_fmt = []
        for p in parts:
            if "p" in p and p.replace("p", "").isdigit():
                parts_fmt.append(p.replace("p", "."))
            elif p.lower() in ("pro", "flash", "ultra", "thinking"):
                parts_fmt.append(p.capitalize())
            else:
                parts_fmt.append(p)
        return f"Gemini {' '.join(parts_fmt)}"
    return s


# ──────────────────────────────── UTIL ─────────────────────────────────

ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def vwidth(s):
    """Visible width, ignoring ANSI codes."""
    s = ANSI_RE.sub("", s)
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def term_width(default=110, payload=None):
    try:
        w = int(os.environ.get("COLUMNS", "0"))
        if w > 20:
            return w
    except ValueError:
        pass
    if isinstance(payload, dict):
        try:
            w = int(payload.get("terminal_width") or 0)
            if w > 20:
                return w
        except (TypeError, ValueError):
            pass
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        try:
            w = os.get_terminal_size(stream.fileno()).columns
            if w > 20:
                return w
        except Exception:
            pass
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
        try:
            w = os.get_terminal_size(fd).columns
            if w > 20:
                return w
        finally:
            os.close(fd)
    except Exception:
        pass
    return default


def fmt_delta(secs):
    """Compact countdown: 45s / 43m / 2h14m / 4d6h."""
    if secs is None:
        return "?"
    secs = int(secs)
    if secs <= 0:
        return "now"
    if secs < 60:
        return f"{secs}s"
    m = secs // 60
    if m < 60:
        return f"{m}m"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h}h{m:02d}m"
    d, h = divmod(h, 24)
    return f"{d}d{h}h"


def fmt_count(n):
    """1048576 -> 1M, 2097152 -> 2M, 200000 -> 200k, 131072 -> 128k."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        return None
    if n >= 1_048_576 and n % 1_048_576 == 0:
        return f"{n // 1_048_576}M"
    if n >= 1_000_000:
        v = n / 1_000_000
        return f"{v:.0f}M" if abs(v - round(v)) < 0.05 else f"{v:.1f}M"
    if n >= 1024 and n % 1024 == 0 and (n // 1024) in (32, 64, 128, 256, 512):
        return f"{n // 1024}k"
    if n >= 1000:
        return f"{n / 1000:.0f}k"
    return str(n)


def fmt_clock(ts):
    """Local clock time; adds a weekday once it is not today."""
    try:
        dt = datetime.fromtimestamp(ts)
    except (OverflowError, OSError, ValueError):
        return None
    if dt.date() == datetime.now().date():
        return dt.strftime("%H:%M")
    return dt.strftime("%a %H:%M")


def parse_reset(v):
    """Epoch seconds or ISO timestamp or reset_in_seconds -> epoch seconds."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        # If value is small, it's relative seconds
        if v < 1_000_000_000:
            return time.time() + float(v)
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        try:
            val = float(s)
            if val < 1_000_000_000:
                return time.time() + val
            return val
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def atomic_write(path, obj):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
    except Exception:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass


# ─────────────────────────── RATE-LIMIT CACHE ──────────────────────────


def normalize_quota_item(data):
    """Normalize a quota item into {used_percentage: float, resets_at: timestamp}."""
    if not isinstance(data, dict):
        return None
    pct = data.get("used_percentage") or data.get("percent")
    if pct is None:
        rem_frac = data.get("remaining_fraction")
        if rem_frac is not None:
            pct = max(0.0, min(100.0, (1.0 - float(rem_frac)) * 100))
        else:
            used_frac = data.get("used_fraction")
            if used_frac is not None:
                pct = max(0.0, min(100.0, float(used_frac) * 100))
    else:
        pct = float(pct)

    resets = parse_reset(data.get("resets_at") or data.get("reset_time") or data.get("reset_in_seconds") or data.get("reset_timestamp"))
    return {"used_percentage": pct, "resets_at": resets}


def resolve_gemini_limits(payload):
    """
    Extract rate limits and quotas from Antigravity CLI payload:
    Supports:
      payload.rate_limits (five_hour, seven_day, gemini)
      payload.quota (gemini-5h, gemini-weekly, gemini-pro, gemini-flash, etc.)
    Returns (dict_of_limits, is_stale).
    """
    live = {}

    # 1. Check rate_limits block
    raw_rate = payload.get("rate_limits") or {}
    for k, v in raw_rate.items():
        norm = normalize_quota_item(v)
        if norm:
            live[k] = norm

    # 2. Check quota block
    raw_quota = payload.get("quota") or {}
    if isinstance(raw_quota, dict):
        for k, v in raw_quota.items():
            norm = normalize_quota_item(v)
            if not norm:
                continue
            k_lower = k.lower()
            if "5h" in k_lower or "hour" in k_lower or "short" in k_lower:
                live["five_hour"] = norm
            elif "7d" in k_lower or "week" in k_lower or "long" in k_lower:
                live["seven_day"] = norm
            elif "pro" in k_lower:
                live["gemini_pro"] = norm
            elif "flash" in k_lower:
                live["gemini_flash"] = norm
            else:
                live[k_lower] = norm

    if live:
        atomic_write(CACHE_FILE, {"limits": live, "saved_at": time.time()})
        return live, False

    # Read from cache
    try:
        with open(CACHE_FILE) as f:
            cached = (json.load(f) or {}).get("limits") or {}
    except Exception:
        cached = {}

    now = time.time()
    fresh = {}
    for key, val in cached.items():
        reset = parse_reset((val or {}).get("resets_at"))
        if reset is None or reset > now:
            fresh[key] = val

    return fresh, bool(fresh)


def get_compaction_count(payload):
    """
    Finds active conversation ID and counts CHECKPOINT steps in transcript.jsonl.
    Takes < 2ms, falls back gracefully to 0 on any error.
    """
    transcript = payload.get("transcript_path")
    if not transcript or not os.path.exists(transcript):
        conv_id = (
            payload.get("conversation_id")
            or payload.get("conversationId")
            or payload.get("trajectory_id")
            or payload.get("session_id")
        )
        if not conv_id:
            try:
                conv_dir = os.path.join(CACHE_DIR, "conversations")
                wals = sorted(glob.glob(os.path.join(conv_dir, "*.db-wal")), key=os.path.getmtime, reverse=True)
                if wals:
                    conv_id = os.path.basename(wals[0]).split(".")[0]
            except Exception:
                return 0
        if not conv_id:
            return 0
        transcript = os.path.join(CACHE_DIR, "brain", conv_id, ".system_generated", "logs", "transcript.jsonl")

    if not os.path.exists(transcript):
        return 0

    count = 0
    try:
        with open(transcript, "rb") as f:
            for line in f:
                if b'"type":"CHECKPOINT"' in line:
                    count += 1
    except Exception:
        pass
    return count


# ─────────────────────────────── SEGMENTS ──────────────────────────────

LEVELS = [
    (True, True),
    (True, False),
    (False, False),
]


def limit_segment(label, ramp, data, stale, countdowns, clocks):
    if not data:
        return None
    pct = data.get("used_percentage")
    pct = max(0.0, min(100.0, float(pct))) if pct is not None else None
    reset = parse_reset(data.get("resets_at"))

    out = f"{ramp_start(ramp)}{B}{label}{R} {DASH}"
    out += f" {heat(pct)}{B}{pct:.0f}%{R}" if pct is not None else f" {SLATE}–{R}"
    if stale:
        out += f"{FAINT}~{R}"
    if reset is not None and countdowns:
        out += f" {FAINT}↻{R}{SLATE}{fmt_delta(reset - time.time())}{R}"
        if SHOW_ABSOLUTE_RESET and clocks:
            clock = fmt_clock(reset)
            if clock:
                out += f" {FAINT}({clock}){R}"
    return out


def extract_effort(payload, model_display):
    """Extract effort level (low, medium, high, max, ultracode)."""
    # Direct effort field
    eff = (payload.get("effort") or {})
    if isinstance(eff, dict):
        level = eff.get("level")
        if level:
            return str(level).lower()
    elif isinstance(eff, str):
        return eff.lower()

    for k in ("effort_level", "reasoning_effort"):
        v = payload.get(k)
        if v:
            return str(v).lower()

    # Model display name e.g. "Gemini 3.7 Flash (High)"
    if model_display:
        m = re.search(r"\((High|Medium|Med|Low|Max|Ultracode)\)", model_display, re.IGNORECASE)
        if m:
            return m.group(1).lower()

    return None


def build(p, level):
    countdowns, clocks = LEVELS[level]
    segs = []  # (priority, text)

    # ── 1. Model & Reasoning Effort
    model_info = p.get("model") or {}
    if isinstance(model_info, str):
        raw_name = model_info
        model_info = {"id": raw_name, "display_name": raw_name}
    else:
        raw_name = model_info.get("display_name") or model_info.get("id") or "Gemini"

    display_name = format_gemini_model_name(raw_name)
    hue, direction = model_hue(model_info)
    head = f"{B}{hue_grad_text(f'✦ {display_name}', hue, sweep=0.16 * direction)}{R}"

    flags = []
    effort = extract_effort(p, raw_name)
    if effort == "ultracode":
        flags.append(f"{B}{ultra_text()}{R}")
    elif effort:
        eff_key = "medium" if effort == "med" else effort
        glyph, ramp = EFFORT_STYLES.get(eff_key, ("⚡", "e_high"))
        flags.append(f"{B}{grad_text(f'{glyph}{effort}', ramp)}{R}")

    if p.get("fast_mode"):
        flags.append(f"{GOLD}⚡{R}")
    if (p.get("thinking") or {}).get("enabled") is False:
        flags.append(f"{FAINT}no-think{R}")

    if flags:
        head += " " + " ".join(flags)
    segs.append((90, head))

    # ── 2. Context Window & Compaction Proximity
    cw = p.get("context_window") or {}
    raw_used = cw.get("used_percentage")
    raw_size = cw.get("context_window_size") or cw.get("context_size")
    tokens = cw.get("total_input_tokens")
    if tokens is None:
        tokens = cw.get("current_tokens")

    try:
        budget = int(float(raw_size)) if raw_size and float(raw_size) > 0 else None
    except (TypeError, ValueError):
        budget = None

    if raw_used is not None:
        used_pct = max(0.0, min(100.0, float(raw_used)))
    elif tokens is not None and budget:
        used_pct = max(0.0, min(100.0, (float(tokens) / float(budget)) * 100.0))
    else:
        used_pct = None

    comp_count = get_compaction_count(p)

    if used_pct is not None or tokens is not None:
        used_pct = used_pct if used_pct is not None else 0.0
        ctx = f"{ramp_start('cyan')}{B}ctx{R} {DASH} {heat(used_pct)}{B}{used_pct:.0f}%{R}"
        total = fmt_count(budget) if (budget and countdowns) else None
        if total:
            ctx += f" {FAINT}of {total}{R}"
        comp_color = CRIMSON if comp_count >= 3 else (TANGERINE if comp_count >= 1 else SLATE)
        ctx += f" {FAINT}({R}{comp_color}c:{comp_count}{R}{FAINT}){R}"
        segs.append((95, ctx))

    at_limit = (
        used_pct is not None and used_pct >= 95.0
    ) or (
        budget is not None and tokens is not None and tokens >= budget
    ) or (
        bool(p.get("exceeds_200k_tokens")) and (budget is None or budget <= 200_000)
    )
    if at_limit:
        segs.append((98, f"{CRIMSON}{B}⚡compact soon{R}"))
    elif used_pct is not None and used_pct >= 80.0:
        segs.append((40, f"{TANGERINE}near-compact{R}"))

    # ── 3. Quota & Rate Limits
    limits, stale = resolve_gemini_limits(p)
    five = limit_segment("5h", "azure", limits.get("five_hour"), stale, countdowns, clocks)
    week = limit_segment("7d", "teal", limits.get("seven_day"), stale, countdowns, clocks)

    # Gemini model specific or additional bucket
    gemini_quota = (
        limits.get("gemini")
        or limits.get("gemini_pro")
        or limits.get("gemini_flash")
        or limits.get("fable")
        or limits.get("requests")
    )
    gem_label = "gemini" if ("gemini" in limits or not any(k in limits for k in ("gemini_pro", "gemini_flash"))) else "quota"
    gem = limit_segment(gem_label, "violet", gemini_quota, stale, countdowns, clocks)

    if five:
        segs.append((100, five))
    if week:
        segs.append((100, week))
    if gem:
        segs.append((99, gem))

    if not five and not week and not gem:
        segs.append((100, f"{FAINT}limits pending…{R}"))

    # ── 4. Situational Extras (Task mode, subagent, workspace, vim, tools)
    mode = p.get("task_mode") or p.get("mode")
    if mode:
        if mode in ("plan", "plan_tier"):
            segs.append((75, f"{TEAL}⌥ plan{R}"))
        elif mode == "accept-edits":
            segs.append((75, f"{TEAL}✓ edits{R}"))

    vim = (p.get("vim") or {}).get("mode")
    if vim:
        segs.append((70, f"{GOLD}{B}{vim}{R}"))

    agent = (p.get("agent") or {}).get("name") or p.get("subagent_name") or p.get("type_name")
    if agent and agent not in ("main", "root"):
        segs.append((60, f"{TEAL}⚙ {agent}{R}"))

    tool = p.get("tool_name")
    if tool:
        segs.append((55, f"{GOLD}⚡ {tool}{R}"))

    wt = (p.get("worktree") or {}).get("name") or p.get("target_branch")
    if wt:
        segs.append((50, f"{TEAL}⌥ {wt}{R}"))

    pr = p.get("pr") or {}
    if pr.get("number"):
        tag = f"{TEAL}#{pr['number']}{R}"
        if pr.get("review_state"):
            tag += f"{SLATE}:{pr['review_state']}{R}"
        segs.append((45, tag))

    if p.get("remote"):
        segs.append((35, f"{TEAL}☁{R}"))

    return segs


JOINER = f"  {SEP}  "


def line_width(segs):
    return sum(vwidth(t) for _, t in segs) + vwidth(JOINER) * max(0, len(segs) - 1)


def pack(segs, width):
    """Greedily flow segments into lines of at most width visible columns."""
    lines, cur = [], []
    for seg in segs:
        trial = cur + [seg]
        if cur and line_width(trial) > width:
            lines.append(cur)
            cur = [seg]
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def render(payload, width):
    # Preferred: one line. Shed detail (clock times, then meter width) to get there.
    for level in range(len(LEVELS)):
        segs = build(payload, level)
        if line_width(segs) <= width:
            return JOINER.join(t for _, t in segs)

    # Wrap onto up to MAX_LINES lines before shedding segments
    segs = build(payload, len(LEVELS) - 1)
    while True:
        lines = pack(segs, width)
        if len(lines) <= MAX_LINES or len(segs) <= 1:
            break
        worst = min(range(len(segs)), key=lambda i: (segs[i][0], -i))
        segs.pop(worst)
    return "\n".join(JOINER.join(t for _, t in line) for line in lines)


def main():
    try:
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input) if raw_input.strip() else {}
    except Exception:
        payload = {}

    try:
        with open(DEBUG_FILE, "w") as f:
            json.dump(payload, f, indent=2)
    except Exception:
        pass

    if os.environ.get("AGY_STATUSLINE_DEBUG") or os.environ.get("CC_STATUSLINE_DEBUG"):
        probe = {}
        for nm, st in (("stdin", sys.stdin), ("stdout", sys.stdout), ("stderr", sys.stderr)):
            try:
                probe[nm] = os.get_terminal_size(st.fileno()).columns
            except Exception as e:
                probe[nm] = f"ERR {type(e).__name__}"
        try:
            fd = os.open("/dev/tty", os.O_RDONLY)
            try:
                probe["/dev/tty"] = os.get_terminal_size(fd).columns
            finally:
                os.close(fd)
        except Exception as e:
            probe["/dev/tty"] = f"ERR {type(e).__name__}"
        probe["COLUMNS_env"] = os.environ.get("COLUMNS", "<unset>")
        probe["resolved"] = term_width(payload=payload)
        try:
            with open(DEBUG_FILE, "w") as f:
                json.dump({"width_probe": probe, "payload": payload}, f, indent=2, sort_keys=True)
        except Exception:
            pass

    print(render(payload, max(20, term_width(payload=payload) - 2)))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # never let the status line break the TUI
        print(f"{CRIMSON}statusline error:{R} {SLATE}{exc}{R}")
