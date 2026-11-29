# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## JOURNAL.md

`JOURNAL.md` is the running engineering journal — what was done, what was **tried and abandoned**,
and traps found the hard way. Entries are newest-first.

- **Every session**: read the top 1–2 entries before starting work.
- **Designing or reworking a feature**: read the whole journal first. The recorded dead ends are the
  point — cheaper to read than to rediscover.
- **After non-trivial work**: add an entry. A non-obvious fix, an approach dropped and why, a
  constraint discovered, a decision whose rationale won't survive in the diff. Routine work does not
  earn an entry — the file stays short enough to keep being read.

A `PreToolUse` hook (`.claude/hooks/journal-check.sh`) enforces the timing: a commit that touches
`frontend/src/` or `backend/app/` without `JOURNAL.md` staged is blocked once with a reminder.
Write the entry then, or re-run the same commit if the change is routine — it goes through. The
entry belongs with the commit rather than at session end because a crashed session has no end.

Same format as `jobly.app/JOURNAL.md`. `CHANGELOG.md` records what shipped for a user; the journal
records what it cost and what not to try again.

Askesis is a personal fitness/health tracker (daily log, nutrition, activities,
measurements, progress photos) for a handful of accounts. It is Tier 1 in the
`ai_codespace` portfolio — see the workspace `CLAUDE.md` for the cross-app conventions this
repo is expected to follow (offline-first, PWA, real auth).

## Commands

```bash
./run-dev.sh                 # both halves: venv + migrations + uvicorn :8000 + vite :5173
```

`run-dev.sh` copies `backend/.env.example` → `backend/.env` on first run, which sets
`DEV_MODE=true`. Vite proxies `/api` and `/auth` to `:8000`, so the frontend is same-origin
in dev. API docs at `:8000/docs`.

`:8000` is a popular port and another app on the machine may already hold it. Point both
halves somewhere else rather than giving up on the dev server — `API_PROXY_TARGET` is
read by `vite.config.ts` and forwarded into the container by `docker-compose.dev.yml`:

```bash
cd backend && ./venv/bin/python -m uvicorn app.main:app --port 8011   # or any free port
cd frontend && API_PROXY_TARGET=http://localhost:8011 ./npm.sh run dev
```

**Two compose files, and they never run on the same machine.** `docker-compose.yml` is
the production stack and runs only on the home server, driven by `deploy.sh`; it requires real
secrets and will not load anywhere else. `docker-compose.dev.yml` is the frontend
toolchain and runs only on a dev machine. Nothing in the dev file is deployed or touches
the production database.

**The frontend toolchain is containerised** in `docker-compose.dev.yml`, so a machine
with Docker but no Node can still develop:

```bash
docker compose -f docker-compose.dev.yml run --rm npm run check
docker compose -f docker-compose.dev.yml up vite          # dev server on :5173
```

`frontend/npm.sh` wraps that — it execs the real `npm` when one is on PATH and otherwise
forwards to the `npm`/`vite` service, so there is one definition of the toolchain rather
than two. `run-dev.sh` goes through it. Four things those files exist to get right, each
of which is a comment where it matters:

- **It is a separate compose file.** `docker-compose.yml` is the production tailnet deploy
  and declares `POSTGRES_PASSWORD`/`TS_AUTHKEY` as required (`${VAR:?}`). Compose
  interpolates the whole file before running anything, so a dev service living there
  would refuse to start on any machine without the production secrets. `profiles:` does
  not help — it gates startup, not interpolation. The dev file pins
  `name: askesisapp-dev` so it cannot land in the production stack's namespace.
- **The repo root is mounted**, not `frontend/` — `vite.config.ts` reads `../VERSION`, and
  a narrower mount fails as a confusing svelte-check error about a missing `/VERSION`.
- **It runs as the calling uid** (`DOCKER_UID`/`DOCKER_GID`, exported by `npm.sh`), or
  `build/` and `.svelte-kit/` come back root-owned and block the next native build.
