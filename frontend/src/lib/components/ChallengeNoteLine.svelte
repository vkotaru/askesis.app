<script lang="ts">
  /**
   * One saved challenge note, editable in place when it is yours.
   *
   * Editing goes straight to the server (PATCH /api/challenges/notes) rather
   * than through the offline queue: a note is addressed by where it is stored
   * (an exercise row, or lines of a session note), and that address is only
   * known for a note the server has returned. Offline, it says so.
   */
  import { createEventDispatcher } from 'svelte';
  import { MessageSquare, Pencil } from 'lucide-svelte';
  import { api, type ChallengeNote } from '$lib/api/client';

  export let note: ChallengeNote;
  export let editable = false;
  /** Prefix the movement's name (the day view lists every movement's notes). */
  export let showName = false;
  export let max = 500;

  const dispatch = createEventDispatcher<{ saved: void }>();
  let editing = false;
  let text = '';
  let busy = false;
  let error = '';

  function start() {
    text = note.note;
    error = '';
    editing = true;
  }

  async function save(value: string) {
    if (busy) return;
    if (!navigator.onLine) {
      error = 'Needs a connection to change a saved note.';
      return;
    }
    busy = true;
    error = '';
    try {
      await api.editChallengeNote(note, value.trim());
      editing = false;
      dispatch('saved');
    } catch (e) {
      const msg = e instanceof Error ? e.message : '';
      error = /changed|no longer/i.test(msg) ? 'This note changed elsewhere. Reload to see it.' : msg || 'Could not save.';
    } finally {
      busy = false;
    }
  }
</script>

{#if editing}
  <div class="mt-1.5 space-y-1.5">
    <textarea class="input w-full" rows="2" maxlength={max} bind:value={text} aria-label="Edit note" />
    {#if error}<p class="text-xs text-red-600 dark:text-red-400">{error}</p>{/if}
    <div class="flex gap-2 text-sm">
      <button type="button" class="btn-primary px-3 py-1" disabled={busy || !text.trim()} on:click={() => save(text)}>Save</button>
      <button type="button" class="px-3 py-1 rounded-lg text-gray-600 dark:text-gray-300" disabled={busy} on:click={() => (editing = false)}>Cancel</button>
      <button type="button" class="ml-auto px-3 py-1 rounded-lg text-red-600 dark:text-red-400" disabled={busy} on:click={() => save('')}>Delete</button>
    </div>
  </div>
{:else}
  <div class="mt-1.5 text-xs text-gray-600 dark:text-gray-400 flex gap-1.5 items-start">
    <MessageSquare class="w-3.5 h-3.5 shrink-0 mt-px" />
    <span class="whitespace-pre-line flex-1 min-w-0">{showName && note.exercise ? `${note.exercise}: ` : ''}{note.note}</span>
    {#if editable && note.ref}
      <button type="button" class="shrink-0 -my-1 -mr-1 p-1 text-gray-400" aria-label="Edit note" on:click={start}>
        <Pencil class="w-3.5 h-3.5" />
      </button>
    {/if}
  </div>
  {#if error}<p class="text-xs text-red-600 dark:text-red-400">{error}</p>{/if}
{/if}
