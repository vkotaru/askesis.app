// Types
export interface User {
  id: number;
  email: string;
  name: string;
  username?: string;
}

export interface LoginResponse {
  id: number;
  email: string;
  name: string;
  username: string;
}

export interface DailyLog {
  id: number;
  date: string;
  // `| null` is load-bearing, not decoration: null is how a client says "I
  // emptied this", and it has to be distinguishable from `undefined`, which
  // JSON.stringify drops and which therefore means "this request says nothing
  // about that field". Typing these as optional-only let the Daily Log form
  // send `undefined` for a cleared field, so clearing never reached the server.
  weight?: number | null;
  sleep_hours?: number | null;
  steps?: number | null;
  water_ml?: number | null;
  feelings?: string[] | null;
  caffeine_mg?: number | null;
  ate_outside?: boolean | null;
  notes?: string | null;
  /**
   * Per-field provenance, e.g. `{ steps: 'garmin', weight: 'manual' }`.
   * Server-owned and read-only — it is stripped from anything pushed back, so
   * a client can never relabel an importer's value as the user's own. A field
   * missing from the map is unknown, which is every row predating the column.
   */
  sources?: Record<string, string>;
}

export interface DailyNutrition {
  id: number;
  user_id: number;
  date: string;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  notes?: string;
}

export type DailyNutritionInput = Omit<DailyNutrition, 'id' | 'user_id'>;

export type DailyLogInput = Omit<DailyLog, 'id' | 'sources'> & {
  /** Columns the user actually edited in this save — provenance only, never
   *  written to a column. See the backend's `provenance.claimed_fields`.
   *
   *  Omitting it means "nothing here was hand-entered", which leaves any field
   *  an importer owns alone. That is the safe direction: a wrong guess the
   *  other way freezes a value permanently and invisibly. */
  _edited?: string[];
};

export interface FoodItem {
  id: number;
  user_id?: number;
  name: string;
  brand?: string;
  category?: string;
  serving_size: number;
  serving_unit: string;
  calories?: number;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  fiber_g?: number;
  is_shared: boolean;
  source?: string;
}

export type FoodItemInput = Omit<FoodItem, 'id' | 'user_id' | 'source'>;

export interface ExternalFoodResult {
  external_id: string;
  name: string;
  brand?: string;
  category?: string;
  serving_size: number;
  serving_unit: string;
  calories?: number;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  fiber_g?: number;
  source: string;
}

export interface MealFoodItem {
  id: number;
  food_item_id: number;
  food_item_name: string;
  serving_size: number;
  serving_unit: string;
  quantity: number;
  calories?: number;
  protein_g?: number;
  carbs_g?: number;
  fat_g?: number;
  notes?: string;
}

export interface MealFoodItemInput {
  food_item_id: number;
  quantity: number;
  notes?: string;
}

export interface Meal {
  id: number;
  date: string;
  label: string;
  time?: string;
  calories?: number;
  /** This meal's share of the day's macros, when logged per meal (the MCP
   *  connector). The day's total lives on DailyNutrition, not here. */
  protein_g?: number | null;
  carbs_g?: number | null;
  fat_g?: number | null;
  description?: string;
  photo_path?: string;
  ai_analysis?: string;
  photo_url?: string;
  food_items?: MealFoodItem[];
  computed_calories?: number;
  computed_protein_g?: number;
  computed_carbs_g?: number;
  computed_fat_g?: number;
}

export interface MealInput {
  date: string;
  label: string;
  time?: string;
  calories?: number;
  description?: string;
  food_items?: MealFoodItemInput[];
}

export interface FoodAnalysis {
  calories?: number;
  description?: string;
  foods: string[];
  macros?: {
    protein_g?: number;
    carbs_g?: number;
    fat_g?: number;
  };
}

export type SetType = 'warmup' | 'working' | 'drop' | 'failure' | 'cooldown';

/**
 * What a set of a movement is made of, and therefore which fields the logger
 * shows. Lives on the catalogue entry, not the set: a plank is timed whoever
 * is doing it.
 *
 * `weight_reps` stays the default for pull-ups, dips and push-ups — a blank
 * weight already reads as bodyweight, and those get loaded. `reps` is for the
 * movements nobody puts a plate on.
 */
export type TrackingType = 'weight_reps' | 'reps' | 'time' | 'distance_time';

export interface ExerciseSet {
  id?: number;
  set_number: number;
  /** Null for bodyweight work. */
  weight_kg?: number | null;
  /** Null for a timed hold. */
  reps?: number | null;
  /** A held or paced set: a plank, a stretch, a rowing interval. */
  duration_seconds?: number | null;
  /** Metres, canonical — display units convert at the input, as weight does. */
  distance_m?: number | null;
  set_type: SetType;
  /** 1-10. Only `working` sets count toward volume. */
  rpe?: number | null;
  notes?: string | null;
}

