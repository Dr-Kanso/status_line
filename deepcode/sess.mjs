/**
 * Segment 3 — this conversation's spend, split by prompt-cache hits.
 *
 *   $0.016 sess ($0.005 c · $0.012 raw)
 *
 * `usage.estimated_cost` is the CLI's own figure for the session (persisted in
 * sessions-index.json, accumulating across requests). The two halves are
 * recomputed from DeepInfra's catalogue rates — cached tokens at the cache rate,
 * everything else (uncached prompt + completion) at the full rates — and they
 * add up to that same figure.
 *
 * `maxLength` must be raised in settings.json (default 40 is too short).
 */

import { costSplit, fmtMoney, modelIdOf, pricingOf, sessionEntry, usageOf } from './common.mjs';

export default function sessionSpendSegment({ projectRoot, session }) {
  if (!session?.activeSessionId) return '';

  const entry = sessionEntry(projectRoot, session);
  const usage = usageOf(entry);
  const total = fmtMoney(usage.cost, 3);
  if (total === null) return '';

  const split = costSplit(usage, pricingOf(modelIdOf(session, entry)));
  if (!split) return `${total} sess`;

  return `${total} sess (${fmtMoney(split.cached, 3)} c · ${fmtMoney(split.uncached, 3)} raw)`;
}
