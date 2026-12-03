<script lang="ts">
  /**
   * The challenge board: today's targets with tap-to-count logging, and one
   * dot grid per person (you, plus anyone who shares their activities with
   * you).
   *
   * Nothing here ticks a day off. Tapping "+10" queues a set; "Log" saves the
   * queued sets as an ordinary strength session through offlineApi, so it
   * works offline and shows up in Activities, Trends and the connector like
   * any other workout. The server then counts the day from those sessions
   * (app/challenges.py), so the board can never disagree with the history.
   *
   * The plan itself is made through the Claude connector (save_challenge) —
   * there is no editor here on purpose; describing a 30-day progression in
   * words and letting Claude write the 30 rows is the faster path.
   *
   * Reads are network-first with the last good board kept in localStorage, so
   * an offline open still shows the grid. That cache is a convenience only;
   * the logged sets themselves go through the real offline queue.
   */
  import { onDestroy, onMount } from 'svelte';
  import { Flame, Timer, Plus, X, Check, Moon, Trophy, Loader2, Square, Play, Info, PlayCircle, ChevronDown, MessageSquare } from 'lucide-svelte';
  import { clsx } from 'clsx';
  import { api, ApiError, type ChallengeBoard, type ChallengeDay, type ChallengeProgress, type ChallengeTargetProgress } from '$lib/api/client';
  import { offlineApi } from '$lib/stores/data';
  import ChallengeNoteLine from '$lib/components/ChallengeNoteLine.svelte';
  import { challengeDraftCount, draftSize, readDraft, writeDraft } from '$lib/stores/challenge';

  const CACHE_KEY = 'askesis.challengeBoard';
  const MILESTONES = [7, 14, 21, 30];

  let board: ChallengeBoard | null = null;
  let loading = true;
  let stale = false;
  let error = '';
  let selected: Record<number, number | null> = {}; // user_id -> day being inspected

  // Queued sets per target name: reps or seconds, one entry per set.
  let pending: Record<string, number[]> = {};
  // Notes written today, sent with the next Log: per movement and for the
  // session. Claude reads them back through get_challenge (session_notes).
  let notes: Record<string, string> = {};
  let dayNote = '';
  let noteOpen: Record<string, boolean> = {};
  // Server limits (routers/activities.py): ExerciseCreate.notes 500,
  // ActivityCreate.notes 2000. The day note leaves room for movement notes
  // that land in the session note (see logPending).
  const EX_NOTE_MAX = 500;
  const DAY_NOTE_MAX = 1000;
  const SESSION_NOTE_MAX = 2000;
  let saving = false;
  let celebrate = false;

  // The hold timer.
  let timerFor: string | null = null;
  let timerStart = 0;
  let timerNow = 0;
  let timerHandle: ReturnType<typeof setInterval> | null = null;
  let timerBuzzed = false;

  onMount(load);
  onDestroy(() => {
    stopTicker();
    challengeDraftCount.set(0);
  });

  function readCache(): ChallengeBoard | null {
    try {
      const raw = localStorage.getItem(CACHE_KEY);
      return raw ? (JSON.parse(raw) as ChallengeBoard) : null;
    } catch {
      return null;
    }
  }

  function writeCache(b: ChallengeBoard) {
    try {
      localStorage.setItem(CACHE_KEY, JSON.stringify(b));
    } catch {
      /* private window or full storage: the page still works */
    }
  }

  // Once per open: folds a day logged in several sittings (offline, or
  // before logs were merged) into one session. Then the board is read.
  let merged = false;
  async function load() {
    try {
      if (!merged) {
        merged = true;
        await api.mergeChallengeSessions().catch(() => undefined);
      }
      board = await api.getChallengeBoard();
      writeCache(board);
      restoreDraft();
      stale = false;
      error = '';
    } catch {
      const cached = readCache();
      if (cached) {
        board = cached;
        stale = true;
        restoreDraft();
      } else {
        error = navigator.onLine ? 'Could not load the challenge.' : 'Offline, and no saved copy of the board yet.';
      }
    } finally {
      loading = false;
    }
  }

  $: me = board?.people.find((p) => p.is_me) ?? null;
  $: mine = me?.challenge ?? null;
  $: todayEntry = mine && mine.today_day ? mine.days[mine.today_day - 1] : null;
  $: others = board?.people.filter((p) => !p.is_me) ?? [];
  $: everyoneDoneToday =
    !!board &&
    board.people.length > 1 &&
    board.people.every((p) => {
      const c = p.challenge;
      if (!c || !c.today_day) return false;
      const s = c.days[c.today_day - 1].status;
      return s === 'done' || s === 'rest';
    }) &&
    // A day everyone rested is not a team effort worth a banner.
    board.people.some((p) => p.challenge?.today_day && p.challenge.days[p.challenge.today_day - 1].status === 'done');
  $: pendingCount = Object.values(pending).reduce((n, sets) => n + sets.length, 0);
  $: noteCount = draftSize({ sets: {}, notes, dayNote }).notes;
  $: challengeDraftCount.set(pendingCount + noteCount);

  // Queued sets survive a reload (see lib/stores/challenge.ts). Restored once,
  // from load() when the board first arrives; saved on every change after.
  // The restore is imperative on purpose: a reactive block that assigns
  // `pending` does not re-run the blocks above it in the same tick, so
  // pendingCount stayed 0 and the restored sets had no Log button.
  let draftRestored = false;
  function draftKeyOf(b: ChallengeBoard | null) {
    const p = b?.people.find((x) => x.is_me);
    const c = p?.challenge;
    const d = c?.today_day ? c.days[c.today_day - 1] : null;
    return p && c && d && d.status !== 'rest' ? ([p.user_id, c.id, d.date] as const) : null;
  }
  function restoreDraft() {
    const k = draftKeyOf(board);
    if (draftRestored || !k) return;
    draftRestored = true;
    const saved = readDraft(...k);
    if (!Object.values(pending).some((x) => x.length)) pending = saved.sets;
    if (!Object.values(notes).some((x) => x.trim())) notes = saved.notes;
    if (!dayNote.trim()) dayNote = saved.dayNote;
    noteOpen = Object.fromEntries(Object.entries(notes).filter(([, n]) => n.trim()).map(([k2]) => [k2, true]));
  }
  $: draftKey = draftKeyOf(board);
  $: if (draftKey && draftRestored) writeDraft(...draftKey, { sets: pending, notes, dayNote });

  function fmtSecs(s: number) {
    const m = Math.floor(s / 60);
    const r = Math.round(s % 60);
    return m ? `${m}:${String(r).padStart(2, '0')}` : `${r}s`;
  }

  function doneOf(t: ChallengeTargetProgress, q: Record<string, number[]> = pending) {
    const queued = (q[t.name] ?? []).reduce((a, b) => a + b, 0);
    return (t.target_reps != null ? t.done_reps : t.done_seconds) + queued;
  }

  function goalOf(t: ChallengeTargetProgress) {
    return t.target_reps ?? t.target_seconds ?? 0;
  }

  function pct(t: ChallengeTargetProgress, q: Record<string, number[]> = pending) {
    if (t.logged_without_numbers) return 100;
    const g = goalOf(t);
    return g ? Math.min(100, Math.round((doneOf(t, q) / g) * 100)) : 0;
  }

  function dayPct(day: ChallengeDay | null, q: Record<string, number[]> = pending) {
    if (!day || !day.targets.length) return day?.status === 'done' ? 100 : 0;
    return Math.round(day.targets.reduce((a, t) => a + pct(t, q), 0) / day.targets.length);
  }

  function addSet(name: string, amount: number) {
    pending = { ...pending, [name]: [...(pending[name] ?? []), amount] };
    try {
      navigator.vibrate?.(15);
    } catch {
      /* not supported */
    }
  }

  // A whole set typed in (15 reps is one set, not a 10 and a 5).
  let typed: Record<string, string> = {};
  function addTyped(name: string) {
    const v = Math.round(Number(typed[name]));
    if (!Number.isFinite(v) || v <= 0 || v > 10000) return;
    addSet(name, v);
    typed = { ...typed, [name]: '' };
  }

  // Tapping a movement's name shows how to do it.
  let howOpen: string | null = null;
  function howTo(t: ChallengeTargetProgress) {
    return t.catalog_id != null ? (mine?.movements?.[String(t.catalog_id)] ?? null) : null;
  }
  function safeUrl(u: string | null | undefined) {
    // Only web links: the URL came from the library, which the connector writes.
    return u && /^https?:\/\//i.test(u) ? u : null;
  }

  function removeSet(name: string, index: number) {
    const sets = [...(pending[name] ?? [])];
    sets.splice(index, 1);
    pending = { ...pending, [name]: sets };
  }

  // ── Hold timer ──
  function startTimer(name: string) {
    stopTicker();
    timerFor = name;
    timerStart = Date.now();
    timerNow = timerStart;
    timerBuzzed = false;
    timerHandle = setInterval(() => {
      timerNow = Date.now();
      const t = todayEntry?.targets.find((x) => x.name === timerFor);
      if (t && !timerBuzzed && goalOf(t) - doneOf(t) > 0 && elapsed() >= goalOf(t) - doneOf(t)) {
        timerBuzzed = true;
        try {
          navigator.vibrate?.([120, 80, 120]);
        } catch {
          /* not supported */
        }
      }
    }, 200);
  }

  function elapsed() {
    return Math.floor((timerNow - timerStart) / 1000);
  }

  function stopTimer() {
    if (timerFor && elapsed() > 0) addSet(timerFor, elapsed());
    stopTicker();
  }

  function stopTicker() {
    if (timerHandle) clearInterval(timerHandle);
    timerHandle = null;
    timerFor = null;
  }

  async function logPending() {
    if (!mine || !todayEntry || !(pendingCount || noteCount) || saving) return;
    saving = true;
    const wasDone = todayEntry.status === 'done';
    try {
      const note = (name: string) => (notes[name] ?? '').trim();
      const exercises = todayEntry.targets
        .filter((t) => (pending[t.name] ?? []).length)
        .map((t, i) => ({
          name: t.name,
          catalog_id: t.catalog_id,
          position: i,
          notes: note(t.name) || undefined,
          sets_detail: (pending[t.name] ?? []).map((v, j) => ({
            set_number: j + 1,
            set_type: 'working' as const,
            reps: t.target_reps != null ? v : null,
            duration_seconds: t.target_reps != null ? null : v,
          })),
        }));
      // A note for a movement with no sets this time cannot ride on an
      // exercise row: a movement logged without sets counts as done
      // (challenges.py, "did it, no numbers"). It goes on the session's note
      // instead, named, which get_challenge reads back the same way.
      let sessionNote = [
        dayNote.trim(),
        ...todayEntry.targets
          .filter((t) => !(pending[t.name] ?? []).length && note(t.name))
          .map((t) => `${t.name}: ${note(t.name)}`),
      ]
        .filter(Boolean)
        .join('\n');
      // The server refuses a longer one (ActivityCreate.notes), and a refused
      // create would sit in the offline queue failing. Only reachable by
      // writing essays in several boxes at once; the day note itself is
      // capped well below it.
      if (sessionNote.length > SESSION_NOTE_MAX) sessionNote = sessionNote.slice(0, SESSION_NOTE_MAX - 1) + '…';
      const session = {
        // The day on screen, not the phone's clock: they differ for a page
        // left open over midnight, or a phone and server in different time
        // zones, and the sets belong to the day the person was looking at.
        date: todayEntry.date,
        name: `${mine.name} · Day ${todayEntry.day}${exercises.length ? '' : ' · note'}`,
        activity_type: 'strength' as const,
        notes: sessionNote || undefined,
        exercises,
      };
      // Into the day's one session: each Log used to be a session of its
      // own, so a day done in three sittings read as three workouts. Offline
      // (or a server without the endpoint) it queues as its own session, and
      // the server folds it in on the next log or page open.
      try {
        await api.logChallengeSession(session);
      } catch (e) {
        if (e instanceof ApiError && e.status < 500 && e.status !== 404 && e.status !== 405) throw e;
        await offlineApi.createActivity(session);
      }
      // Shown at once, before the server's copy comes back.
      // Same attribution the server gives them back (challenges.py::_attribute):
      // a movement's note sits under that movement whichever field carried it.
      const written: { exercise: string | null; note: string }[] = [
        ...todayEntry.targets.filter((t) => note(t.name)).map((t) => ({ exercise: t.name, note: note(t.name) })),
        ...(dayNote.trim() ? [{ exercise: null, note: dayNote.trim() }] : []),
      ];
      todayEntry.session_notes = [...(todayEntry.session_notes ?? []), ...written];
      // Fold the sets into what is shown, so the ring moves even offline.
      for (const t of todayEntry.targets) {
        const add = (pending[t.name] ?? []).reduce((a, b) => a + b, 0);
        if (t.target_reps != null) t.done_reps += add;
        else t.done_seconds += add;
        t.met = t.logged_without_numbers || (t.target_reps != null ? t.done_reps >= t.target_reps : t.done_seconds >= (t.target_seconds ?? 0));
      }
      if (todayEntry.targets.every((t) => t.met)) todayEntry.status = 'done';
      else if (pendingCount) todayEntry.status = 'partial';
      pending = {};
      notes = {};
      dayNote = '';
      noteOpen = {};
      board = board;
      if (!wasDone && todayEntry.status === 'done') {
        celebrate = true;
        try {
          navigator.vibrate?.([60, 40, 60, 40, 200]);
        } catch {
          /* not supported */
        }
        setTimeout(() => (celebrate = false), 2600);
      }
      // The server's count is the real one; refresh when we can.
      load();
    } catch (e) {
      error = e instanceof Error ? e.message : 'Could not save that.';
    } finally {
      saving = false;
    }
  }

  function dotClass(d: ChallengeDay) {
    return clsx(
      'aspect-square rounded-full flex items-center justify-center text-[10px] font-semibold transition-transform',
      d.status === 'done' && 'bg-accent-500 text-white',
      d.status === 'partial' && 'bg-accent-200 text-accent-800 dark:bg-accent-800 dark:text-accent-100',
      d.status === 'today' && 'ring-2 ring-accent-500 text-accent-600 dark:text-accent-300 animate-pulse',
      d.status === 'missed' && 'border border-dashed border-gray-300 text-gray-400 dark:border-gray-600',
      d.status === 'open' && 'border border-gray-200 text-gray-400 dark:border-gray-700',
      d.status === 'rest' && 'bg-gray-100 text-gray-400 dark:bg-gray-800',
      d.status === 'upcoming' && 'border border-gray-200 text-gray-300 dark:border-gray-700 dark:text-gray-600'
    );
  }

  function milestoneHit(c: ChallengeProgress) {
    return MILESTONES.filter((m) => m <= c.length_days && c.days_done >= Math.min(m, c.training_days));
  }

  function firstVsLast(c: ChallengeProgress) {
    // Per movement: the best day-total so far versus day 1's. The payoff
    // number, shown once there is something to compare.
    const out: { name: string; first: number; best: number; unit: string }[] = [];
    const first = c.days[0];
    for (const t of first?.targets ?? []) {
      const unitReps = t.target_reps != null;
      const val = (x: ChallengeTargetProgress) => (unitReps ? x.done_reps : x.done_seconds);
      let best = 0;
      for (const d of c.days) for (const x of d.targets) if (x.name === t.name) best = Math.max(best, val(x));
      if (val(t) > 0 && best > val(t)) out.push({ name: t.name, first: val(t), best, unit: unitReps ? 'reps' : 's' });
    }
    return out;
  }

  // The ring.
  const R = 52;
  const CIRC = 2 * Math.PI * R;

  // ── Together: one yin-yang per date, your half and theirs ──
  // Plans are per account and may start on different days, so the two are
  // matched by date, not by day number. Your half is the left (orange), the
  // partner's the right (green). Both done -> the eyes appear.
  const YIN = 'M50,2 A48,48 0 0,0 50,98 A24,24 0 0,0 50,50 A24,24 0 0,1 50,2 Z';
  const YANG = 'M50,2 A48,48 0 0,1 50,98 A24,24 0 0,0 50,50 A24,24 0 0,1 50,2 Z';
  type Pair = { date: string; mine: ChallengeDay | null; theirs: ChallengeDay | null };

  let pairSel: string | null = null;

  $: partner = others.find((p) => p.challenge) ?? null;
  $: pairs = mine && partner?.challenge ? pairUp(mine, partner.challenge) : [];
  $: bothDone = pairs.filter((p) => isDone(p.mine) && isDone(p.theirs)).length;
  $: togetherStreak = pairStreak(pairs, board?.today ?? '');

  function pairUp(a: ChallengeProgress, b: ChallengeProgress): Pair[] {
    const byDate = new Map<string, Pair>();
    for (const d of a.days) byDate.set(d.date, { date: d.date, mine: d, theirs: null });
    for (const d of b.days) {
      const p = byDate.get(d.date);
      if (p) p.theirs = d;
      else byDate.set(d.date, { date: d.date, mine: null, theirs: d });
    }
    return [...byDate.values()].sort((x, y) => x.date.localeCompare(y.date));
  }

  function isDone(d: ChallengeDay | null) {
    return d?.status === 'done';
  }

  function restOrDone(d: ChallengeDay | null) {
    return !d || d.status === 'done' || d.status === 'rest';
  }

  function pairStreak(ps: Pair[], today: string) {
    // Days in a row where both of you did the work (a rest day on either side
    // doesn't break it). Today counts once it's done, never against you.
    let n = 0;
    for (let i = ps.length - 1; i >= 0; i--) {
      const p = ps[i];
      if (p.date > today) continue;
      const ok = restOrDone(p.mine) && restOrDone(p.theirs);
      if (p.date === today && !ok) continue;
      if (!ok) break;
      if (isDone(p.mine) || isDone(p.theirs)) n++;
    }
    return n;
  }

  function halfClass(d: ChallengeDay | null, side: 'me' | 'them') {
    const s = d?.status;
    const tone = side === 'me' ? 'accent' : 'primary';
    if (s === 'done') return tone === 'accent' ? 'fill-accent-500' : 'fill-primary-500';
    if (s === 'partial')
      return tone === 'accent' ? 'fill-accent-200 dark:fill-accent-800' : 'fill-primary-200 dark:fill-primary-800';
    if (s === 'missed') return 'fill-gray-200 dark:fill-gray-700';
    if (s === 'rest') return 'fill-gray-100 dark:fill-gray-800';
    return 'fill-white dark:fill-gray-900';
  }

  function pairLabel(p: Pair) {
    const who = (d: ChallengeDay | null) => (d ? d.status : 'no plan');
    return `${p.date} · you: ${who(p.mine)} · ${partner?.name ?? 'partner'}: ${who(p.theirs)}`;
  }