- **`vite` uses `network_mode: host`**, because the dev proxy targets
  `http://localhost:8000`, which inside a bridged container is the container itself. That
  makes the dev server Linux-only. `npm.sh` also names that container and traps its own
  exit to remove it: `docker compose run` does *not* stop its container when the client is
  killed (unlike `docker run`), and `run-dev.sh` kills by PID on Ctrl-C — without the trap
  vite survives and holds `:5173` against the next run.

**Pre-commit checks**:

```bash
cd backend  && ruff check . && ruff format --check .
cd backend  && ./venv/bin/python -m pytest                  # needs tesseract for the OCR tests
cd frontend && ./npm.sh run check && ./npm.sh run build   # svelte-check, then vite build
```

The backend has a small pytest suite (`backend/tests/`: the MyFitnessPal OCR parser and
the ingest endpoint); `pip install -r requirements-dev.txt && python -m pytest`, and the
parser tests skip without the `tesseract` binary. The frontend has none: `npm run check` +
`npm run build` is its only safety net, so run both.

CI (`.github/workflows/ci.yml`) runs two backend checks that lint can't stand in for, and
both catch failures that only appear at container boot. Run them locally after deleting a
module or adding a migration:

```bash
cd backend
python -c "import app.main"                       # ruff doesn't resolve imports; a dangling
                                                  # importer passes lint and crash-loops
python -m alembic upgrade head && python -m alembic downgrade base   # every migration must
                                                  # be reversible, and this catches SQLite
                                                  # batch_alter_table mistakes before Postgres
```

CI also guards releases: a `vX.Y.Z` tag must match `VERSION`, and a `VERSION` change must
touch `CHANGELOG.md`. Both only fire on hand edits — `scripts/release.sh` does it right.

**Migrations** (`backend/db.sh` wraps Alembic; details in `backend/MIGRATIONS.md`):

```bash
cd backend
./db.sh new add_user_avatar   # autogenerate after editing app/models.py
./db.sh migrate               # alembic upgrade head
./db.sh status
./db.sh fresh                 # DESTRUCTIVE — dev only
```

**Read what `./db.sh new` generates; never apply it unread.** It compares
`app/models.py` against the dev database, and the models have drifted from it in
ways that are deliberate — the Google columns are kept on purpose, several
indexes were renamed in the models but not in the DB — so autogenerate proposes
those as changes too, alongside the one you wanted. Every migration in this repo
is hand-written for that reason: use the generated file as a diff to read, then
write the single change yourself.

Until 2026-09-27 it was worse than noisy: `migrations/env.py` never imported
`app.models`, so the metadata alembic compared against was empty and autogenerate
emitted a migration that **dropped every table in the schema**. Fixed, and the
import carries a comment saying why it must stay.

**Releasing** (`RELEASING.md` is the full process):

```bash
./scripts/release.sh 0.3.0   # guards + CI checks, writes VERSION, rolls CHANGELOG,
                             # commits, annotated tag v0.3.0 — does NOT push
```

`VERSION` at the repo root is the single source of truth (backend reads it, Vite inlines
it). Release tags are plain `vX.Y.Z`; `v0.1.0-pre-simplify` and `v0.2.0-simplified` are
historical checkpoints, not releases. Write notes under `## [Unreleased]` in
`CHANGELOG.md` as you go — `release.sh` refuses to run with an empty section, and CI
fails any change to `VERSION` that doesn't touch `CHANGELOG.md`. Each released entry
records the Alembic head it shipped with, because that's what a rollback needs.