export interface Exercise {
  id?: number;
  name: string;
  /** Links to the shared catalogue. Absent on rows predating it. */
  catalog_id?: number | null;
  position?: number;
  /** This session's note ("felt heavy"), not the movement's form cues. */
  notes?: string;
  sets_detail?: ExerciseSet[];

  /** Superseded by `sets_detail`. Read-only for old rows; do not write these. */
  sets?: number;
  reps?: string;
  weight_kg?: number;
}

/** A movement in the shared library. Everyone on this install sees these. */
export interface CatalogEntry {
  id: number;
  name: string;
  muscle_group?: string | null;
  video_url?: string | null;
  notes?: string | null;
  tracking_type: TrackingType;
  is_shared: boolean;
  is_archived: boolean;
  /** NULL means it belongs to the household rather than one account. */
  user_id: number | null;
}

export interface CatalogInput {
  name: string;
  muscle_group?: string | null;
  video_url?: string | null;
  notes?: string | null;
  tracking_type?: TrackingType | null;
}

/**
 * A saved workout. Unlike the catalogue, a routine belongs to one account —
 * the movements are shared, how you program them is not.
 */
export interface RoutineExercise {
  id?: number;
  name: string;
  catalog_id?: number | null;
  position?: number;
  /** Intentions, never copied into a logged set automatically. */
  target_sets?: number | null;
  target_reps?: number | null;
  target_weight_kg?: number | null;
  notes?: string | null;
}

export interface Routine {
  id: number;
  name: string;
  default_duration_mins?: number | null;
  exercises: RoutineExercise[];
}

export interface RoutineInput {
  name: string;
  default_duration_mins?: number | null;
  exercises: RoutineExercise[];
}

/** What you did last time, for prefilling. Always your own history. */
export interface LastSession {
  date: string | null;
  activity_id: number | null;
  sets: ExerciseSet[];
}

export type TimeOfDay = 'morning' | 'afternoon' | 'evening' | 'night';

export interface Activity {
  id: number;
  date: string;
  name: string;
  activity_type: 'cardio' | 'strength';
  time_of_day?: TimeOfDay;
  duration_mins?: number;
  calories?: number;
  distance_km?: number;
  url?: string;
  notes?: string;
  tags?: string;
  icon?: string;
  /** Importer that created this row; absent for anything hand-entered. Not the
   *  same claim as `url` pointing at garmin.com, which only means you pasted a
   *  link. Read-only. */
  source?: string;
  external_id?: string;
  exercises: Exercise[];
}

/**
 * `exercises` is optional on the way in, and the omission is meaningful: both
 * the REST and the sync write paths take an absent key as "this edit is not
 * about the exercises" and leave the stored ones untouched, while `[]` means
 * "I removed them all". A cardio edit, or an edit to a row whose sets are not
 * cached, must omit rather than send an empty list.
 */
export type ActivityInput = Omit<Activity, 'id' | 'source' | 'external_id' | 'exercises'> & {
  exercises?: Exercise[];
};

export interface GarminRun {
  started_at: string;
  finished_at: string | null;
  ok: boolean;
  running: boolean;
  trigger: string;
  summary: Record<string, number>;
  errors: string[];
}

export interface GarminStatus {
  enabled: boolean;
  configured: boolean;
  scheduled_hour: number | null;
  timezone: string;
  lookback_days: number;
  sync_username: string | null;
  is_owner: boolean;
  running: boolean;
  /** The token is gone or rejected — a person has to go and re-login. */
  needs_reauth: boolean;
  /** Garmin is rate-limiting. Deliberately distinct from needs_reauth: logging
   *  in again to "fix" a 429 is what turns a short block into a long one. */
  rate_limited: boolean;
  last_run: GarminRun | null;
}

/** One row of GET /api/integrations/garmin/diagnose. */
export interface GarminDiagnosticCheck {
  name: string;
  result: 'pass' | 'fail' | 'warn' | 'info';
  detail: string;
}

export interface GarminDiagnosis {
  checked_at: string;
  checks: GarminDiagnosticCheck[];
}

export interface CalendarEvent {
  id: number;
  name: string;
  type: string;
  duration_mins?: number;
  icon?: string;
}

export interface RaceDistanceInfo {
  id: string;
  label: string;
  km: number;
  min_weeks: number;
  max_weeks: number;
}

