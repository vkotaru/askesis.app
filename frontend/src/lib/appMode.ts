/**
 * What the app *is*, per account.
 *
 * Two people share this install and use it for different things: one tracks
 * nutrition, photos, race plans and training load; the other wants a gym logger
 * and nothing else. Rather than build a second app, an account picks a mode and
 * the shell shows only what that mode is about.
 *
 * **This file is the single definition.** The sidebar, the route guard and the
 * dashboard all read it, and they must agree — a nav item hidden while its page
 * still renders is a worse outcome than not hiding it at all, because it looks
 * like a bug rather than a choice.
 *
 * Nothing here deletes or hides *data*. A hidden section's rows stay in the
 * database, keep syncing, and reappear untouched the moment the mode changes
 * back. The setting is about what one person wants to look at, not about what
 * the app is allowed to store.
 */

export type AppMode = 'full' | 'strength';

export const APP_MODES: AppMode[] = ['full', 'strength'];

export interface ModeDefinition {
  value: AppMode;
  label: string;
  /** One line, shown under the label in Settings. */
  blurb: string;
  /**
   * Routes this mode shows. `null` means every route — the difference between
   * "everything" and "a long list that someone will forget to update when a
   * page is added". Only a restricted mode enumerates.
   */
  routes: string[] | null;
}

/**
 * Strength mode's sections, in nav order.
 *
 * Daily Log earns its place: body weight is standard in lifting apps, it is
 * what the weight trend chart feeds on, and Garmin fills the sleep and step
 * fields on the same row without anyone typing. Measurements, progress photos
 * and the calendar were considered and left out — the dashboard's five-week
 * grid already answers what the calendar did.
 *
 * Trends is in for the same reason Daily Log is: body weight over six months is
 * the chart a lifter actually wants, and the page hides its own nutrition
 * metrics in this mode rather than being hidden wholesale (`trendsNutrition`).
 */
const STRENGTH_ROUTES = [
  '/',
  '/challenge',
  '/workout',
  '/trends',
  '/daily-log',
  '/activities',
  '/routines',
  '/exercises',
  '/settings',
];

export const MODE_DEFINITIONS: ModeDefinition[] = [
  {
    value: 'full',
    label: 'Everything',
    blurb: 'Nutrition, activities, measurements, photos, training plans — the lot.',
    routes: null,
  },
  {
    value: 'strength',
    label: 'Strength only',
    blurb: 'A gym logger: workouts, routines, the exercise library and body weight.',
    routes: STRENGTH_ROUTES,
  },
];

/**
 * The handful of destinations the phone's bottom tab bar shows (it was a
 * left icon rail until 2026-12; the reasoning below is from then and holds).
 *
 * The rail was every section the mode allowed — fourteen icons in full mode,
 * a column of grey glyphs taller than the content beside it, most of which
 * nobody opens in a given month. An icon-only rail is only legible while it is
 * short enough to learn; past about six entries it stops being navigation and
 * becomes a wall.
 *
 * So the rail is the daily drivers and the hamburger keeps everything, with
 * labels. A "More" button at the bottom of the rail opens it — a rail that
 * silently drops nine destinations has to say where they went, and the header
 * hamburger is at the opposite corner of the screen from where you are looking.
 *
 * Per mode, because the daily drivers differ: a gym-only account reaches for
 * Routines and Exercises as often as the other reaches for Nutrition.
 */
//
// Since 2026-12 these are the phone's bottom tabs, and a tab bar holds five at
// most before labels stop fitting: four destinations plus More. Nutrition and
// Trends moved behind More; they are one tap further, the challenge is not.
const PRIMARY_NAV: Record<AppMode, string[]> = {
  // '/challenge' while one is running: it is the thing opened every day.
  full: ['/', '/challenge', '/daily-log', '/activities'],
  // Not '/workout': a live session is reached from the dashboard's Start
  // button and from the running-session bar, and it has no nav entry to point
  // at. Daily Log is here instead, because body weight is the thing a lifter
  // types by hand every morning.
  strength: ['/', '/challenge', '/daily-log', '/routines'],
};

export function isPrimaryNav(mode: AppMode | string | null | undefined, path: string): boolean {
  return PRIMARY_NAV[modeDefinition(mode).value].includes(path);
}

export function modeDefinition(mode: AppMode | string | null | undefined): ModeDefinition {
  return MODE_DEFINITIONS.find((m) => m.value === mode) ?? MODE_DEFINITIONS[0];
}

/**
 * Is `path` visible in this mode?
 *
 * Prefix-matched below the root so that a detail route travels with its section
 * (`/activities/12` is part of `/activities`). `/` has to be compared exactly or
 * it would match every path and the restriction would silently do nothing.
 */
export function routeAllowed(mode: AppMode | string | null | undefined, path: string): boolean {
  // Settings is reachable in every mode, no matter what a mode's list says.
  // The mode is *chosen* in Settings, so a mode that hid it would be a one-way
  // door: no nav item, no route, and the only way back would be editing the
  // database. Today's lists happen to include it; this makes that a property of
  // the app rather than something the next person has to remember.
  if (path === '/settings' || path.startsWith('/settings/')) return true;

  const { routes } = modeDefinition(mode);
  if (routes === null) return true;
  return routes.some((r) => (r === '/' ? path === '/' : path === r || path.startsWith(`${r}/`)));
}

/**
 * The named parts a restricted mode keeps — dashboard cards *and* the sections
 * of the Settings page.
 *
 * Separate from `routes` because some pages are made of parts rather than being
 * one thing: the dashboard stays in strength mode but its nutrition summary
 * does not, and Settings stays but a daily calorie target on a gym logger is
 * just clutter with a number in it.
 *
 * An allow-list, so a part added later is hidden until someone decides it
 * belongs. The failure that way round is a missing card, which someone reports;
 * the other way round is a nutrition tracker quietly reappearing.
 */
const STRENGTH_PARTS = [
  // Strength mode only: in full mode the dashboard is a health overview, and a
  // "Start workout" button above the weight tile would read as a mode error.
  'startWorkout',
  'snapshot',
  'steps',
  'weight',
  'sleep',
  'recentActivities',
  'activityMonth',
];

// Everything this list can decide. A part rendered without a `partVisible` call
// is simply always visible, which quietly made the allow-list above a comment
// rather than a rule — it named ten keys and six of them were consulted by
// nothing. Listing the parts here means a new one that forgets its `{#if}` is
// caught by the check below instead of shipping visible in every mode.
const KNOWN_PARTS = [
  ...STRENGTH_PARTS,
  'workout',
  'weekNutrition',
  'weeklyTargets',
  'nutritionChart',
  'racePlan',
  'nutritionTargets',
  'weeklyPlan',
  'modePicker',
  // The Trends page stays in strength mode; its calorie, protein and distance
  // metrics do not. A part rather than a route, because hiding the whole page
  // would also take the weight and sleep history with it.
  'trendsNutrition',
];

export function partVisible(mode: AppMode | string | null | undefined, key: string): boolean {
  if (import.meta.env.DEV && !KNOWN_PARTS.includes(key)) {
    // A typo'd key would otherwise read as "hidden in strength mode" and the
    // card would vanish with no error. Dev-only: a mismatch in production
    // should not break the page.
    console.warn(`[appMode] unknown part "${key}" — add it to KNOWN_PARTS`);
  }
  // The control that sets the mode is never hidden by the mode, for the same
  // reason /settings is always routable.
  if (key === 'modePicker') return true;
  if (modeDefinition(mode).value !== 'strength') return true;
  return STRENGTH_PARTS.includes(key);
}