**Deploy**: `./deploy.sh` deploys the **latest `vX.Y.Z` tag** (fetch → `checkout
--detach` → `docker compose down` → `up -d --build`), not the tip of main.
`./deploy.sh v0.2.0` pins/rolls back; `./deploy.sh main` deploys unreleased work
explicitly. It exports `GIT_SHA`/`GIT_REF` as build args so the container can report
itself via `GET /api/version`, which is what the sidebar label reads at runtime.
After `up -d` it smoke-tests the deploy: it polls `$PUBLIC_URL/api/version` (from
`.env`) until the new commit is served, then asserts `http://<tailnet-ip>:8000` is
refused. That check exists because nothing else in the repo makes an HTTP request —
CI, `release.sh` and the image build all stop at `import app.main`, and `release.sh`
overrides the `CMD`, so the uvicorn invocation is never executed by any gate.
Read `SELF_HOSTING.md` first — it covers the Tailscale sidecar, the photo-uploads bind
mount, and why the app gets its own tailnet hostname. **Rolling the container back does
not roll the database back** (`alembic upgrade head` runs on every start) — see
`RELEASING.md`.

## One client

The SvelteKit PWA in `frontend/` is the only client. It stores to Dexie (IndexedDB) and talks
to the FastAPI backend same-origin over cookie auth.

The native Kotlin app (`android-native/`) and the Capacitor wrapper (`frontend/android/`) were
both deleted at tag `v0.1.0-pre-simplify`, along with Railway support. Check out that tag if
you need any of it. The simplification is **done** as of v1.0.0 — Google Drive, Sheets, OAuth
and the local-profile mode are all gone (`~/.claude/plans/lots-of-changes-in-eager-hinton.md`
is the plan that was executed, kept for rationale). What remains of that work is data, not
code: the dead Google columns below, and the Drive photo export (`backend/scripts/adopt_photos.py`).

## Backend (`backend/`)

FastAPI + SQLAlchemy 2.0 (`Mapped[...]` style) + Alembic. Postgres in production, SQLite for
local dev. `app/main.py` mounts every router under `/api/<domain>` (plus `/auth`) and, if
`backend/static/` exists, serves the built SPA from the same process with an index.html
fallback — that's how the single-container Docker deploy works.

Key modules:

- `app/models.py` — the whole schema. Sync-relevant rows carry `updated_at` and
  `deleted_at` (soft delete).
- `app/routers/auth.py` — `get_current_user` is the dependency everything uses.
- `app/routers/sync.py` — the offline-sync protocol (below).
- `app/units.py` — **everything is stored canonical metric** (kg, km, cm, ml). Conversion to
  the user's preferred unit happens at the API boundary. Never persist an imperial value.
- `app/storage.py` — resolves every stored media path against `UPLOADS_DIR`. Progress and
  meal photos are written to the server's own disk; the DB stores a path relative to that dir.
- `app/security.py` — bcrypt hashing for password auth, with a constant-time miss path.
- `app/food_search.py` — falls back to USDA FoodData Central + Open Food Facts when the local
  `foods` table has few hits. `USDA_API_KEY` is optional (Open Food Facts needs no key); with
  it unset that half is simply skipped.
- **Not every set is a weight and a rep count.** `exercise_catalog.tracking_type`
  (`weight_reps` | `reps` | `time` | `distance_time`) says what a set of a
  movement *is*, and `exercise_sets` carries `duration_seconds` and `distance_m`
  alongside `weight_kg`/`reps`. The kind lives on the movement, not the set — a
  plank is timed whoever is doing it — and it is editable from inside a running
  session, because that is where a wrong one gets noticed. `weight_reps` stays
  the default for pull-ups and dips: a blank weight already reads as bodyweight.
  Four screens render a set (the live logger's "last" column, the activity
  history, the activity editor, the MCP read tools) and the first three go
  through `lib/utils/sets.ts::describeSet`; a fourth private copy is how a plank
  came to read as "BW".
- **`PUT /api/exercise-catalog/{id}` replaces; `PATCH` merges.** The PUT's body
  is the whole entry and an omitted field is *cleared*. Changing one thing —
  the workout screen's "how is this measured" sheet — must use PATCH, which maps
  to `planning.update_catalog_entry(replace=False)`, the same semantic the MCP
  connector uses. Sending a partial body to the PUT wiped a movement's muscle
  group, video link and form notes for both accounts; `check_mcp_writes.py`
  asserts the merge semantic now.