export interface TrainingPlan {
  id: number;
  plan_name: string;
  plan_display_name: string;
  race_date: string;
  race_distance_km: number;
  start_date: string;
  status: 'active' | 'completed' | 'cancelled';
  created_at: string;
}

export interface TrainingPlanDetail extends TrainingPlan {
  planned_workouts: PlannedWorkout[];
}

export interface PlannedWorkout {
  id: number;
  plan_id: number;
  week_number: number;
  day_of_week: number;
  date: string;
  workout_type: string;
  description: string;
  target_distance_km?: number;
  target_pace_description?: string;
  completed: boolean;
  activity_id?: number;
  actual_distance_km?: number;
}

export interface WeeklyProgress {
  week_number: number;
  week_start: string;
  planned_distance_km: number;
  actual_distance_km: number;
  planned_run_km: number;
  actual_run_km: number;
  planned_bike_km: number;
  actual_bike_km: number;
  workouts_planned: number;
  workouts_completed: number;
}

export type ColorScheme = 'forest' | 'ocean' | 'sunset' | 'lavender' | 'slate';
export type DistanceUnit = 'km' | 'mi';
export type MeasurementUnit = 'cm' | 'in';
export type WeightUnit = 'kg' | 'lb';
export type WaterUnit = 'ml' | 'L' | 'oz' | 'cups';

export interface UserSettings {
  theme: 'light' | 'dark' | 'system';
  font_size: 'xs' | 'sm' | 'medium' | 'lg' | 'xl' | '2xl';
  font_family: string;
  content_width: 'narrow' | 'medium' | 'wide' | 'full';
  color_scheme: ColorScheme;
  distance_unit: DistanceUnit;
  measurement_unit: MeasurementUnit;
  weight_unit: WeightUnit;
  water_unit: WaterUnit;
  /** Which parts of the app this account sees — see lib/appMode.ts. */
  app_mode?: 'full' | 'strength';
  calorie_target?: number | null;
  protein_target?: number | null;
  /** Daily step goal. A count, so no unit conversion. */
  step_target?: number | null;
  /** Weekly training plan. Distances are km — convert only for display. */
  weekly_run_km?: number | null;
  weekly_bike_km?: number | null;
  /** Comma-separated discipline keys, e.g. "strength,stretch,swim". */
  weekly_disciplines?: string | null;
}

export interface BodyMeasurement {
  id: number;
  date: string;
  neck?: number;
  shoulders?: number;
  chest?: number;
  bicep_left?: number;
  bicep_right?: number;
  forearm_left?: number;
  forearm_right?: number;
  waist?: number;
  abdomen?: number;
  hips?: number;
  thigh_left?: number;
  thigh_right?: number;
  calf_left?: number;
  calf_right?: number;
  notes?: string;
}

export type BodyMeasurementInput = Omit<BodyMeasurement, 'id'>;

export type PhotoView = 'front' | 'side' | 'back';

export interface ProgressPhoto {
  id: number;
  date: string;
  view: PhotoView;
  notes?: string;
  url: string;
}

// Sharing types
export type DataCategory = 'daily_logs' | 'nutrition' | 'activities' | 'measurements' | 'photos';

export interface DataShare {
  id: number;
  shared_with_id: number;
  shared_with_name: string;
  shared_with_email: string;
  categories: DataCategory[];
}

export interface SharedWithMe {
  id: number;
  owner_id: number;
  owner_name: string;
  owner_email: string;
  categories: DataCategory[];
}

export interface ShareableUser {
  id: number;
  name: string;
  email: string;
}

// Import types
export interface ImportPreview {
  columns: string[];
  rows: Record<string, string>[];
  total_rows: number;
}

export interface ColumnMapping {
  csv_column: string;
  field: string;
  unit?: string;
}

export interface ImportRequest {
  data: Record<string, string>[];
  column_mapping: ColumnMapping[];
  unit_mapping: Record<string, string>;
}

export interface ImportResult {
  success_count: number;
  error_count: number;
  errors: string[];
}

// API Client
import { apiUrl } from '$lib/config';
import { tryRefreshToken } from '$lib/auth';

/**
 * An HTTP-level failure. Extends Error so every existing `err instanceof Error`
 * / `err.message` call site keeps working; `status` and `code` are additive, for
 * callers that need to branch on the machine-readable part of a body (e.g. the
 * 409 `password_not_set` that /auth/login returns for an unclaimed account).
 */
export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function doFetch(url: string, options?: RequestInit): Promise<Response> {
  return fetch(apiUrl(url), {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
    credentials: 'include',
  });
}

/**
 * Fetch a response body as an attachment and hand it to the browser as a
 * download. Honours the server's Content-Disposition filename when present.
 */
