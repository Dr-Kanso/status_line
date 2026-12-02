/**
 * Segment 4 — this billing month's spend.
 *
 *   $0.28 mo (95% saved · 99% hit)
 *
 * `saved` is the month's actual cost against what the same tokens would have
 * cost with no cache hits, both priced at the account's own discounted rates;
 * `hit` is cached / (input + cached). Both are derived from the item list in
 * ~/.deepinfra/.usage_cache.json, so nothing is hardcoded.
 *
 * The balance is a separate provider (balance.mjs) so it can carry its own
 * colour. A `~` marks a value older than the cache's TTL.
 */

import { fmtMoney, monthMetrics, refreshMeters } from './common.mjs';

export default function monthSegment({ session } = {}) {
  refreshMeters(session?.model);

  const month = monthMetrics();
  const text = fmtMoney(month.cost);
  if (text === null) return '';

  const details = [];
  if (month.savedPct !== null) details.push(`${Math.round(month.savedPct)}% saved`);
  if (month.hitPct !== null) details.push(`${Math.round(month.hitPct)}% hit`);

  let out = `${text} mo`;
  if (details.length > 0) out += ` (${details.join(' · ')})`;
  if (month.stale) out += '~';
  return out;
}