- `app/routers/training.py` — race-plan generation (`RACE_DISTANCES` bounds each distance's
  plan length); `TrainingPlan`/`PlannedWorkout` rows, matched against logged `Activity` rows.
- `app/routers/nutrition.py` — meal CRUD plus optional Gemini meal-photo analysis
  (`gemini-1.5-flash`). Without `GEMINI_API_KEY`, `/api/nutrition/analyze-photo` returns 503
  and nothing else changes. This is the only LLM call in the app.
- **Who may connect is a list, and empty means nobody.** `MCP_ALLOWED_USERS`
  (usernames) is checked at sign-in, refresh and per request. A password change
  must go through `routers/auth.py::record_password_change`, which advances
  the epoch *and* revokes MCP grants; `oauth._refresh` also refuses a grant older
  than the last change, as a backstop. A rotated refresh token presented again
  revokes that client's grants (`prior_refresh_token_hash`).
- **The MCP connector is client-agnostic.** It is a standard remote MCP server
  (streamable HTTP `/mcp`, RFC 9728 discovery, RFC 7591 registration, PKCE S256,
  optional RFC 8707 audience), so Gemini CLI or any other client connects on the
  same terms as Claude — `_redirect_allowed` permits any loopback redirect, and
  the consent page names the client from its own registration. The remaining
  Claude-specific strings are comments. `backend/scripts/check_oauth_flow.py`
  drives the whole flow in-process as a *non-Claude* native client and runs in
  CI; it is the only executable coverage of that surface, because `server.py`
  imports the MCP SDK and CI cannot install it (`oauth.py` deliberately does
  not). Setup for each client is in `SELF_HOSTING.md`.
- `app/planning.py` — the exercise library, routines and targets, as plain
  SQLAlchemy with **no FastAPI**. It exists so `mcp_server/` can call it: that
  package may not import `app.routers` (CI greps for it, and the MCP image ships
  no FastAPI), so without this module the connector would need a second copy of
  every validation rule. The routers are thin wrappers over it. A write that
  belongs to *what you did* rather than *what you plan* does not go here — the
  MCP connector's permission is effectively "everything this module exposes".
- `app/intake_log.py` — **the one exception**: `log_day_nutrition` writes a day's
  meal calories (one label-only `Meal` row per Breakfast/Lunch/Dinner/Snack,
  updated rather than duplicated) and macros (`DailyNutrition`), so a
  MyFitnessPal screenshot shared to Claude can be logged. Separate from
  `planning.py` so that module stays plans-only. The DB role gets INSERT/UPDATE,
  never DELETE, on exactly those two tables (`scripts/mcp_db_role.sql` asserts
  it). Its rules mirror the Daily Log's quick entry — change one, change both.
  `mode="add"` adds on the server, so a model never read-modify-writes a total.
  `log_meal` writes one meal's macros (columns on `meals`) and moves the day's
  `DailyNutrition` total by that meal's change. The day total stays the only
  number readers use. Every meal delete must call `release_meal_macros`.
- `app/history_log.py` — `log_weight` and `log_workout` for the connector.
  Weight writes go through a Core insert because the role's `daily_logs`
  grant is column-level and an ORM insert names every column. Sessions are
  INSERT-only at the role. Test grant changes against real Postgres; SQLite
  has none.