async function downloadFile(url: string, options?: RequestInit): Promise<void> {
  let res = await doFetch(url, options);

  if (res.status === 401) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      res = await doFetch(url, options);
    }
  }

  if (!res.ok) {
    if (res.status === 401) throw new Error('Unauthorized');
    try {
      const errorData = await res.json();
      throw new Error(errorData.detail || `HTTP ${res.status}`);
    } catch (e) {
      if (e instanceof Error && e.message !== `HTTP ${res.status}`) throw e;
      throw new Error(`HTTP ${res.status}`);
    }
  }

  const filename =
    res.headers.get('Content-Disposition')?.match(/filename="(.+)"/)?.[1] ?? 'download';
  const blobUrl = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(blobUrl);
}

async function fetchJSON<T>(url: string, options?: RequestInit): Promise<T> {
  let res = await doFetch(url, options);

  // One transparent refresh attempt on 401. /auth/refresh itself never
  // re-enters this branch (relative URL match) so we avoid an infinite loop.
  // /auth/login is excluded too: a 401 there means bad credentials, and
  // refreshing a stale cookie can't change that.
  if (res.status === 401 && !url.startsWith('/auth/refresh') && !url.startsWith('/auth/login')) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      res = await doFetch(url, options);
    }
  }

  if (!res.ok) {
    if (res.status === 401) {
      throw new ApiError('Unauthorized', 401);
    }
    // Try to get error detail from response body
    try {
      const errorData = await res.json();
      // FastAPI's 422 `detail` is an array of field errors, not a string —
      // never render it raw. Fall back to something a person can act on
      // rather than "HTTP 422".
      const detail =
        typeof errorData.detail === 'string'
          ? errorData.detail
          : res.status === 422
            ? 'That value is not valid. Please check and try again.'
            : null;
      throw new ApiError(detail || `HTTP ${res.status}`, res.status, errorData.code);
    } catch (e) {
      // Only our own ApiError may escape. A body that is not JSON -- uvicorn's
      // plain-text "Internal Server Error", a proxy's HTML 502 page -- makes
      // res.json() throw a SyntaxError, and letting that out loses the status
      // code entirely: callers saw a JSON parse error and called it offline.
      if (e instanceof ApiError) throw e;
      throw new ApiError(`HTTP ${res.status}`, res.status);
    }
  }

  return res.json();
}

async function fetchFormData<T>(url: string, formData: FormData): Promise<T> {
  const res = await fetch(apiUrl(url), {
    method: 'POST',
    body: formData,
    credentials: 'include',
  });

  if (!res.ok) {
    if (res.status === 401) {
      throw new Error('Unauthorized');
    }
    throw new Error(`HTTP ${res.status}`);
  }

  return res.json();
}

/**
 * Multipart POST whose response is plain text meant to be shown as-is. Unlike
 * fetchFormData it surfaces the server's `detail` (every error on the ingest
 * route is a sentence written for a person) and retries once after a refresh,
 * since a stale cookie on the first upload of the day is the common case.
 */
async function fetchFormText(url: string, formData: FormData): Promise<string> {
  const send = () =>
    fetch(apiUrl(url), { method: 'POST', body: formData, credentials: 'include' });
  let res = await send();
  if (res.status === 401 && (await tryRefreshToken())) {
    res = await send();
  }
  if (!res.ok) {
    if (res.status === 401) throw new ApiError('Unauthorized', 401);
    let detail: string | null = null;
    try {
      const body = await res.json();
      if (typeof body.detail === 'string') detail = body.detail;
    } catch {
      // not JSON; fall through to the status
    }
    throw new ApiError(detail || `HTTP ${res.status}`, res.status);
  }
  return res.text();
}

// ── Challenges ──
// A day-by-day program owned by one account. Progress is computed on the
// server from logged sessions; nothing here is ticked off directly.
export type ChallengeDayStatus = 'done' | 'partial' | 'missed' | 'rest' | 'today' | 'upcoming' | 'open';

export interface ChallengeTargetProgress {
  name: string;
  catalog_id: number | null;
  target_reps: number | null;
  target_seconds: number | null;
  done_reps: number;
  done_seconds: number;
  logged_without_numbers: boolean;
  met: boolean;
  notes: string | null;
}

export interface ChallengeDay {
  day: number;
  date: string;
  status: ChallengeDayStatus;
  targets: ChallengeTargetProgress[];
  /** What was written that day: per movement, or for the session (exercise
   *  null). Absent in a board cached before 2.26.3. */
  session_notes?: ChallengeNote[];
}

/** Where a challenge note is stored: a movement's own note, or line numbers
 *  in the session's note. Passed back unchanged to edit it. */