</script>

<svelte:head><title>Challenge · Askesis</title></svelte:head>

<div class="max-w-3xl mx-auto space-y-5 pb-28">
  {#if loading}
    <div class="flex justify-center py-16 text-gray-400"><Loader2 class="w-6 h-6 animate-spin" /></div>
  {:else if error && !board}
    <div class="card p-6 text-center text-sm text-gray-500">{error}</div>
  {:else if board}
    {#if stale}
      <div class="text-xs text-center text-gray-500 bg-gray-100 dark:bg-gray-800 rounded-lg py-1.5">
        Offline — showing the last loaded board. Sets you log are queued and sent when you reconnect.
      </div>
    {/if}

    {#if !mine}
      <div class="card p-6 space-y-3 text-center">
        <Flame class="w-10 h-10 mx-auto text-accent-500" />
        <h1 class="text-xl font-bold">No challenge yet</h1>
        <p class="text-sm text-gray-500 max-w-md mx-auto">
          Plans are made with Claude through the Askesis connector. Try:
        </p>
        <p class="text-sm italic bg-gray-50 dark:bg-gray-800 rounded-lg p-3 max-w-md mx-auto">
          “Make me a 30-day calisthenics challenge starting today: push-ups, squats, lunges and a plank, rest every 7th
          day, scaled for a beginner.”
        </p>
        <p class="text-xs text-gray-400">It shows up here as soon as it is saved.</p>
      </div>
    {:else}
      <!-- Header -->
      <div class="flex items-end justify-between gap-3">
        <div class="min-w-0">
          <p class="text-xs uppercase tracking-wide text-gray-500">{mine.name}</p>
          <h1 class="text-2xl font-bold">
            {#if mine.today_day}Day {mine.today_day} <span class="text-gray-400 font-normal">/ {mine.length_days}</span>
            {:else if board.today < mine.start_date}Starts {mine.start_date}
            {:else}Finished{/if}
          </h1>
        </div>
        <div class="flex items-center gap-1.5 rounded-full bg-accent-50 dark:bg-accent-900 px-3 py-1.5 text-accent-600 dark:text-accent-300">
          <Flame class="w-5 h-5" />
          <span class="font-bold text-lg leading-none">{mine.streak}</span>
          <span class="text-xs">day streak</span>
        </div>
      </div>

      {#if everyoneDoneToday}
        <div class="card p-3 flex items-center gap-2 bg-gradient-to-r from-accent-500 to-primary-500 text-white border-0">
          <Flame class="w-5 h-5" /><span class="text-sm font-semibold">Everyone's done today. That's a team streak.</span>
        </div>
      {/if}

      <!-- Today -->
      {#if todayEntry}
        <div class="card p-4 md:p-6 relative overflow-hidden">
          {#if celebrate}
            <div class="pointer-events-none absolute inset-0 celebrate" aria-hidden="true">
              {#each Array(18) as _, i}
                <span style="--i:{i}" />
              {/each}
            </div>
          {/if}

          {#if todayEntry.status === 'rest'}
            <div class="flex items-center gap-3 py-4">
              <Moon class="w-8 h-8 text-gray-400" />
              <div>
                <p class="font-semibold">Rest day</p>
                <p class="text-sm text-gray-500">Recovery is part of the plan. Back at it tomorrow.</p>
              </div>
            </div>
          {:else}
            <div class="flex items-center gap-5 mb-5">
              <svg viewBox="0 0 120 120" class="w-24 h-24 shrink-0 -rotate-90">
                <circle cx="60" cy="60" r={R} fill="none" stroke-width="10" class="stroke-gray-100 dark:stroke-gray-700" />
                <circle
                  cx="60"
                  cy="60"
                  r={R}
                  fill="none"
                  stroke-width="10"
                  stroke-linecap="round"
                  class="stroke-accent-500 transition-all duration-700"
                  stroke-dasharray={CIRC}
                  stroke-dashoffset={CIRC * (1 - dayPct(todayEntry, pending) / 100)}
                />
                <text x="60" y="60" text-anchor="middle" dominant-baseline="central" class="rotate-90 origin-center fill-current text-2xl font-bold">
                  {#if todayEntry.status === 'done'}✓{:else}{dayPct(todayEntry, pending)}%{/if}
                </text>
              </svg>
              <div>
                <p class="font-semibold text-lg">{todayEntry.status === 'done' ? 'Day complete' : "Today's work"}</p>
                <p class="text-sm text-gray-500">
                  Tap a number each time you finish a set. Totals count across the whole day.
                </p>
              </div>
            </div>

            <div class="space-y-3">
              {#each todayEntry.targets as t (t.name)}
                {@const isReps = t.target_reps != null}
                {@const done = doneOf(t, pending)}
                {@const goal = goalOf(t)}
                {@const how = howTo(t)}
                <div class="rounded-xl border border-gray-200 dark:border-gray-700 p-3">
                  <div class="flex items-baseline justify-between gap-2">
                    <button
                      type="button"
                      class="font-semibold flex items-center gap-1.5 text-left min-w-0"
                      aria-expanded={howOpen === t.name}
                      on:click={() => (howOpen = howOpen === t.name ? null : t.name)}
                    >
                      {#if pct(t, pending) >= 100}<Check class="w-4 h-4 shrink-0 text-accent-500" />{/if}
                      <span>{t.name}</span>
                      {#if how?.notes || safeUrl(how?.video_url) || how?.muscle_group}
                        <Info class="w-4 h-4 shrink-0 text-gray-400" />
                      {:else}
                        <ChevronDown class={clsx('w-4 h-4 shrink-0 text-gray-300 transition-transform', howOpen === t.name && 'rotate-180')} />
                      {/if}
                    </button>
                    <p class="text-sm tabular-nums whitespace-nowrap shrink-0">
                      <span class="font-bold">{isReps ? done : fmtSecs(done)}</span>
                      <span class="text-gray-400">/ {isReps ? goal : fmtSecs(goal)}{isReps ? '' : ''}</span>
                    </p>
                  </div>
                  <div class="h-2 rounded-full bg-gray-100 dark:bg-gray-700 mt-2 overflow-hidden">
                    <div class="h-full rounded-full bg-accent-500 transition-all duration-500" style="width:{pct(t, pending)}%" />
                  </div>
                  {#if t.notes}<p class="text-xs text-gray-500 mt-1.5">{t.notes}</p>{/if}

                  {#if howOpen === t.name}
                    <div class="mt-2 rounded-lg bg-gray-50 dark:bg-gray-800 p-3 text-sm space-y-2">
                      {#if how?.muscle_group}
                        <span class="inline-block text-xs rounded-full bg-gray-200 dark:bg-gray-700 px-2 py-0.5">{how.muscle_group}</span>
                      {/if}
                      {#if how?.notes}
                        <p class="whitespace-pre-line text-gray-700 dark:text-gray-300">{how.notes}</p>
                      {/if}
                      {#if safeUrl(how?.video_url)}
                        <a
                          href={safeUrl(how?.video_url)}
                          target="_blank"
                          rel="noopener noreferrer"
                          class="inline-flex items-center gap-1.5 font-semibold text-accent-600 dark:text-accent-300"
                        >
                          <PlayCircle class="w-5 h-5" />Watch how
                        </a>
                      {/if}
                      {#if !how?.notes && !safeUrl(how?.video_url) && !how?.muscle_group}
                        <p class="text-gray-500 text-xs">
                          No how-to saved for this movement yet. Ask Claude to add form notes or a video link to it in the
                          exercise library.
                        </p>
                      {/if}
                    </div>
                  {/if}

                  {#if (pending[t.name] ?? []).length}
                    <div class="flex flex-wrap gap-1.5 mt-2">
                      {#each pending[t.name] as v, j}
                        <button
                          type="button"
                          class="text-xs rounded-full bg-accent-100 dark:bg-accent-800 text-accent-700 dark:text-accent-200 pl-2 pr-1 py-0.5 flex items-center gap-0.5"
                          on:click={() => removeSet(t.name, j)}
                          aria-label="Remove this set"
                        >
                          {isReps ? v : fmtSecs(v)}<X class="w-3 h-3" />
                        </button>
                      {/each}
                    </div>
                  {/if}

                  <div class="flex flex-wrap gap-2 mt-3">
                    {#if isReps}
                      {#each [1, 5, 10, Math.max(goal - done, 0)].filter((v, i, a) => v > 0 && a.indexOf(v) === i) as v, k}
                        <button
                          type="button"
                          class={clsx(
                            'min-w-[3.25rem] h-11 rounded-xl font-bold text-base active:scale-95 transition-transform select-none',
                            k === 3 || (v === goal - done && v > 10)
                              ? 'bg-accent-500 text-white'
                              : 'bg-gray-100 dark:bg-gray-700'
                          )}
                          on:click={() => addSet(t.name, v)}
                        >
                          <span class="inline-flex items-center"><Plus class="w-4 h-4" />{v}</span>
                        </button>
                      {/each}
                    {:else if timerFor === t.name}
                      <button
                        type="button"
                        class="flex-1 h-12 rounded-xl bg-accent-500 text-white font-bold text-2xl tabular-nums flex items-center justify-center gap-2 active:scale-95"
                        on:click={stopTimer}
                      >
                        <Square class="w-5 h-5" />{fmtSecs(elapsed())}
                        {#if goal - (done) > 0}<span class="text-sm font-normal opacity-80">of {fmtSecs(goal - done)}</span>{/if}
                      </button>
                    {:else}
                      <button
                        type="button"
                        class="flex-1 h-11 rounded-xl bg-gray-100 dark:bg-gray-700 font-semibold flex items-center justify-center gap-2 active:scale-95"
                        on:click={() => startTimer(t.name)}
                      >
                        <Timer class="w-5 h-5" />Start hold
                      </button>
                      {#each [15, 30] as v}
                        <button
                          type="button"
                          class="w-14 h-11 rounded-xl bg-gray-100 dark:bg-gray-700 font-semibold active:scale-95"
                          on:click={() => addSet(t.name, v)}>+{v}s</button
                        >
                      {/each}
                    {/if}
                  </div>

                  {#each (todayEntry.session_notes ?? []).filter((n) => n.exercise === t.name) as n}
                    <ChallengeNoteLine note={n} editable max={EX_NOTE_MAX} on:saved={load} />
                  {/each}

                  <!-- One set, typed: 15 reps is one set, not a 10 and a 5. -->
                  <form class="flex gap-2 mt-2" on:submit|preventDefault={() => addTyped(t.name)}>
                    <input
                      type="number"
                      inputmode="numeric"
                      min="1"
                      max="10000"
                      class="input flex-1 min-w-0 h-10 py-0"
                      placeholder={isReps ? 'Reps in one set' : 'Seconds held'}
                      aria-label={isReps ? `Reps in one set of ${t.name}` : `Seconds held, ${t.name}`}
                      bind:value={typed[t.name]}
                    />
                    <button
                      type="submit"
                      class="h-10 px-4 rounded-xl bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900 font-semibold disabled:opacity-40 active:scale-95"
                      disabled={!(Number(typed[t.name]) > 0)}
                    >
                      Add set
                    </button>
                  </form>

                  {#if noteOpen[t.name]}
                    <textarea
                      class="input w-full mt-2"
                      rows="2"
                      maxlength={EX_NOTE_MAX}
                      placeholder="How did it feel? e.g. lower back tight on the last set"
                      aria-label={`Note on ${t.name}`}
                      bind:value={notes[t.name]}
                    />
                  {:else}
                    <button
                      type="button"
                      class="mt-2 text-xs text-gray-500 flex items-center gap-1"
                      on:click={() => (noteOpen = { ...noteOpen, [t.name]: true })}
                    >
                      <MessageSquare class="w-3.5 h-3.5" />Add a note
                    </button>
                  {/if}
                </div>
              {/each}
            </div>

            <!-- The session's note. Claude reads these back before changing the
                 coming days, so pain and "too easy" belong here. -->
            <div class="mt-4">
              <label class="text-sm font-semibold" for="day-note">How did today go?</label>
              {#each (todayEntry.session_notes ?? []).filter((n) => n.exercise === null) as n}
                <ChallengeNoteLine note={n} editable max={DAY_NOTE_MAX} on:saved={load} />
              {/each}
              <textarea
                id="day-note"
                class="input w-full mt-1.5"
                rows="2"
                maxlength={DAY_NOTE_MAX}
                placeholder="Anything Claude should know before planning the next days: pain, soreness, too easy…"
                bind:value={dayNote}
              />
            </div>
          {/if}
        </div>
      {/if}

      <!-- Together: your half and theirs, one circle per day -->
      {#if partner && pairs.length}
        <div class="card p-4 md:p-5">
          <div class="flex items-center justify-between mb-3 gap-2">
            <p class="font-semibold">Together</p>
            <p class="text-xs text-gray-500 tabular-nums">
              {bothDone} both-done · <Flame class="inline w-3.5 h-3.5 -mt-0.5 text-accent-500" />{togetherStreak}
            </p>
          </div>
          <div class="grid grid-cols-6 sm:grid-cols-10 gap-x-2 gap-y-2.5">
            {#each pairs as p (p.date)}
              {@const isToday = p.date === board.today}
              {@const harmony = isDone(p.mine) && isDone(p.theirs)}
              {@const dayNo = p.mine?.day ?? p.theirs?.day}
              <button
                type="button"
                class={clsx('flex flex-col items-center gap-0.5 transition-transform', pairSel === p.date && 'scale-110')}
                title={pairLabel(p)}
                aria-label={pairLabel(p)}
                on:click={() => (pairSel = pairSel === p.date ? null : p.date)}
              >
                <svg
                  viewBox="0 0 100 100"
                  class={clsx(
                    'w-full max-w-[3rem] aspect-square transition-transform duration-700',
                    harmony && 'yy-spin drop-shadow',
                    isToday && !harmony && 'yy-pulse'
                  )}
                >
                  <path d={YIN} class={clsx(halfClass(p.mine, 'me'), 'transition-colors duration-500')} />
                  <path d={YANG} class={clsx(halfClass(p.theirs, 'them'), 'transition-colors duration-500')} />
                  {#if harmony}
                    <circle cx="50" cy="26" r="7" class="fill-accent-500" />
                    <circle cx="50" cy="74" r="7" class="fill-primary-500" />
                  {/if}
                  {#if p.mine?.status === 'rest' || p.theirs?.status === 'rest'}
                    <path d="M56,34 A17,17 0 1,0 56,66 A13,13 0 1,1 56,34 Z" class="fill-gray-400 dark:fill-gray-500" />
                  {/if}
                  <circle
                    cx="50"
                    cy="50"
                    r="48"
                    fill="none"
                    stroke-width={isToday ? 5 : 2}
                    class={isToday ? 'stroke-gray-800 dark:stroke-gray-100' : 'stroke-gray-300 dark:stroke-gray-600'}
                    stroke-dasharray={p.mine?.status === 'upcoming' || p.theirs?.status === 'upcoming' ? '6 5' : undefined}
                  />
                </svg>
                <span class={clsx('text-[10px] tabular-nums', isToday ? 'font-bold' : 'text-gray-400')}>{dayNo ?? ''}</span>
              </button>
            {/each}
          </div>
          <div class="flex flex-wrap items-center gap-x-4 gap-y-1 mt-3 text-xs text-gray-500">
            <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-full bg-accent-500" />You</span>
            <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-full bg-primary-500" />{partner.name}</span>
            <span>Pale = partway · grey = missed · dots = both done</span>
          </div>

          {#if pairSel}
            {@const p = pairs.find((x) => x.date === pairSel)}
            {#if p}
              <div class="mt-3 grid grid-cols-2 gap-2 text-sm">
                {#each [{ who: 'You', d: p.mine, tone: 'text-accent-600 dark:text-accent-300' }, { who: partner.name, d: p.theirs, tone: 'text-primary-600 dark:text-primary-300' }] as side}
                  <div class="rounded-lg bg-gray-50 dark:bg-gray-800 p-2.5 min-w-0">
                    <p class={clsx('font-medium mb-1 truncate', side.tone)}>{side.who}</p>
                    {#if !side.d}
                      <p class="text-gray-500 text-xs">No plan that day</p>
                    {:else if side.d.status === 'rest'}
                      <p class="text-gray-500 text-xs">Rest day</p>
                    {:else}
                      <ul class="space-y-0.5 text-xs">
                        {#each side.d.targets as t}
                          <li class="flex justify-between gap-1">
                            <span class="truncate">{t.met ? '✓ ' : ''}{t.name}</span>
                            <span class="tabular-nums text-gray-500 shrink-0">
                              {#if t.target_reps != null}{t.done_reps}/{t.target_reps}{:else}{fmtSecs(t.done_seconds)}/{fmtSecs(t.target_seconds ?? 0)}{/if}
                            </span>
                          </li>
                        {/each}
                      </ul>
                    {/if}
                  </div>
                {/each}
              </div>
            {/if}
          {/if}
        </div>
      {/if}

      <!-- Boards -->
      {#each board.people as person (person.user_id)}
        {@const c = person.challenge}
        <div class="card p-4 md:p-5">
          <div class="flex items-center justify-between mb-3">
            <p class="font-semibold">{person.is_me ? 'You' : person.name}</p>
            {#if c}
              <p class="text-xs text-gray-500 tabular-nums">
                {c.days_done}/{c.training_days} days · <Flame class="inline w-3.5 h-3.5 -mt-0.5 text-accent-500" />{c.streak}
              </p>
            {/if}
          </div>
          {#if !c}
            <p class="text-sm text-gray-500">No challenge yet.</p>
          {:else}
            <div class="grid grid-cols-7 sm:grid-cols-10 gap-1.5">
              {#each c.days as d (d.day)}
                <button
                  type="button"
                  class={clsx(dotClass(d), selected[person.user_id] === d.day && 'scale-110 shadow')}
                  title="Day {d.day} · {d.date} · {d.status}"
                  on:click={() => (selected = { ...selected, [person.user_id]: selected[person.user_id] === d.day ? null : d.day })}
                >
                  {#if d.status === 'rest'}<Moon class="w-3 h-3" />{:else}{d.day}{/if}
                </button>
              {/each}
            </div>

            {#if milestoneHit(c).length}
              <div class="flex flex-wrap gap-1.5 mt-3">
                {#each milestoneHit(c) as m}
                  <span class="text-xs rounded-full bg-primary-50 dark:bg-primary-900 text-primary-700 dark:text-primary-300 px-2 py-0.5 flex items-center gap-1">
                    <Trophy class="w-3 h-3" />{m === c.length_days ? 'Finished!' : `${m} days`}
                  </span>
                {/each}
              </div>
            {/if}

            {#if selected[person.user_id]}
              {@const d = c.days[(selected[person.user_id] ?? 1) - 1]}
              <div class="mt-3 rounded-lg bg-gray-50 dark:bg-gray-800/60 p-3 text-sm">
                <p class="font-medium mb-1">Day {d.day} · {d.date}</p>
                {#if d.status === 'rest'}
                  <p class="text-gray-500">Rest day</p>
                {:else if !d.targets.length}
                  <p class="text-gray-500">No targets planned.</p>
                {:else}
                  <ul class="space-y-0.5">
                    {#each d.targets as t}
                      <li class="flex justify-between gap-2">
                        <span class={clsx(t.met && 'text-accent-600 dark:text-accent-300')}>{t.met ? '✓ ' : ''}{t.name}</span>
                        <span class="tabular-nums text-gray-500">
                          {#if t.target_reps != null}{t.done_reps}/{t.target_reps}{:else}{fmtSecs(t.done_seconds)}/{fmtSecs(t.target_seconds ?? 0)}{/if}
                        </span>
                      </li>
                    {/each}
                  </ul>
                {/if}
                {#each d.session_notes ?? [] as n}
                  <ChallengeNoteLine
                    note={n}
                    showName
                    editable={person.is_me}
                    max={n.exercise ? EX_NOTE_MAX : DAY_NOTE_MAX}
                    on:saved={load}
                  />
                {/each}
              </div>
            {/if}

            {#if firstVsLast(c).length}
              <div class="mt-3 grid grid-cols-2 sm:grid-cols-3 gap-2">
                {#each firstVsLast(c) as f}
                  <div class="rounded-lg border border-gray-200 dark:border-gray-700 p-2">
                    <p class="text-xs text-gray-500 truncate">{f.name}</p>
                    <p class="text-sm"><span class="text-gray-400">{f.first}</span> → <span class="font-bold">{f.best}</span> {f.unit}</p>
                  </div>
                {/each}
              </div>
            {/if}
          {/if}
        </div>
      {/each}

      {#if !others.length}
        <p class="text-xs text-center text-gray-400">
          To see each other's boards, share <b>Activities</b> with each other in Settings → Sharing.
        </p>
      {/if}
    {/if}
  {/if}
</div>

<!-- Sticky log button while sets are queued -->
{#if pendingCount || noteCount}
  <div class="fixed inset-x-0 z-30 p-3 md:pl-64 pointer-events-none"
    style="bottom: var(--bottom-nav); padding-bottom: calc(0.75rem + var(--dock-safe));">
    <div class="max-w-3xl mx-auto pointer-events-auto">
      <button
        type="button"
        class="btn-primary w-full h-14 text-lg font-bold rounded-2xl shadow-lg flex items-center justify-center gap-2"
        disabled={saving}
        on:click={logPending}
      >
        {#if saving}<Loader2 class="w-5 h-5 animate-spin" />{:else}<Play class="w-5 h-5" />{/if}
        {#if pendingCount}
          Log {pendingCount} set{pendingCount === 1 ? '' : 's'}{noteCount ? ' + note' : ''}
        {:else}
          Save note{noteCount === 1 ? '' : 's'}
        {/if}
      </button>
    </div>
  </div>
{/if}

<style>
  .celebrate span {
    position: absolute;
    left: 50%;
    top: 40%;
    width: 8px;
    height: 8px;
    border-radius: 2px;
    background: var(--color-accent-500);
    animation: burst 1.6s ease-out forwards;
    transform: rotate(calc(var(--i) * 20deg)) translateY(0);
  }
  .celebrate span:nth-child(3n) {
    background: var(--color-primary-500);
  }
  .celebrate span:nth-child(3n + 1) {
    background: #fbbf24;
  }
  @keyframes burst {
    to {
      transform: rotate(calc(var(--i) * 20deg)) translateY(-140px) rotate(240deg);
      opacity: 0;
    }
  }
  /* A completed pair turns once, then rests: a settle, not a spinner. */
  .yy-spin {
    animation: yy-turn 1.2s cubic-bezier(0.2, 0.8, 0.2, 1) both;
  }
  @keyframes yy-turn {
    from {
      transform: rotate(-180deg);
    }
    to {
      transform: rotate(0deg);
    }
  }
  .yy-pulse {
    animation: yy-breathe 2.4s ease-in-out infinite;
  }
  @keyframes yy-breathe {
    50% {
      transform: scale(1.08);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .yy-spin,
    .yy-pulse {
      animation: none;
    }
    .celebrate span {
      animation: none;
      display: none;
    }
  }
</style>