- `app/mfp_ocr.py` + `app/mfp_ingest.py` + `routers/ingest.py` — the
  MyFitnessPal screenshot import (`POST /api/ingest/mfp`). Three layers:
  image → numbers (Tesseract, strict regex, Pillow only), numbers → rows
  (through `intake_log.log_meal`, never a direct `Meal` write), HTTP. Two
  ways in, told apart by the `Authorization` header: the Nutrition page's
  import button sends none and rides on the session cookie (meals go to
  the signed-in user); an iPhone Shortcut sends `Bearer MFP_INGEST_TOKEN`
  (meals go to `MFP_INGEST_USER` or the only account). A request with the
  header is judged on the header alone. **The double-count guard**:
  a day whose `DailyNutrition` macros are not the sum of its meals' refuses
  unless `force=true`, which first sets the day to its meals. Dates come
  from the client's `today` field, never the server clock. Each meal is a
  savepoint, which is why `database.py` makes SQLAlchemy issue BEGIN on
  SQLite -- and why a SQLite test session must `rollback()` before it can
  see what the app committed.
- **A Daily Log save writes only the fields named in `_edited`**
  (`provenance.writable_fields`). The rest of the payload is the page's stale
  echo, and writing it erased values saved elsewhere.
- `app/challenges.py` — day-by-day challenges (a 30-day calisthenics plan),
  one per account, written through the connector's `save_challenge`. **A
  day's completion is computed from that date's logged sessions, never
  stored**; targets are day totals. The router's `/board` adds the accounts
  that share `activities` with you. `deploy.sh` re-applies
  `mcp_db_role.sql` on every deploy, so a new connector table needs only its
  GRANT added there.
- `app/food_library.py` — `save_food` / `search_foods` for the MCP connector:
  labels and home recipes (ingredients in `food_items.notes`), matched on
  name + brand case-insensitively, shared unless private. Library data, so the
  role gets INSERT/UPDATE on `food_items`, no DELETE. Its bounds are at least
  as strict as `FoodItemCreate`, because a stored value the response model
  rejects 500s the app's whole food list. The food PUT keeps `notes` unless
  the request names it — the app's editor predates the column.
- `app/routers/settings.py` — `POST /api/settings/backup` streams **the caller's own rows**
  back as portable JSON (same format on SQLite and Postgres); `POST /api/settings/restore`
  puts one back. Both are governed by `_BACKUP_SPEC`, a per-table allow-list with the
  column set taken from SQLAlchemy metadata. `users`, `report_tokens` and `data_shares`
  are never read or written — password hashes and share grants are out of the format by
  construction. Restore overwrites `user_id` with the caller's, so an uploaded file can
  never grant cross-user access, and it builds statements from `Table` objects rather than
  interpolating any name from the file. A whole-DB snapshot is an operator task
  (`pg_dump` on the box) — see `SELF_HOSTING.md`.

**Three data-movement paths, easy to confuse.** They are not interchangeable:

| Path | Endpoints | Format | For |
|---|---|---|---|
| Backup/restore | `POST /api/settings/backup`, `/restore` | JSON, `_BACKUP_SPEC` allow-list | the caller's own rows, round-trippable |
| Export/import DB | `GET /api/export/sqlite`, `POST /api/export/import-db` | a `.db` file | handing a snapshot to `analysis/` |
| CSV import | `POST /api/import/{preview,activities,daily-logs,measurements,meals}` | CSV | pulling in data from another tracker |

`backend/scripts/` holds the operator-side counterparts: `manage_users.py` (the only way to
create an account), `restore_backup.py` (restore a backup JSON from the shell), and
`adopt_photos.py` (match hand-copied photo files in `<uploads>/_inbox/` to their DB rows;
dry-run by default, `--apply` to commit).

### Auth

Username + password, and nothing else. `POST /auth/login` verifies a bcrypt hash and sets an
httponly `access_token` cookie; the cookie is the only session mechanism (no bearer headers).
`POST /auth/refresh` re-issues it, accepting a token that expired within a 7-day grace window.

There is **no self-signup**. Accounts are created on the server:

```bash
cd backend            # required — config is read relative to the working dir
python scripts/manage_users.py create --username u --email u@x --name "U"
python scripts/manage_users.py set-password --username u
```

