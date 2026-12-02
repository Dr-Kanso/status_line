/**
 * Segment 1 — model and reasoning effort.
 *
 *   ✦ DeepSeek-V4.1-Flash-1017 ⚡high
 *
 * The id is shown exactly as the provider bills it (only the vendor namespace
 * `deepseek-ai/` is dropped), so a snapshot bump like `-1017` stays visible.
 *
 * Effort glyphs: · low, ⚡ high, ✸ max — the only three values
 * `resolveReasoningEffort()` can produce.
 */

import { modelIdOf, prettyModel, sessionEntry } from './common.mjs';

const EFFORT_GLYPH = { low: '·', high: '⚡', max: '✸' };

export default function modelSegment({ projectRoot, session }) {
  if (!session) return '';
  const entry = sessionEntry(projectRoot, session);
  const name = prettyModel(modelIdOf(session, entry));

  let suffix = '';
  if (session.thinkingEnabled === false) {
    suffix = ' no-think';
  } else if (session.reasoningEffort) {
    const effort = String(session.reasoningEffort);
    suffix = ` ${EFFORT_GLYPH[effort] || '⌁'}${effort}`;
  }

  return `✦ ${name}${suffix}`;
}
