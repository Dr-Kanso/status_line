/**
 * Shared helpers for the Deep Code status line.
 *
 * Deep Code's `statusline` setting calls each `type: "module"` provider as
 *
 *     providerFn({ projectRoot, session })
 *
 * where `session` is the CLI's own getSessionInfo() snapshot:
 *
 *     { activeSessionId, messageCount, requestCount, totalTokens, activeTokens,
 *       maxContextTokens, model, thinkingEnabled, reasoningEffort, toolUsage }
 *
 * That snapshot has no cost figures, so per-session spend is read from
 * ~/.deepcode/projects/<slug>/sessions-index.json, whose entries carry a
 * `usage` block (prompt/completion/cached tokens + estimated_cost) maintained
 * by the CLI itself.
 *
 * The account-wide meters (~/.deepinfra/*.json) are written by fetch.py in
 * this directory (same files and schema as ~/.claude/statusline.py, so either
 * tool can read them); we only read them here.
 */

import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

export const HOME = os.homedir();
export const PROJECTS_DIR = path.join(HOME, '.deepcode', 'projects');
export const DEEPINFRA_DIR = path.join(HOME, '.deepinfra');

export function readJson(file, fallback = null) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return fallback;
  }
}

export function num(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}

export function numOrNull(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

/* ─────────────────────────── session index ─────────────────────────── */

const slugOf = (value) => String(value || '').replace(/[^A-Za-z0-9]+/g, '-');

let candidateCache = { at: 0, files: [] };

function indexFiles(projectRoot) {
  const now = Date.now();
  if (now - candidateCache.at < 30_000 && candidateCache.files.length > 0) {
    return candidateCache.files;
  }
  const direct = path.join(PROJECTS_DIR, slugOf(projectRoot), 'sessions-index.json');
  const files = [direct];
  try {
    for (const dir of fs.readdirSync(PROJECTS_DIR)) {
      const file = path.join(PROJECTS_DIR, dir, 'sessions-index.json');
      if (file !== direct) files.push(file);
    }
  } catch {
    /* no projects yet */
  }
  candidateCache = { at: now, files };
  return files;
}

// sessions-index.json is rewritten on every request; re-parse only when it moves.
const indexCache = new Map();

export function sessionEntry(projectRoot, session) {
  const id = session?.activeSessionId;
  if (!id) return null;
  for (const file of indexFiles(projectRoot)) {
    let stat;
    try {
      stat = fs.statSync(file);
    } catch {
      continue;
    }
    const key = `${file}:${stat.mtimeMs}:${stat.size}`;
    let doc = indexCache.get(key);
    if (doc === undefined) {
      doc = readJson(file, null);
      indexCache.set(key, doc);
      if (indexCache.size > 8) indexCache.delete(indexCache.keys().next().value);
    }
    const entry = (doc?.entries || []).find((item) => item?.id === id);
    if (entry) return entry;
  }
  return null;
}

export function usageOf(entry) {
  const usage = entry?.usage || {};
  const prompt = num(usage.prompt_tokens);
  const cached = num(usage.prompt_tokens_details?.cached_tokens);
  const completion = num(usage.completion_tokens);
  const reasoning = num(usage.completion_tokens_details?.reasoning_tokens);
  const cost = numOrNull(usage.estimated_cost);
  const perModel = entry?.usagePerModel || {};
  const requests = Object.values(perModel).reduce((sum, item) => sum + num(item?.total_reqs), 0);
  return {
    prompt,
    cached,
    completion,
    reasoning,
    cost,
    requests,
    hitPct: prompt > 0 ? (cached / prompt) * 100 : null,
    models: Object.keys(perModel),
  };
}

/* ───────────────────────────── formatting ──────────────────────────── */

/**
 * Byte-for-byte the CLI's own formatTokenCount(): uppercase K/M, always one
 * decimal, so the context bar reads exactly like the built-in one did
 * (`214.6K/1M`).
 */
export function fmtTokens(value) {
  const n = num(value);
  if (n <= 0) return '0';
  if (n >= 1024 * 1024) return `${Number((n / (1024 * 1024)).toFixed(1))}M`;
  if (n >= 1024) return `${Number((n / 1024).toFixed(1))}K`;
  return String(Math.round(n));
}

export function fmtMoney(value, digits = 2) {
  if (value === null || value === undefined) return null;
  return `$${value.toFixed(digits)}`;
}

/** Accepts a number of tokens or a `1M` / `512K` style string. */
export function parseTokenSize(value) {
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) return value;
  if (typeof value !== 'string') return null;
  const match = /^\s*(\d+(?:\.\d+)?)\s*([kKmM]?)\s*$/.exec(value);
  if (!match) return null;
  const size = Number(match[1]);
  const suffix = match[2].toLowerCase();
  if (!Number.isFinite(size) || size <= 0) return null;
  if (suffix === 'k') return Math.round(size * 1024);
  if (suffix === 'm') return Math.round(size * 1024 * 1024);
  return Math.round(size);
}

/* ─────────────────────────────── model ─────────────────────────────── */

/** Prefer the id the CLI actually billed, then the configured one. */
export function modelIdOf(session, entry) {
  const billed = usageOf(entry).models;
  if (billed.length === 1) return billed[0];
  if (session?.model) return session.model;
  const settings = readJson(path.join(HOME, '.deepcode', 'settings.json'), null);
  return settings?.env?.MODEL || billed[0] || '';
}

