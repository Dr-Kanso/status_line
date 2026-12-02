/**
 * Segment 2 — context window occupancy, with the block bar.
 *
 *   144.3K/1M [▓▓░░░░░░░░] 14%
 *
 * No label: the `K/1M` pair and the bar read as context on their own, and the
 * segment is the first thing on its line.
 *
 * Mirrors the CLI's own formatContextUsage(): 10 blocks, ▓ filled, ░ empty,
 * 1024-based token counts. `activeTokens` is the last response's total (the
 * same number the built-in line used), and `maxContextTokens` comes from
 * settings.contextWindow.
 */

import { contextWindowOf, fmtTokens, modelIdOf, num, sessionEntry } from './common.mjs';

const BAR_WIDTH = 10;
const FILLED = '\u2593'; // ▓
const EMPTY = '\u2591'; // ░

export default function ctxSegment({ projectRoot, session }) {
  if (!session) return '';

  const entry = sessionEntry(projectRoot, session);
  const size = contextWindowOf(session, modelIdOf(session, entry));
  const used = num(session.activeTokens);
  if (!size) return fmtTokens(used);

  const ratio = Math.max(0, Math.min(1, used / size));
  const filled = Math.round(ratio * BAR_WIDTH);
  const bar = FILLED.repeat(filled) + EMPTY.repeat(BAR_WIDTH - filled);
  const percent = Math.min(100, Math.round(ratio * 100));

  return `${fmtTokens(used)}/${fmtTokens(size)} [${bar}] ${percent}%`;
}