export interface ChallengeNoteRef {
  activity_id: number;
  exercise_id?: number;
  lines?: number[];
}

export interface ChallengeNote {
  exercise: string | null;
  note: string;
  /** Absent on a note shown before the server confirmed it. */
  ref?: ChallengeNoteRef;
}

export interface ChallengeMovement {
  name: string;
  muscle_group: string | null;
  video_url: string | null;
  notes: string | null;
}

export interface ChallengeProgress {
  id: number;
  name: string;
  /** How-to from the exercise library, keyed by catalog id. Absent in a board
   *  cached by a version older than 2.26.2. */
  movements?: Record<string, ChallengeMovement>;
  start_date: string;
  end_date: string;
  length_days: number;
  rest_days: number[];
  notes: string | null;
  today_day: number | null;
  days_done: number;
  training_days: number;
  streak: number;
  days: ChallengeDay[];
}

export interface ChallengeBoard {
  today: string;
  people: { user_id: number; name: string; is_me: boolean; challenge: ChallengeProgress | null }[];
}

export const api = {
  // Auth
  getMe: () => fetchJSON<User>('/auth/me'),
  // Username-or-email + password sign-in. Returns JSON (not a redirect) so the
  // SPA stays mounted; the session cookie rides back on the response.
  login: (username: string, password: string) =>
    fetchJSON<LoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  // Claim an account that predates password auth (password_hash IS NULL), and
  // sign in with the password just set. Returns the same shape as login(), so
  // the caller reuses the post-login bootstrap. Rejected — with a body that
  // does not say why — for any account that already has a password.
  setInitialPassword: (username: string, password: string) =>
    fetchJSON<LoginResponse>('/auth/set-initial-password', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  // Create an account. Requires the server's registration code, and 404s when
  // REGISTRATION_CODE is unset — signup is off unless the operator turns it on,
  // so the login screen only offers it after probing this.
  signup: (body: {
    registration_code: string;
    username: string;
    email: string;
    name: string;
    password: string;
  }) => fetchJSON<LoginResponse>('/auth/signup', { method: 'POST', body: JSON.stringify(body) }),
  logout: () => fetchJSON<{ status: string }>('/auth/logout', { method: 'POST' }),
  changePassword: (currentPassword: string, newPassword: string) =>
    fetchJSON<{ status: string }>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),

  // Daily Log
  getDailyLogs: (startDate?: string, endDate?: string, userId?: number, limit?: number) => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (userId) params.set('user_id', userId.toString());
    if (limit) params.set('limit', limit.toString());
    return fetchJSON<DailyLog[]>(`/api/daily-log/?${params}`);
  },
  getDailyLog: (date: string, userId?: number) => {
    const params = userId ? `?user_id=${userId}` : '';
    return fetchJSON<DailyLog>(`/api/daily-log/${date}${params}`);
  },
  saveDailyLog: (data: DailyLogInput) =>
    fetchJSON<DailyLog>('/api/daily-log/', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // Nutrition - Daily totals
  getDailyNutrition: (date: string, userId?: number) => {
    const params = userId ? `?user_id=${userId}` : '';
    return fetchJSON<DailyNutrition>(`/api/nutrition/daily/${date}${params}`);
  },
  saveDailyNutrition: (data: DailyNutritionInput) =>
    fetchJSON<DailyNutrition>('/api/nutrition/daily', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // Nutrition - Meals
  getMeals: (date?: string, userId?: number, startDate?: string, endDate?: string, limit?: number) => {
    const params = new URLSearchParams();
    if (date) params.set('meal_date', date);
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (userId) params.set('user_id', userId.toString());
    if (limit) params.set('limit', limit.toString());
    const query = params.toString() ? `?${params}` : '';
    return fetchJSON<Meal[]>(`/api/nutrition/meals${query}`);
  },
  getNutritionHistory: (startDate?: string, endDate?: string, userId?: number, limit?: number) => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (userId) params.set('user_id', userId.toString());
    if (limit) params.set('limit', limit.toString());
    const query = params.toString() ? `?${params}` : '';
    return fetchJSON<DailyNutrition[]>(`/api/nutrition/daily${query}`);
  },
  createMeal: (data: MealInput) =>
    fetchJSON<Meal>('/api/nutrition/meals', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  updateMeal: (id: number, data: MealInput) =>
    fetchJSON<Meal>(`/api/nutrition/meals/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  deleteMeal: (id: number) =>
    fetchJSON(`/api/nutrition/meals/${id}`, { method: 'DELETE' }),
  copyMealsFromYesterday: (targetDate: string) =>
    fetchJSON(`/api/nutrition/meals/copy-yesterday?target_date=${targetDate}`, {
      method: 'POST',
    }),
  uploadMealPhoto: (mealId: number, file: File, analyze = true) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('analyze', analyze.toString());
    return fetchFormData<Meal & { analysis?: FoodAnalysis }>(`/api/nutrition/meals/${mealId}/photo`, formData);
  },
  analyzeFoodPhoto: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return fetchFormData<FoodAnalysis>('/api/nutrition/analyze-photo', formData);
  },
  getMealPhotoUrl: (mealId: number) => `/api/nutrition/meals/${mealId}/photo`,
  // MyFitnessPal "Meals" screenshots, read on the server with OCR (no AI).
  // `today` is THIS device's date: "Today"/"Yesterday" in a screenshot resolve
  // against it, never the server clock. dryRun previews; a 409 is the
  // double-count guard, which `force` overrides. Returns the server's text.
  importMfpScreenshots: (
    files: File[],
    today: string,
    opts: { dryRun: boolean; force?: boolean },
  ) => {
    const formData = new FormData();
    for (const f of files) formData.append('images', f);
    formData.append('today', today);
    formData.append('dry_run', String(opts.dryRun));
    formData.append('force', String(opts.force ?? false));
    return fetchFormText('/api/ingest/mfp', formData);
  },

  // Food Items
  searchFoods: (q?: string, category?: string, userOnly = false, limit = 50) => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (category) params.set('category', category);
    if (userOnly) params.set('user_only', 'true');
    if (limit) params.set('limit', limit.toString());
    const query = params.toString() ? `?${params}` : '';
    return fetchJSON<FoodItem[]>(`/api/nutrition/foods${query}`);
  },
  createFoodItem: (data: FoodItemInput) =>
    fetchJSON<FoodItem>('/api/nutrition/foods', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  updateFoodItem: (id: number, data: FoodItemInput) =>
    fetchJSON<FoodItem>(`/api/nutrition/foods/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  deleteFoodItem: (id: number) =>
    fetchJSON(`/api/nutrition/foods/${id}`, { method: 'DELETE' }),
  searchExternalFoods: (q: string, limit = 15) => {
    const params = new URLSearchParams({ q, limit: limit.toString() });
    return fetchJSON<ExternalFoodResult[]>(`/api/nutrition/foods/search-external?${params}`);
  },
  importExternalFood: (data: ExternalFoodResult) =>
    fetchJSON<FoodItem>('/api/nutrition/foods/import-external', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // Activities
  getActivities: (startDate?: string, endDate?: string, userId?: number, limit?: number) => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (userId) params.set('user_id', userId.toString());
    if (limit) params.set('limit', limit.toString());
    return fetchJSON<Activity[]>(`/api/activities/?${params}`);
  },
  /** One activity, straight from the server.
   *
   * Deliberately not offline-aware: the caller reaches for this precisely when
   * the cached copy is suspect.
   */
  getActivity: (id: number) => fetchJSON<Activity>(`/api/activities/${id}`),
  createActivity: (data: ActivityInput) =>
    fetchJSON<Activity>('/api/activities/', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  updateActivity: (id: number, data: ActivityInput) =>
    fetchJSON<Activity>(`/api/activities/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  deleteActivity: (id: number) =>
    fetchJSON(`/api/activities/${id}`, { method: 'DELETE' }),

  // ── The shared exercise library ────────────────────────────────────────
  // These rows belong to the install, not to an account: whatever one person
  // adds, the other sees. History stays private — getLastSession always answers
  // for the signed-in account only.
  getCatalog: (q?: string, includeArchived = false) => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (includeArchived) params.set('include_archived', 'true');
    return fetchJSON<CatalogEntry[]>(`/api/exercise-catalog/?${params}`);
  },
  createCatalogEntry: (data: CatalogInput) =>
    fetchJSON<CatalogEntry>('/api/exercise-catalog/', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  /** PUT: the body is the whole entry, and an omitted field is cleared. */
  updateCatalogEntry: (id: number, data: CatalogInput) =>
    fetchJSON<CatalogEntry>(`/api/exercise-catalog/${id}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  /**
   * PATCH: only the fields present change.
   *
   * Use this whenever the caller is changing *one thing*. Sending a partial
   * body to `updateCatalogEntry` above silently wipes everything it omits —
   * which it did, once, from the workout screen: a movement lost its muscle
   * group, video link and form notes for both accounts because a sheet that
   * only offered "how is this measured" sent only that.
   */
  patchCatalogEntry: (id: number, data: Partial<CatalogInput>) =>
    fetchJSON<CatalogEntry>(`/api/exercise-catalog/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(data),
    }),
  /** Archives rather than deletes — other people's sessions reference it. */
  archiveCatalogEntry: (id: number) =>
    fetchJSON(`/api/exercise-catalog/${id}`, { method: 'DELETE' }),
  getLastSession: (id: number) =>
    fetchJSON<LastSession>(`/api/exercise-catalog/${id}/last`),

  // ── Routines (per account) ───────────────────────────────────────────────
  getRoutines: () => fetchJSON<Routine[]>('/api/routines/'),
  createRoutine: (data: RoutineInput) =>
    fetchJSON<Routine>('/api/routines/', { method: 'POST', body: JSON.stringify(data) }),
  updateRoutine: (id: number, data: RoutineInput) =>
    fetchJSON<Routine>(`/api/routines/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteRoutine: (id: number) =>
    fetchJSON(`/api/routines/${id}`, { method: 'DELETE' }),
  getCalendar: (year: number, month: number, userId?: number) => {
    const params = userId ? `?user_id=${userId}` : '';
    return fetchJSON<Record<string, CalendarEvent[]>>(
      `/api/activities/calendar/${year}/${month}${params}`
    );
  },

  // Settings
  getSettings: () => fetchJSON<UserSettings>('/api/settings/'),
  updateSettings: (data: Partial<UserSettings>) =>
    fetchJSON<UserSettings>('/api/settings/', {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  // Streams a JSON backup of the signed-in user's OWN rows straight to the
  // browser as a download; there is no server-side copy to point at, so this
  // returns nothing. Not a whole-database dump — see backend settings.py.
  downloadBackup: () => downloadFile('/api/settings/backup', { method: 'POST' }),

  // Body Measurements
  getMeasurements: (startDate?: string, endDate?: string, userId?: number) => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (userId) params.set('user_id', userId.toString());
    return fetchJSON<BodyMeasurement[]>(`/api/measurements/?${params}`);
  },
  getLatestMeasurement: (userId?: number) => {
    const params = userId ? `?user_id=${userId}` : '';
    return fetchJSON<BodyMeasurement | null>(`/api/measurements/latest${params}`);
  },
  getMeasurement: (date: string, userId?: number) => {
    const params = userId ? `?user_id=${userId}` : '';
    return fetchJSON<BodyMeasurement>(`/api/measurements/${date}${params}`);
  },
  saveMeasurement: (data: BodyMeasurementInput) =>
    fetchJSON<BodyMeasurement>('/api/measurements/', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  deleteMeasurement: (id: number) =>
    fetchJSON(`/api/measurements/${id}`, { method: 'DELETE' }),

  // Progress Photos
  getPhotos: (startDate?: string, endDate?: string, view?: PhotoView, userId?: number) => {
    const params = new URLSearchParams();
    if (startDate) params.set('start_date', startDate);
    if (endDate) params.set('end_date', endDate);
    if (view) params.set('view', view);
    if (userId) params.set('user_id', userId.toString());
    return fetchJSON<ProgressPhoto[]>(`/api/photos/?${params}`);
  },
  getPhotosByDate: (date: string, userId?: number) => {
    const params = userId ? `?user_id=${userId}` : '';
    return fetchJSON<ProgressPhoto[]>(`/api/photos/date/${date}${params}`);
  },
  uploadPhoto: (file: File, date: string, view: PhotoView, notes?: string) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('photo_date', date);
    formData.append('view', view);
    if (notes) formData.append('notes', notes);
    return fetchFormData<ProgressPhoto>('/api/photos/upload', formData);
  },
  deletePhoto: (id: number) =>
    fetchJSON(`/api/photos/${id}`, { method: 'DELETE' }),
  getPhotoUrl: (id: number) => `/api/photos/file/${id}`,

  // Sharing
  getMyShares: () => fetchJSON<DataShare[]>('/api/sharing/my-shares'),
  getSharedWithMe: () => fetchJSON<SharedWithMe[]>('/api/sharing/shared-with-me'),
  getShareableUsers: () => fetchJSON<ShareableUser[]>('/api/sharing/users'),
  createShare: (email: string, categories: DataCategory[]) =>
    fetchJSON<DataShare>('/api/sharing/', {
      method: 'POST',
      body: JSON.stringify({ shared_with_email: email, categories }),
    }),
  updateShare: (id: number, categories: DataCategory[]) =>
    fetchJSON<DataShare>(`/api/sharing/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ categories }),
    }),
  deleteShare: (id: number) =>
    fetchJSON(`/api/sharing/${id}`, { method: 'DELETE' }),

  // Import
  previewCsv: (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    return fetchFormData<ImportPreview>('/api/import/preview', formData);
  },
  importActivities: (data: ImportRequest) =>
    fetchJSON<ImportResult>('/api/import/activities', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  importDailyLogs: (data: ImportRequest) =>
    fetchJSON<ImportResult>('/api/import/daily-logs', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  importMeasurements: (data: ImportRequest) =>
    fetchJSON<ImportResult>('/api/import/measurements', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  importMeals: (data: ImportRequest) =>
    fetchJSON<ImportResult>('/api/import/meals', {
      method: 'POST',
      body: JSON.stringify(data),
    }),

  // Challenges
  getChallengeBoard: () => fetchJSON<ChallengeBoard>('/api/challenges/board'),
  deleteChallenge: (id: number) => fetchJSON(`/api/challenges/${id}`, { method: 'DELETE' }),
  // Edit or remove (new: '') one of your own challenge notes. Online only:
  // refuses with 409 if the note changed since it was shown.
  /** Log a batch into that day's one challenge session (merged server-side). */
  logChallengeSession: (data: ActivityInput) =>
    fetchJSON<{ ok: boolean }>('/api/challenges/log', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  /** Fold a day logged in several sittings into one session. Idempotent. */
  mergeChallengeSessions: () =>
    fetchJSON<{ folded: number }>('/api/challenges/merge-sessions', { method: 'POST' }),
  editChallengeNote: (note: ChallengeNote, newText: string) =>
    fetchJSON<{ ok: boolean }>('/api/challenges/notes', {
      method: 'PATCH',
      body: JSON.stringify({
        ...note.ref,
        exercise: note.ref?.exercise_id != null ? null : note.exercise,
        old: note.note,
        new: newText,
      }),
    }),

  // Training Plans
  getRaceDistances: () => fetchJSON<RaceDistanceInfo[]>('/api/training/distances'),
  getTrainingPlans: () => fetchJSON<TrainingPlan[]>('/api/training/plans'),
  getTrainingPlan: (id: number) => fetchJSON<TrainingPlanDetail>(`/api/training/plans/${id}`),
  createTrainingPlan: (opts: { race_distance: string; race_date: string; total_weeks?: number; start_date?: string; terrain?: string; include_bike?: boolean; bike_intensity?: number; rest_days?: number }) =>
    fetchJSON<TrainingPlan>('/api/training/plans', {
      method: 'POST',
      body: JSON.stringify(opts),
    }),
  deleteTrainingPlan: (id: number) =>
    fetchJSON(`/api/training/plans/${id}`, { method: 'DELETE' }),
  updatePlanStatus: (id: number, status: string) =>
    fetchJSON<TrainingPlan>(`/api/training/plans/${id}/status`, {
      method: 'PUT',
      body: JSON.stringify({ status }),
    }),
  completeWorkout: (workoutId: number, activityId?: number) =>
    fetchJSON<PlannedWorkout>(`/api/training/workouts/${workoutId}/complete`, {
      method: 'PUT',
      body: JSON.stringify({ activity_id: activityId }),
    }),
  uncompleteWorkout: (workoutId: number) =>
    fetchJSON<PlannedWorkout>(`/api/training/workouts/${workoutId}/uncomplete`, { method: 'PUT' }),
  updateWorkout: (workoutId: number, data: { workout_type?: string; description?: string; target_distance_km?: number; target_pace_description?: string }) =>
    fetchJSON<PlannedWorkout>(`/api/training/workouts/${workoutId}`, {
      method: 'PUT',
      body: JSON.stringify(data),
    }),
  getTrainingProgress: (planId: number) =>
    fetchJSON<WeeklyProgress[]>(`/api/training/plans/${planId}/progress`),
  getTrainingCalendar: (year: number, month: number) =>
    fetchJSON<Record<string, PlannedWorkout[]>>(`/api/training/calendar/${year}/${month}`),

  // Integrations. Server operational state — always api.*, never offlineApi.*:
  // this must not enter Dexie, and offline it should read as unavailable rather
  // than as a stale "last synced" that was true an hour ago.
  getGarminStatus: () => fetchJSON<GarminStatus>('/api/integrations/garmin/status'),
  // Every server-side step the status endpoint takes, each run on its own, so
  // the one that fails is named instead of collapsing into a bare 500.
  diagnoseGarmin: () => fetchJSON<GarminDiagnosis>('/api/integrations/garmin/diagnose'),
  // 202 and returns immediately; the pull is a blocking chain of rate-limited
  // requests. Poll getGarminStatus() for the outcome — failures inside the run
  // cannot come back as a status code here.
  runGarminSync: () =>
    fetchJSON<{ started: boolean; reason?: string }>('/api/integrations/garmin/sync', {
      method: 'POST',
    }),
};
