#!/usr/bin/env python3
"""Refresh the DeepInfra billing caches used by the Deep Code status line.

Writes the same two files, in the same schema, that ~/.claude/statusline.py
maintains, so either tool can read them:

    ~/.deepinfra/.usage_cache.json    {month, fetched_at, attempted_at}
    ~/.deepinfra/.balance_cache.json  {credit, cloud_recent, time}
    ~/.deepinfra/.pricing_cache.json  {model: {p_in, p_cache, p_out, ...}}

Unlike statusline.py this is invoked directly by the status line (detached, at
most every couple of minutes), so the meters stay live even when Claude Code is
not running, and it refetches on a much shorter cycle than statusline.py's
300s USAGE_TTL.

Usage:  fetch.py [model-id]

Every write is atomic and only happens on success; a failed fetch leaves the
previous values untouched and records `last_error` instead.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

HOME = os.path.expanduser("~")
DEEPINFRA = os.path.join(HOME, ".deepinfra")
KEY_FILE = os.path.join(DEEPINFRA, "api_key")
USAGE_FILE = os.path.join(DEEPINFRA, ".usage_cache.json")
BALANCE_FILE = os.path.join(DEEPINFRA, ".balance_cache.json")
PRICING_FILE = os.path.join(DEEPINFRA, ".pricing_cache.json")

API_BASE = os.environ.get("DEEPINFRA_API_BASE", "https://api.deepinfra.com")
TIMEOUT = 8.0
PRICING_TTL = 3600


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f) or {}
    except Exception:
        return {}


def atomic_write(path, obj):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "w") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except Exception:
            pass


def api_key():
    try:
        with open(KEY_FILE) as f:
            return f.read().strip()
    except Exception:
        return ""


def get(path, key):
    req = urllib.request.Request(
        API_BASE + path, headers={"Authorization": "Bearer " + key}
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode())


def refresh_usage(key):
    cached = read_json(USAGE_FILE)
    now = time.time()
    try:
        data = get("/payment/usage?from=current", key)
        months = data.get("months") or []
        if not months:
            raise ValueError("no months in payload")
        atomic_write(USAGE_FILE, {"month": months[0], "fetched_at": now, "attempted_at": now})
    except Exception as exc:
        cached["attempted_at"] = now
        cached["last_error"] = ("%s: %s" % (type(exc).__name__, exc))[:200]
        atomic_write(USAGE_FILE, cached)


def refresh_balance(key):
    cached = read_json(BALANCE_FILE)
    now = time.time()
    try:
        data = get("/payment/checklist", key)
        stripe = data.get("stripe_balance")
        credit = abs(float(stripe)) if stripe is not None and float(stripe) < 0 else 0.0
        atomic_write(
            BALANCE_FILE,
            {
                "credit": credit,
                "cloud_recent": float(data.get("recent") or 0.0),
                "time": now,
            },
        )
    except Exception as exc:
        cached["time"] = now
        cached["last_error"] = ("%s: %s" % (type(exc).__name__, exc))[:200]
        atomic_write(BALANCE_FILE, cached)


def refresh_pricing(key, model_id):
    if not model_id:
        return
    cache = read_json(PRICING_FILE)
    entry = cache.get(model_id) or {}
    if time.time() - entry.get("time", 0) < PRICING_TTL:
        return
    try:
        data = get("/models/" + urllib.parse.quote(model_id), key)
        pricing = data.get("pricing") or {}
        cents_in = pricing.get("cents_per_input_token")
        cents_out = pricing.get("cents_per_output_token")
        if not cents_in or not cents_out:
            raise ValueError("no pricing in payload")
        discount = float(pricing.get("discount") or 0.0)
        p_in = cents_in * 10000.0 * (1.0 - discount)
        p_out = cents_out * 10000.0 * (1.0 - discount)
        p_cache = p_in * float(pricing.get("rate_per_input_token_cached") or 0.0)
        cache[model_id] = {
            "p_in": p_in,
            "p_cache": p_cache,
            "p_out": p_out,
            "discount": discount,
            "list_in": cents_in * 10000.0,
            "time": time.time(),
        }
        atomic_write(PRICING_FILE, cache)
    except Exception as exc:
        entry["last_error"] = ("%s: %s" % (type(exc).__name__, exc))[:200]
        entry["time"] = time.time()
        cache[model_id] = entry
        atomic_write(PRICING_FILE, cache)


def main():
    key = api_key()
    if not key:
        return 0
    model_id = sys.argv[1] if len(sys.argv) > 1 else ""
    refresh_usage(key)
    refresh_balance(key)
    refresh_pricing(key, model_id)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