/** 'deepseek-ai/DeepSeek-V4.1-Flash-1017' -> 'DeepSeek-V4.1-Flash-1017'. */
export function prettyModel(id) {
  // Only the vendor namespace is dropped: the id is otherwise shown exactly as
  // billed, so snapshot suffixes like `-1017` stay visible.
  const name = String(id || '').split('/').pop() || '';
  return name || 'model';
}

export function contextWindowOf(session, modelId) {
  const configured = parseTokenSize(session?.maxContextTokens);
  if (configured) return configured;
  if (/deepseek/i.test(String(modelId || ''))) return 1_048_576;
  return null;
}

/* ───────────────────────────── deepinfra ───────────────────────────── */

export const usageCache = () =>
  readJson(path.join(DEEPINFRA_DIR, '.usage_cache.json'), null);
export const balanceCache = () =>
  readJson(path.join(DEEPINFRA_DIR, '.balance_cache.json'), null);

/**
 * Per-model rates from DeepInfra's catalogue, in dollars per million tokens.
 * Falls back to a shorter key (`...-1017` -> `...-Flash`) when the exact id is
 * not cached.
 */
export function pricingOf(modelId) {
  const cache = readJson(path.join(DEEPINFRA_DIR, '.pricing_cache.json'), null) || {};
  let id = String(modelId || '');
  while (id) {
    const entry = cache[id];
    if (entry && Number.isFinite(entry.p_in) && Number.isFinite(entry.p_out)) {
      return {
        pIn: entry.p_in,
        pCache: Number.isFinite(entry.p_cache) ? entry.p_cache : entry.p_in,
        pOut: entry.p_out,
      };
    }
    const shorter = id.replace(/[-_.][^-_.]*$/, '');
    if (shorter === id) break;
    id = shorter;
  }
  return null;
}

/**
 * Split a session's spend into prompt-cache hits and everything else, the same
 * way statusline.py does. `uncached` covers uncached prompt tokens plus
 * completion tokens; the two halves add up to the CLI's estimated_cost.
 */
export function costSplit(usage, pricing) {
  if (!pricing) return null;
  const uncachedPrompt = Math.max(0, usage.prompt - usage.cached);
  const cached = (usage.cached * pricing.pCache) / 1_000_000;
  const uncached = (uncachedPrompt * pricing.pIn + usage.completion * pricing.pOut) / 1_000_000;
  return { cached, uncached, total: cached + uncached };
}

/**
 * Current billing month from /payment/usage. `total_cost` is in cents, and each
 * item's `rate` is cents per token, so `rate * units` is also cents — which is
 * what makes the `saved` percentage comparable to `total_cost`.
 */
export function monthMetrics() {
  const cache = usageCache();
  const month = cache?.month;
  if (!month) return { cost: null, savedPct: null, hitPct: null, stale: false };

  const byType = {};
  for (const item of month.items || []) {
    if (item?.pricing_type) byType[item.pricing_type] = item;
  }
  const units = (type) => num(byType[type]?.units);
  const rate = (type) => num(byType[type]?.rate);

  const cached = units('cached_tokens');
  const prompt = units('input_tokens') + cached;
  const cost = typeof month.total_cost === 'number' ? month.total_cost / 100 : null;

  const baselineCents = prompt * rate('input_tokens') + units('output_tokens') * rate('output_tokens');
  const savedPct =
    cost !== null && baselineCents > 0
      ? Math.max(0, Math.min(100, (1 - (cost * 100) / baselineCents) * 100))
      : null;

  // fetch.py refetches every 120s, so a healthy cache stays under ~240s; mark
  // it stale only past that, or `~` would flash on every cycle.
  const age = Date.now() / 1000 - num(cache.fetched_at);
  return {
    cost,
    savedPct,
    hitPct: prompt > 0 ? (cached / prompt) * 100 : null,
    stale: age > 240,
  };
}

/** (dollars, stale) of remaining credit, mirroring statusline.py's formula. */
export function balance() {
  const cache = balanceCache();
  if (cache?.credit === null || cache?.credit === undefined) return { value: null, stale: false };
  const left = Math.max(0, Math.abs(Number(cache.credit)) - num(cache.cloud_recent));
  const age = Date.now() / 1000 - num(cache.time);
  return { value: left, stale: age > 1860 };
}

/* ──────────────────────────── cache warming ─────────────────────────── */

const REFRESH_EVERY_MS = 120_000;
const FETCH_SCRIPT = path.join(HOME, '.deepcode', 'statusline', 'fetch.py');

// Module state is shared by every provider that imports this file, so the gate
// holds across segments even though two of them call it.
let lastRefresh = 0;

/**
 * Kick off a detached fetch.py at most once per REFRESH_EVERY_MS. Never blocks
 * the render: the segments read whatever is on disk right now.
 */
export function refreshMeters(modelId) {
  if (Date.now() - lastRefresh < REFRESH_EVERY_MS) return;
  lastRefresh = Date.now();
  try {
    const child = spawn('python3', [FETCH_SCRIPT, modelId || ''], {
      stdio: 'ignore',
      detached: true,
    });
    child.on('error', () => {});
    child.unref();
  } catch {
    /* the meters simply stay stale */
  }
}