Run it from `backend/`, not the repo root: `Settings.Config.env_file = ".env"` resolves
against the cwd, so from the root it finds no `.env` and exits on the placeholder
`SECRET_KEY` guard. In the container the same rule applies — `WORKDIR` is `/app/backend`,
so it is `docker compose exec app python scripts/manage_users.py`, without a `backend/`
prefix.

`DEV_MODE=true` short-circuits auth entirely and returns a synthetic `dev@askesis.local`
user, and disables secure cookies. Anything gated on real identity can't be exercised in dev
mode.

`get_settings()` calls `validate_production()` and **`sys.exit(1)`** if `SECRET_KEY` is still
the placeholder while `DEV_MODE` is false.

### Sharing and public reports

Two separate mechanisms, easy to confuse:

- `DataShare` + `check_view_permission(user_id, category, ...)` — a user grants another user
  read access to specific categories. Any router that accepts a `user_id` query param must go
  through `check_view_permission`, not `get_current_user` alone. The frontend side is
  `stores/viewContext.ts` (the "viewing as" mode) and `UserSwitcher.svelte`.
- `ReportToken` + `/api/report` + the `/report/[token]` route — an unauthenticated public
  link. `+layout.svelte` special-cases `/report/` as a public route that bypasses the auth
  gate; keep that in sync if more public routes appear.

## Frontend (`frontend/`)

