/**
 * Challenge sets tapped (and notes typed) but not yet logged.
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

export interface ChallengeDraft {
  sets: Record<string, number[]>;
  /** A note per movement ("lower back sore"), sent as that movement's note. */
  notes: Record<string, string>;
  /** A note on the whole session. */
  dayNote: string;
}

export const emptyDraft = (): ChallengeDraft => ({ sets: {}, notes: {}, dayNote: '' });

export function draftSize(d: ChallengeDraft) {
  const sets = Object.values(d.sets).reduce((n, x) => n + x.length, 0);
  const notes = Object.values(d.notes).filter((x) => x.trim()).length + (d.dayNote.trim() ? 1 : 0);
  return { sets, notes };
}

function cleanSets(v: unknown): Record<string, number[]> {
  const out: Record<string, number[]> = {};
  if (!v || typeof v !== 'object') return out;
  for (const [name, sets] of Object.entries(v)) {
    if (Array.isArray(sets)) out[name] = sets.filter((n) => typeof n === 'number' && n > 0);
  }
  return out;
}

export function readDraft(userId: number, challengeId: number, date: string): ChallengeDraft {
  try {
    const raw = localStorage.getItem(key(userId, challengeId, date));
    const v = raw ? JSON.parse(raw) : null;
    if (!v || typeof v !== 'object') return emptyDraft();
    // v2.26.1 stored the sets map alone, at the top level.
    if (!('sets' in v) || Array.isArray(v.sets)) return { ...emptyDraft(), sets: cleanSets(v) };
    const notes: Record<string, string> = {};
    for (const [name, n] of Object.entries(v.notes ?? {})) if (typeof n === 'string') notes[name] = n;
    return { sets: cleanSets(v.sets), notes, dayNote: typeof v.dayNote === 'string' ? v.dayNote : '' };
  } catch {
    return emptyDraft();
  }
}

export function writeDraft(userId: number, challengeId: number, date: string, draft: ChallengeDraft) {
  try {
    // Drop this account's drafts from earlier days; they can no longer be
    // logged. Only this account's: a shared phone holds the other person's.
    const mine = `${PREFIX}${userId}.`;
    for (let i = localStorage.length - 1; i >= 0; i--) {
      const k = localStorage.key(i);
      if (k?.startsWith(mine) && k !== key(userId, challengeId, date)) localStorage.removeItem(k);
    }
    const { sets, notes } = draftSize(draft);
    if (sets || notes) localStorage.setItem(key(userId, challengeId, date), JSON.stringify(draft));
    else localStorage.removeItem(key(userId, challengeId, date));
  } catch {
    /* private window or full storage: the in-memory queue still works */
  }
}
