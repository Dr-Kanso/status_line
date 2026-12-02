/**
 * Segment 5 — remaining DeepInfra credit.
 *
 *   $31.23 bal
 *
 * Split out of the month meter so it can carry its own colour. Reads
 * ~/.deepinfra/.balance_cache.json, which fetch.py rewrites from
 * /payment/checklist; `credit` is the absolute value of the (negative) Stripe
 * balance and `cloud_recent` is spend not yet reflected in it.
 *
 * A `~` marks a value older than the cache's TTL.
 */

import { balance, fmtMoney, refreshMeters } from './common.mjs';

export default function balanceSegment({ session } = {}) {
  refreshMeters(session?.model);

  const credit = balance();
  const text = fmtMoney(credit.value);
  if (text === null) return '';

  return `${text} bal${credit.stale ? '~' : ''}`;
}
