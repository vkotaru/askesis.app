/**
 * Challenge sets tapped but not yet logged.
 *
 * They began as component state, so anything that reloaded the page lost
 * them, and accepting the update prompt reloads the page. On 2026-12-02 that
 * cost someone half a day's sets. Two guards came out of it, and both are
 * needed:
 *
 * - The draft is kept in localStorage, keyed by account, challenge and date,
 *   so a reload, a crash or a closed tab restores it. It is a draft, not data:
 *   pressing Log turns it into a real activity through the offline queue,
 *   and a draft from another day is ignored.
 * - `challengeDraftCount` lets SWUpdatePrompt hold the prompt while sets are
 *   queued, the same rule it already applies to a running workout.
 */
import { writable } from 'svelte/store';

export const challengeDraftCount = writable(0);

const PREFIX = 'askesis.challengeDraft.';

function key(userId: number, challengeId: number, date: string) {
  return `${PREFIX}${userId}.${challengeId}.${date}`;
}

export function readDraft(userId: number, challengeId: number, date: string): Record<string, number[]> {
  try {
    const raw = localStorage.getItem(key(userId, challengeId, date));
    const v = raw ? JSON.parse(raw) : null;
    if (!v || typeof v !== 'object') return {};
    const out: Record<string, number[]> = {};
    for (const [name, sets] of Object.entries(v)) {
      if (Array.isArray(sets)) out[name] = sets.filter((n) => typeof n === 'number' && n > 0);
    }
    return out;
  } catch {
    return {};
  }
}

export function writeDraft(userId: number, challengeId: number, date: string, draft: Record<string, number[]>) {
  try {
    // Drop drafts from earlier days first; they can no longer be logged here.
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const k = localStorage.key(i);
      if (k?.startsWith(PREFIX) && k !== key(userId, challengeId, date)) localStorage.removeItem(k);
    }
    if (Object.values(draft).some((s) => s.length)) localStorage.setItem(key(userId, challengeId, date), JSON.stringify(draft));
    else localStorage.removeItem(key(userId, challengeId, date));
  } catch {
    /* private window or full storage: the in-memory queue still works */
  }
}