SvelteKit 2 (on Svelte 4) with `adapter-static` in **pure SPA mode** — `+layout.ts` sets
`ssr = false, prerender = false`. There are no server routes; don't add `+page.server.ts`.
Tailwind, `lucide-svelte`, `layerchart`. `vite-plugin-pwa` with `registerType: 'prompt'`
(the `SWUpdatePrompt.svelte` component is what guarantees new JS lands before Dexie opens, so
migrations run — don't remove it).

Three layers, and the distinction matters:

1. `lib/api/client.ts` — thin `fetch` wrapper + all server-shaped types. Network only.
2. `lib/db.ts` — Dexie schema. **Versions are append-only**; add `version(N+1)` with an
   `.upgrade()` rather than editing an existing block. Rows carry `localId` (client identity),
   `serverId` (null until first sync) and `updatedAt`.
3. `lib/stores/data.ts` (`offlineApi`) — the offline-aware layer components should call.
   Writes hit Dexie first, then queue into `pendingSync`.

Plus one file that exists only to hold an invariant: `lib/merge-lock.ts` (`serializeMerge`).
Read its header before touching either merge path.

`lib/config.ts` is just an `apiUrl()` passthrough (every request is same-origin) and
`lib/auth.ts` is only `tryRefreshToken()` — auth rides on the `access_token` cookie, so every
fetch just needs `credentials: 'include'`.

### The sync protocol

```
write:  component → offlineApi → Dexie (instant) → pendingSync queue → POST /api/sync/push
read:   component ← Dexie ← GET /api/sync/changes?since=<cursor>
```

- `push` returns a per-change `{index, ok, serverId, error}` array. `lib/sync.ts` deletes
  **only** the queue entries the server confirmed `ok`, so a partial failure retries the rest.
- A `TypeError` from `fetch` is treated as "offline" (queue stays intact); a 404 means the
  server predates the sync endpoints and is a silent no-op.
- `changes` returns rows where `updated_at > since` **or** `deleted_at > since`, scoped to
  `current_user`. Client-side `mergeServerRecord` matches on `serverId`, falling back to
  `date` to avoid duplicating a locally-created row.
- `_EXCLUDE_FIELDS` in `sync.py` strips client-only fields (`localId`, `userId`, …) before
  they touch a model — extend it when adding client-side bookkeeping fields.
- `collapseQueue` folds the queue before pushing, so a create-then-delete of a row the server
  never saw doesn't insert it and then delete it — it pushes nothing.
- `applyServerIds` writes each server-assigned id back onto its local row **and** onto the
  queue entries still referencing it. Skipping that sends a local id to the server as if it
  were a server id.
- Local-profile mode is **gone**. What's left is a one-time rescue: a browser that used it
  still holds those rows in IndexedDB and nowhere else, so `countLocalProfileData()` /
  `migrateLocalToCloud()` behind `MigrateLocalDataBanner.svelte` offer to re-target them at
  the logged-in user. Photos are counted but deliberately not migrated (they need a real
  upload, not a queue entry). "Not now" hides the banner for the session only — those rows
  are the single copy of that data.

**Invariants that no single file makes obvious:**

*Every server→Dexie merge runs under `serializeMerge` (`lib/merge-lock.ts`).* Two independent
paths write server data into Dexie — `hydrateFromServer` → `mergeServerRows` (cold start, bulk)
and `pullFromServer` → `mergeServerRecord` (the incremental feed). Both are read-then-write
over `await`s, so unserialized they interleave and a fresh browser imports the whole dataset
twice. Ordering the calls at startup does not fix it; both are reachable independently
afterwards. Any new merge path must take the same lock.

*Rows are owned, and the cache is one account's alone.* This is a household app on shared
browsers, so every cached read filters `userId === currentUserId()` and every cached write
stamps it. Consequences: a row with no `userId` is served to nobody until a server merge
confirms its owner; signed out, nothing is served from Dexie at all; and reads scoped to
another user (the "shared with me" path, `_userId` truthy) bypass Dexie in **both**
directions — never served from it, never written to it.

Duplicate resolution is shared, not per-call-site: `preferRow` / `pickCanonicalRow` /
`findDuplicateDateIds` / `findDuplicateServerIds` in `db.ts` are the single tie-break, used by
both `sync.ts` and `data.ts`. Match with `pickCanonicalRow`, never `.first()` — two local rows
can claim the same server row. Dexie is at **version 5**; v3, v4 and v5 exist only to run
dedupe/ownership `.upgrade()` sweeps over the same stores.

Reads revalidate in the background and bump the `dataVersion` store only when a merge actually
changed something. Components re-read on it:
`$: if ($dataVersion !== seen) { seen = $dataVersion; reload(); }`.

## Gotchas

- **The app has no TCP listener in production.** It serves on a Unix socket
  (`APP_SOCKET`, `/run/askesis/app.sock` on the `./data/run` mount shared with the
  Tailscale sidecar), and `tailscale/serve.json` dials `unix:` that path. Those two
  are **one setting in two files** — change either alone and every request 502s.
  This is not cosmetic: in userspace mode tailscaled forwards every inbound tailnet
  port to `127.0.0.1` unchanged, so no bind address can close a port (v1.2.5 tried
  and `:8000` kept answering). Only the absence of a listener closes it. The socket
  path also silently changes two things — uvicorn reports `client` as `None`, which
  is why `--forwarded-allow-ips` must be `'*'` there, and Serve rewrites `Host` to
  `localhost` (the real value stays in `X-Forwarded-Host`).
- **Photos live on the server's disk**, under `UPLOADS_DIR` (`./data/uploads` bind-mounted
  into the container). The DB stores a path relative to that dir, so the mount is as much
  part of the data as the database is — back both up. The service worker caches
  `/api/photos/file/*` for 90 days.
- **The Google columns are still in the database** (`users.google_refresh_token`,
  `users.picture`, five Drive/Sheets columns on `user_settings`, `drive_file_id` on
  `progress_photos` and `meals`) even though no model maps them. They are the last row→file
  mapping into the operator's Drive export and get dropped in a later, separate migration.
  SQLAlchemy ignores unmapped columns, so nothing reads them today.
- `analysis/` is a separate `pip install -e .` package for offline notebook analysis of an
  exported `.db` file. It is not part of the app or CI.
- Adding a router means touching both `app/routers/` and the `include_router` block in
  `app/main.py`.
