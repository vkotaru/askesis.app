# Changelog

All notable changes to Askesis are recorded here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Each released entry records the **Alembic head** it shipped with. `deploy.sh` runs
`alembic upgrade head` on every start, so rolling the container back to an older tag
does not roll the database back — that head is what you would need to
`alembic downgrade` to. See `RELEASING.md`.

`VERSION` at the repo root is the single source of truth for the version number;
`./scripts/release.sh X.Y.Z` is what moves it.

## [Unreleased]

## [2.27.1] - 2026-12-02

Alembic head: `add_challenges`

### Fixed

- **Challenge: logging a day in several goes keeps one session.** Each Log
  used to save a new "Day N" workout, so three batches showed as three
  sessions in Activities. A Log now adds its sets to that day's session (same
  movement, same exercise; notes appended), and opening the challenge page
  folds days already split that way. Sessions logged from the workout screen
  or the connector are left alone. Offline logs still queue and are folded in
  once back online.

## [2.27.0] - 2026-12-02

Alembic head: `add_challenges`

### Added

- Challenge: edit or delete a saved note. Tap the pencil next to it, under today's movements or in any past day on your board. Editing needs a connection, and if the note was changed somewhere else since you opened it, the edit is refused rather than overwriting that change. Deleting the only note of a notes-only entry removes that entry.

## [2.26.7] - 2026-12-02

Alembic head: `add_challenges`

### Fixed

- Challenge: a note added to a movement after its sets were logged now stays with that movement, on the page and in what the connector reads back. Before, it showed under "How did today go?".
- Challenge: sets are logged against the day the page shows, not the phone's clock.

## [2.26.6] - 2026-12-02

Alembic head: `add_challenges`

### Fixed

- iPhone: tapping into a field (such as a challenge note) no longer zooms the page in. Pinch-zoom still works.

## [2.26.5] - 2026-12-02

Alembic head: `add_challenges`

### Fixed

- Phones: the page no longer zooms in when you tap a button twice quickly (e.g. +1 on the challenge page) or tap into a note box, which left it sliding past the screen edges. Pinch-zoom still works.
- Challenge: a movement's "0 / 32" total stays on one line beside long names, and each movement's card is a little tighter.

## [2.26.4] - 2026-12-02

Alembic head: `add_challenges`

### Changed

- A more compact look throughout: text, spacing and controls are about 6% smaller (root size 15px), so more fits on a phone screen. The text-size setting scales on top of it. Text fields stay at 16px on touch screens so iPhone doesn't zoom in when you tap one.

## [2.26.3] - 2026-12-02

Alembic head: `add_challenges`

### Added

- Challenge: add a note to any movement ("lower back tight on set 2") and to the day as a whole. Notes are sent with Log (or on their own with "Save note"), kept on the phone until then, and shown on the day's board. The connector's `get_challenge` now returns each day's `session_notes`, so Claude can read them before suggesting changes to the coming days.

## [2.26.2] - 2026-12-02

Alembic head: `add_challenges`

### Added

- Challenge: type a whole set into the box under each movement (15 reps is one set, not a 10 and a 5). For holds the box takes seconds.
- Challenge: tap a movement's name to see how to do it, using the form notes, muscle group and video link from the exercise library.

## [2.26.1] - 2026-12-02

Alembic head: `add_challenges`

### Fixed

- Challenge: sets you've tapped but not yet logged are kept on the phone, so a reload, a closed tab or an app update no longer loses them. The update prompt also waits while sets are queued, as it already does during a workout.

## [2.26.0] - 2026-12-02

Alembic head: `add_challenges`

### Changed

- On phones, navigation is a bottom tab bar (Home · Challenge · Log · Activities · More; Routines replaces Activities in strength mode) instead of the left icon rail, so pages get the full screen width. Nutrition and Trends are under More. The watch sync button moved to the top bar.

### Fixed

- Challenge: the "Everyone's done today" banner no longer shows on a day everyone rested.

## [2.25.2] - 2026-11-29

Alembic head: `add_challenges`

### Added

- Challenge page: a **Together** card when someone shares their activities with you. Each day is a yin-yang, your half orange and theirs green, filled by how that day went; dots appear when you both finished. Days are matched by date, so plans that started on different days still line up. Tap a day to see both of you side by side, with a streak of days you both did the work.

## [2.25.1] - 2026-11-29

Alembic head: `add_challenges`

### Fixed

- **Challenge page: progress moves as you tap.** Queued sets now fill the
  bar and the day ring before you press Log; they only showed after saving.
- **Challenge page in dark mode.** Partial days, the streak pill, set chips
  and milestone badges used opacity variants of the theme colours, which the
  CSS-variable palette ignores, so partial days were pale blobs with
  unreadable numbers. Solid shades now.

## [2.25.0] - 2026-11-29

Alembic head: `add_challenges`

### Added

- **Challenges: a day-by-day program, e.g. a 30-day calisthenics challenge.**
  Each account has its own plan with its own targets, so two people can run
  "the same" challenge scaled to each of them. A new **Challenge** page
  (in the nav rail) shows today's targets with tap-to-count buttons (+1, +5,
  +10, "the rest") and a hold timer that buzzes at the target, then logs the
  queued sets as an ordinary session -- offline too. Below it, a dot grid per
  person: done, partial, missed, rest, today. Streaks skip rest days;
  milestones at 7/14/21/30 days; day-1-versus-best per movement; a banner
  when everyone has finished today. Your partner's board shows when they
  share **Activities** with you.
- **Completion is never stored.** A day is done when the sessions logged that
  date reach its targets, which are day totals (40 squats = 2x20 or 4x10). A
  movement logged with no numbers counts as done. So a session logged from
  the app, the connector or later by hand all count, and nothing can drift.
- **Connector: `get_challenge` and `save_challenge`.** Claude writes the plan
  ("make me a 30-day plan, rest every 7th day"); `get_challenge` returns
  today's targets and every day's progress. Logging is the existing
  `log_workout`.
- Challenges are included in backup/restore.

### Changed

- **`deploy.sh` now applies the connector's database grants itself**
  (`backend/scripts/mcp_db_role.sql`, with the existing password from
  `.env`), after the app has migrated. Releases that add a table the
  connector uses no longer need a hand step on the server. **This release
  needs it**: the connector's role gains SELECT/INSERT/UPDATE/DELETE on
  `challenges` and `challenge_targets` (plans, not history).

## [2.24.3] - 2026-11-19

Alembic head: `add_meal_macros`

### Added

- **A deploy-only SSH gate.** `scripts/deploy-gate.sh` is the forced command
  for a dedicated key in the server's `authorized_keys`: it accepts `deploy
  [vX.Y.Z|main]`, `status`, `logs [service] [lines]` and `health`, and refuses
  everything else, with no shell, pty or forwarding. A dev machine can deploy a
  release without a login on the box. Same pattern as the other apps on the
  server; install notes are in the script header and `SELF_HOSTING.md`.

## [2.24.2] - 2026-11-19

Alembic head: `add_meal_macros`

### Fixed

- **The stack recovers from a power cut on its own.** After the 2026-11-18
  outage every container came back and nothing worked: the app and the MCP
  connector shared their Tailscale sidecars' network namespaces, the sidecars
  restarted during boot, and both were left serving pages over the Unix socket
  with no route to the database. Every real request was a 500 for hours; the
  connector reported "Couldn't register". Each service now has its own network
  (the sockets already made the shared namespace unnecessary), and each
  process watches its own database connection and exits after six missed
  checks so Docker restarts it on a fresh namespace and pool. `/health` and
  `/healthz` answer 503 instead of 200 when the database is unreachable, the
  compose healthchecks run the same probe, and `deploy.sh` fails its smoke
  test if `/health` is not 200. `DB_WATCHDOG_INTERVAL_SECONDS` and
  `DB_WATCHDOG_MAX_FAILURES` tune it; zero disables.

## [2.24.1] - 2026-11-10

Alembic head: `add_meal_macros`

### Fixed

- **The assistant can log a lift in pounds.** `log_workout` sets and
  `log_weight` take `weight_kg` *or* `weight_lb`, whichever unit you said;
  the server converts and stores kilograms as before, and every read still
  returns kilograms. Until now the tools only named kilograms and the
  assistant refused to log "135" rather than converting it.
- **A movement no longer needs numbers.** It always was possible to log an
  exercise with no sets, or reps with a blank weight for bodyweight, but the
  tool text and the "set is empty" error said otherwise, so the assistant
  told you it was not allowed. Both now say what is accepted: leave `sets`
  out when you don't remember the numbers and the session still records what
  you did.

## [2.24.0] - 2026-11-09

Alembic head: `add_meal_macros`

### Added

- **MyFitnessPal screenshots can be logged without an AI.** `POST
  /api/ingest/mfp` takes screenshots of MyFitnessPal's Meals view, reads each
  meal's calories and macros with Tesseract and a strict pattern, and logs
  them through the same code the assistant's `log_meal` tool uses. The
  Nutrition page has an **Import MyFitnessPal** button: pick the
  screenshot(s), read the preview, confirm. Sending the same screenshot twice
  changes nothing. A meal whose line does not read cleanly is skipped and
  named, never guessed. Days whose macros were typed in as a whole are
  refused until you choose to overwrite them, so nothing is counted twice.
  An iPhone Shortcut can call the same endpoint with `MFP_INGEST_TOKEN`
  instead of a login. Tesseract is now in the app image.
- **The backend has a test suite.** `pytest` under `backend/tests/`, run in
  CI: the OCR parser against fixture screenshots and the ingest endpoint
  against SQLite.
- **MCP read tools declare themselves.** Every read-only tool now carries
  `readOnlyHint`, `idempotentHint` and `openWorldHint` (true only for
  `search_foods`, which asks USDA and Open Food Facts), so a client can batch
  or retry them without asking.

### Fixed

- **The Activities page no longer scrolls sideways on a phone.** iOS drew the
  date boxes wider than the space they were given, and Safari widened the
  whole page to fit, pushing the header and the nav rail off the left edge.
  Every date box in the app is now an ordinary field that stays inside its
  box.
- **Recent Activities fits a phone.** The table squeezed each column to one
  word and still overflowed: "Duration" was clipped, Distance and Calories
  were off-screen, and the date split from its weekday. On a narrow screen
  the name takes the room and those two columns are left to the wider view.
- **The Weight Trend chart spaces weigh-ins by date.** It had placed each
  point one step after the last, so a three-week gap and a one-day gap were
  the same width and the axis read Oct 5 · Oct 29 · Nov 3 at even intervals.
  Dates west of Greenwich also showed a day early in the labels and tooltip.
- **One target line on the Calories & Protein chart.** Calories and protein
  each had a target line and an average line on their own scale, and all four
  sat a few pixels apart near the top. Now both series are scaled so their
  target is the same height and one dashed line marks it; the averages stay
  in the text above the chart.
- **A tapped chart column no longer stays grey.** On a touch screen a tap set
  the hover shade and nothing cleared it, so a future Friday on the dashboard
  looked marked. Hover styles now apply only where there is a pointer to
  hover with.

## [2.23.0] - 2026-10-20

Alembic head: `add_meal_macros`

**After deploying, re-run `backend/scripts/mcp_db_role.sql` with your existing
`MCP_DB_PASSWORD`** (the command is in SELF_HOSTING.md). The two new tools need
new grants, and until then they fail with a generic error.

### Added

- **The assistant can log your weight.** `log_weight` sets one day's weight in
  kg, and nothing else on that day. It counts as entered by you, so a Garmin
  sync won't overwrite it.
- **The assistant can log a workout session**: a stretching routine, a gym
  session, a run, with each exercise and its sets (holds in seconds, reps,
  weight, distance). `log_workout` only *adds* sessions. It can't edit or
  delete one, and the database role enforces that. It refuses the same
  session name twice on one day unless told it really is a second session,
  and it lists any exercise that isn't in your library so it can offer to
  add it.

### Fixed

- **Editing one field in the Daily Log could erase a value saved elsewhere.**
  Each save sent the whole day as the page had loaded it. A weight logged
  from another device, or by the assistant, was set back to empty the next
  time you changed your sleep or steps. A save now writes only the field you
  edited, on every save path, including offline sync.

## [2.22.0] - 2026-10-20

Alembic head: `add_meal_macros`

### Added

- **Each meal keeps its own protein, carbs and fat.** A new connector tool,
  `log_meal`, logs one meal ("log my lunch: 650 kcal, 40 g protein"). The
  day's totals move by exactly that meal's change, so logging lunch can no
  longer erase breakfast's macros, and logging lunch again replaces it rather
  than counting it twice. The Daily Log shows each meal's macros under its
  calories; the macro boxes you type in are still the whole day's total.

### Fixed

- **Deleting a meal takes its macros back out of the day.** Both delete
  paths (online and offline sync) do it.
- **The connector's consent page now says it can write food intake and the
  food library.** Both were possible before; neither was listed.

## [2.21.0] - 2026-10-18

Alembic head: `add_mcp_refresh_reuse`

### Security

- **Only accounts you name can connect an assistant.** `MCP_ALLOWED_USERS`
  in `.env` lists them. **Empty means nobody**, so set it before deploying or
  the connector stops working at its next call.
- **Changing your password disconnects Claude and Gemini.** Before, the old
  connection refreshed itself back within the hour. This applies to the app's
  settings and to `manage_users.py set-password`, which also signed nothing
  out until now.
- **A copied refresh token is caught.** If an old one is used again, the
  connection is revoked and has to be made again, instead of the old token
  just being refused. Two refreshes racing on one token can no longer both
  succeed.

## [2.20.1] - 2026-10-18

Alembic head: `add_food_notes`

### Changed

- **The Gemini app's callbacks are built in**, like Claude's, so adding the
  connector there needs nothing in `.env`. `MCP_ALLOWED_REDIRECTS` from 2.20.0
  stays, for a hosted client that isn't built in.

## [2.20.0] - 2026-10-18

Alembic head: `add_food_notes`

### Added

- **The connector can be added to the Gemini app.** `MCP_ALLOWED_REDIRECTS` in
  `.env` lists extra OAuth callback URLs, matched exactly, so a hosted client
  other than Claude is a config change. `SELF_HOSTING.md` has the steps.

### Fixed

- `MCP_ALLOWED_ORIGINS` was documented but never passed to the MCP container,
  so setting it did nothing. It is now.

## [2.19.0] - 2026-10-18

Alembic head: `add_food_notes`

### Added

- **A routine's plan shows up in the workout.** Starting a routine now puts
  each exercise's target reps and weight in the empty set fields, and its note
  ("slow down", "60 s holds") on a "Plan:" line under the name. Until now only
  the number of sets came across, so a routine Claude built as "3 × 10 @ 20 kg"
  opened as three blank rows. Targets apply to working sets only, not warm-ups.

### Fixed

- **Ticking a set accepts the numbers it shows.** An empty field shows the
  routine's target, or last session's numbers, and a tick now logs them, so
  repeating a plan is one tap per set. Before, a tick on blank fields logged an
  empty set, which the finish screen then threw away. Anything you typed is
  kept as typed.
- **The "last" column showed the session before last.** It read the device's
  cache before the fresh history arrived and never looked again, so on the
  second run of a routine it was a workout behind.
- **Claude can see how timed, reps-only and distance movements are going.**
  `get_exercise_history` returned nothing for a plank and pointed to a tool that
  doesn't exist. It now reports, per session: the longest hold and total time,
  best and total reps, or the longest distance and totals. A bodyweight pull-up
  (reps, no weight) used to be dropped too; it now reports best and total reps.

## [2.18.0] - 2026-10-07

Alembic head: `add_food_notes`

### Added

- **Log food by describing it.** `log_day_nutrition` has a `mode="add"` that
  adds what you just ate to the meal and the day's macros in one step on the
  server, so "I also had a banana" can never overwrite what was already logged.
- **Your own food library, from Claude.** `save_food` saves a food once — a
  nutrition label read off a screenshot, or a home recipe worked out per serving
  from its ingredients (kept in a new `notes` field) — and `search_foods` looks
  it up next time, before falling back to USDA and Open Food Facts. Foods are
  shared with the household unless saved private.

### Fixed

- **USDA search results could show kilojoules as calories.** USDA lists energy
  in both units and the lookup kept whichever came last, so a whole egg read
  599 kcal per 100 g instead of 143. Affected the Nutrition page's food search
  too.
- Editing a food in the app no longer clears a recipe's ingredient notes.

### Upgrade

- One migration (`add_food_notes`), applied automatically on start.
- **Re-run `backend/scripts/mcp_db_role.sql`** with your existing
  `MCP_DB_PASSWORD`: it grants the connector INSERT/UPDATE (never DELETE) on
  `food_items`. Optionally set `USDA_API_KEY` in `.env` for the USDA half of
  the lookup; Open Food Facts needs no key.

## [2.17.0] - 2026-10-06

Alembic head: `add_exercise_tracking`

### Added

- **Log a MyFitnessPal day from a screenshot, through Claude.** Share the Diary
  or Nutrition screenshot to Claude with the Askesis connector and say "log
  this". Claude reads the meal totals and macros, shows you what it will write
  and what it replaces, and on your yes calls the new `log_day_nutrition` tool.
  It writes exactly what the Daily Log's quick entry does: one row per meal,
  updated rather than duplicated, never a zero-calorie row, nothing deleted.
  Misread values (a 21,400 kcal lunch, a future date, the wrong year) are
  refused.
- `get_profile` now returns `today`, the household's date, so "Today" on a
  screenshot resolves to the day the app files entries under.

### Upgrade

- **Re-run `backend/scripts/mcp_db_role.sql` after deploying**, with your
  existing `MCP_DB_PASSWORD` (command in `SELF_HOSTING.md`). It grants the
  connector INSERT/UPDATE, never DELETE, on `meals` and `daily_nutrition`.
  Until then the new tool fails; nothing else is affected.

### Changed

- **Garmin sync is in the side rail.** On a phone it sits directly under the
  five icons, labelled "Sync"; on a desktop it is a "Sync watch" row pinned
  below the section list, so it is visible without scrolling. It is no longer
  in the phone header.

### Fixed

- **The sync button no longer vanishes when the server can't tell whose watch
  it is.** With several accounts and `GARMIN_SYNC_USER` unset it used to hide
  itself without a word. It now stays visible, and tapping it says what to set.
  A button that can't sync explains why on tap instead of doing nothing.

## [2.16.0] - 2026-10-06

Alembic head: `add_exercise_tracking`

### Added

- **A Diagnose button on the Garmin card.** It asks the server to check each
  step on its own — the status call itself, the timezone, the nightly schedule,
  the saved session on disk (including whether it can be renewed), whose watch
  it is, the last run, and whether Garmin can be reached — and lists which pass
  and which fail, with the actual error. It works even when the card's normal
  status request is the thing that is broken.

### Fixed

- **"Can't reach the server" now only means that.** The Garmin card said it for
  every failure, including the server answering with an error, an expired
  session and an out-of-date build. It now names which one, shows the HTTP
  status, and has a Retry button.
- **A server error with a non-JSON body no longer looks like a network
  failure.** The API client let the JSON parse error escape in place of the
  HTTP status, everywhere in the app, not only on the Garmin card.

## [2.15.1] - 2026-10-06

Alembic head: `add_exercise_tracking`

### Fixed

- **The server no longer thinks it is tomorrow every evening.** The container
  runs UTC, so every afternoon or evening in the Americas the public report printed tomorrow's
  date and windowed its charts from it, and the MCP tools answered "today" and
  "this week" about a day that had not started. Server-side "today" now comes
  from `APP_TZ`, falling back to `GARMIN_SYNC_TZ` — so a server that already
  sets the Garmin zone is fixed with no config change. The MCP container is
  passed both and now ships `tzdata`.

## [2.15.0] - 2026-10-05

Alembic head: `add_exercise_tracking`

### Changed

- **The icon rail is five icons, not fourteen.** A column of identical grey
  glyphs taller than the content beside it is not navigation you can read —
  it only works while it is short enough to learn by position. It now shows
  what you open daily, with a **More** button at the bottom for everything
  else, which opens the same labelled menu the hamburger does. Nothing is gone
  and nothing moved in the menu.

  The five differ by account: Dashboard, Daily Log, Nutrition, Activities and
  Trends normally; Dashboard, Daily Log, Trends, Routines and Exercises on a
  strength-only account.

### Added

- **A Garmin sync button in the header.** Pulling from the watch was in
  Settings only, which is exactly where you are not when you notice the
  dashboard is showing yesterday's steps. It sits next to the connection dot —
  on a phone in the header, on a desktop in the sidebar — and it tells you what
  happened: "3 days filled", "Nothing new", or the actual error. It is absent
  entirely when no watch is connected to your account, rather than present and
  permanently greyed.

## [2.14.0] - 2026-09-30

Alembic head: `add_exercise_tracking`

### Added

- **A Trends page.** The dashboard answers "how is this week going"; nothing
  answered "what have the last six months looked like". Pick a metric — weight,
  sleep, steps, calories, protein, training time, distance — and a range from
  one month to everything you have.

  Past about three months it switches from a bar a day to a weekly average,
  then to monthly, because a year of daily bars is one pixel each on a phone.
  It says which it is doing. Every average is over **the days you actually
  logged**, and it tells you how many that was out of the window — "7.1 h
  average" means a different thing over 142 nights than over nine.

  It reads entirely from this device, so it works with no connection. It also
  says how far back this device goes: the app keeps the most recent 500 days
  locally, and a chart that just began somewhere would otherwise look like lost
  data.

  Your step, calorie and protein targets are drawn on as a dashed line. On a
  strength-only account the page keeps weight, sleep, steps and training time
  and drops the nutrition metrics, rather than disappearing entirely.

### Fixed

- The "hide the scrollbar" style for horizontally scrolling rows only ever
  applied inside the navigation menu, so every other use of it showed a
  scrollbar anyway.

## [2.13.0] - 2026-09-29

Alembic head: `add_exercise_tracking`

### Added

- **Any MCP client can connect, not just Claude.** Nothing in the connector was
  ever Claude-specific — it is a standard remote MCP server — but that was only
  ever true by inspection. It is now checked: a script drives the whole
  authorization flow as a generic client (a loopback callback, no audience
  parameter, a name that is not Claude) and CI runs it. Setup for Gemini CLI is
  in `SELF_HOSTING.md`, including the one thing that catches people out: state
  the scopes, or you get a read-only connection and every write fails.

  The client still has to be on your tailnet. That is the point of the design,
  not an oversight.

- `MCP_ALLOWED_ORIGINS`, for adding a browser-based client without editing code.
  Command-line clients don't need it.

### Fixed

- **An authorization code survived a failed proof.** Redeeming a code with the
  wrong proof-key failed, correctly — but left the code usable for the rest of
  its short life, so someone who had intercepted one kept their chance at it.
  The code is now spent the moment a redemption fails. Nobody's connection is
  affected: a real client's own redemption carries the right proof and never
  reaches that path.

## [2.12.0] - 2026-09-29

Alembic head: `add_exercise_tracking`

### Added

- **Finishing a workout can save it as a routine.** Naming a session on the
  finish screen named the *activity* — it went to Activities and the calendar,
  and nothing in the app had ever created a routine, which is not what a name
  box on a finish screen looks like. There is now a checkbox that does what you
  expected, and a line under the name saying where the workout is going either
  way. The routine keeps the movements and the number of sets, not the weights:
  those are the thing that is supposed to move.

- **Routines can be started from the Routines page.** It described itself as
  "saved workouts you repeat" and had no way to repeat one — you had to go back
  to the dashboard. Each routine now has a Start button, and it refuses to
  replace a session already running rather than discarding those sets.

## [2.11.0] - 2026-09-29

Alembic head: `add_exercise_tracking`

The gym logger, after actually using it in a gym.

### Added

- **A movement now knows what a set of it is.** A plank asked for kilograms and
  reps, and there was no way to tell it otherwise. Every exercise is one of
  four kinds — weight & reps, reps only, time, or distance & time — and the
  logger shows the fields that kind has and nothing else. A plank takes a
  duration ("45" or "1:30"), a treadmill run takes a distance and a time, a
  dead bug takes reps.

  The whole seeded library is set up already: the planks and stretches are
  timed, the machines take distance and time, the mobility work takes reps.
  Pull-ups, dips and push-ups stay on weight & reps, because a blank weight
  already means bodyweight and those are movements people load.

- **You can fix it from inside a workout.** Tap the sliders icon on an exercise
  and pick how it's measured. It saves for that movement everywhere, not just
  today, and nothing you have already typed is thrown away. That is deliberate:
  the place you notice a plank asking for kilograms is standing in front of it,
  not in a settings screen. The exercise library has the same control.

- **Drop sets and cool-down sets.** Set types were warm-up, working and
  failure; a drop set had to be logged as one of those and a cool-down movement
  inflated the session total. Warm-ups and cool-downs are not counted in
  volume; drop and failure sets are.

- **A one-tap way to remove a set.** There is a minus button beside "Add set".
  Any set can still be removed from its sheet — which is also now findable: the
  set number is a button, and it finally looks like one.

### Fixed

- **The app no longer slides around on a phone.** One screen's rows were wider
  than the screen, and that made the *whole page* scroll sideways — which on a
  phone drags the header and the nav rail off the edge with it, so every screen
  looked broken rather than the one that was. The set rows fit properly now,
  and no single page can do this to the rest of the app again.

- **The keyboard no longer covers the exercise search.** Typing two letters hid
  the results you were choosing from behind the keyboard.

- **A plank read as "BW" in your history.** The activity list and the activity
  editor built each set's line out of weight and reps alone, so a timed or
  distance set showed as bodyweight-and-nothing. Both now read the way the
  logger does — "45s", "3 km · 18:30" — and the editor lets you correct those
  numbers instead of only weight and reps.

- Asking the assistant how a timed movement is progressing returned an empty
  answer that read as "you have never done this". It now says why there is no
  top set to track.

## [2.10.1] - 2026-09-28

Alembic head: `seed_exercise_library`

Everything an adversarial review of the MCP write surface turned up.

### Fixed

- **An assistant writing long form notes could permanently break the Exercises
  page.** The length limits lived in the web API's request schemas, and the
  extraction that let the connector share the validation rules moved the name
  and link checks but left the length checks behind. 2,500 characters of notes
  saved fine and then made the exercise list fail on every later load — for both
  accounts, with no way to repair it from the app, because the page you would
  fix it on is the one that would not load. Every writable text field is now
  bounded in one place.

- **The connector could be granted write access from a screen that said
  read-only.** The consent page was rendered from one request and the permission
  stamped from the next, and the second could ask for more. It never mattered in
  practice — the same request has to carry your password — but the screen is the
  only place consent is expressed, so it should be impossible rather than
  impractical. The permission is now decided by the page you actually saw.

- **Clearing a routine's usual length did nothing.** Emptying the box and saving
  returned success and kept the old value.

- **Targets the settings page has always accepted started being refused** — a
  400-calorie or 50-step goal. The new bounds were written to reject nonsense
  and were also rejecting unusual-but-real values.

- `set_targets` could clear parts of the weekly plan it says it does not touch,
  and setting and clearing the same field in one call silently discarded the
  value. Malformed input to `save_routine` produced an unexplained failure
  rather than a message saying what was wrong.

### Changed

- **The database grant script now actually fails when the grants are wrong.**
  Its checks printed the answer and exited successfully either way, so an
  operator running it would see the wrong result and no error.

- **The permission check that separates a read-only connection from a writing
  one is now covered by the test script.** It previously lived in a module
  nothing in the repo could load, so it was verified by reading it.

## [2.10.0] - 2026-09-28

Alembic head: `seed_exercise_library`

### Added

- **Claude can now plan for you, not just read.** The MCP connector gains six
  write tools: add and edit exercises in the shared library (including video
  links and form notes), archive ones you no longer use, create and edit
  routines, set the daily step/calorie/protein targets, and set the weekly
  run/bike/discipline plan.

  The line it will not cross is **plans, not history**. Nothing it can call
  writes a logged workout, daily log, meal or measurement — that boundary is
  enforced twice over, by which functions the shared service layer exposes and
  by the database grants, which still deny write on every table that records
  what actually happened.

  **Writing needs its own permission.** The connector must be reconnected once,
  and the consent screen now lists exactly what can be changed rather than
  promising read-only. A token issued before this change physically cannot
  write, and refreshing one cannot widen it.

### Changed

- **The exercise library, routines and targets moved to one shared module**
  (`app/planning.py`) that both the web app and the connector call. The rules —
  what a valid link is, what counts as a duplicate, what clearing a target means
  — now exist once rather than once per caller.

### Fixed

Three defects the extraction surfaced, all of which affected the web app too:

- **A video link starting `HTTPS://` was rejected**, with a message saying it
  had to start with `https://`. The check was case-sensitive.
- **A routine could be saved pointing at an exercise that does not exist**, or
  at the other account's private entry. The activity path validated this; the
  routine path passed the value straight to the database.
- **A routine movement could be named entirely of spaces.**
- **A calorie, protein or step target could be set to anything at all** —
  negative, or a billion. None of the six target fields had any bounds.

## [2.9.0] - 2026-09-27

Alembic head: `seed_exercise_library`

### Added

- **The exercise library comes with 97 exercises.** It used to start empty, so
  the first session meant typing every movement's name before logging a single
  set — the wrong first five minutes for an app whose argument is that it beats
  a notes app. Covers the standard lifts and machines across chest, back,
  shoulders, legs, arms and core, plus cardio, **warm-up and mobility work**
  (bike, band pull-aparts, leg swings) and **cool-down stretches** (foam
  rolling, couch stretch, pigeon pose).

  Warm-up appears in two senses on purpose, and they are different things: a
  warm-up *set* of a working lift is the `W` toggle on a set row; a warm-up
  *exercise* is ten minutes on the bike, and is its own entry.

  Shared with the whole install, like the rest of the library. Anything you had
  already added is kept — matching is case-insensitive, so an existing "bench
  press" is not joined by a second "Bench Press".

## [2.8.0] - 2026-09-27

Alembic head: `add_app_mode`

### Added

- **A live workout screen.** Strength mode is no longer the same app with things
  hidden. From the dashboard: **Start workout**, or tap a routine to start from
  it. The session runs with a timer, you log each set as you finish it, and at
  the end it becomes one activity. Two taps from opening the app to a running
  session; one tap per set when you are repeating last week's numbers.

  - **Last session's numbers are a column**, not a placeholder that vanishes the
    moment you type. Matched by set type and its position within that type, so a
    warm-up is never offered as a working weight.
  - **A rest timer** starts when you tick a set, with −15/+15 and skip. It docks
    above the content rather than covering it, because you correct the set you
    just logged while it runs. When it has already run out it says how long ago,
    rather than counting up from zero.
  - **A set is "planned" until you tick it.** Numbers can be prefilled from last
    time because the tick is the moment you confirm them; nothing reaches your
    history that you did not claim.
  - **It survives.** The session is written to the device on every change and
    flushed when the screen locks, so locking your phone, switching apps or
    reloading does not lose it. Timers derive from the start instant rather than
    counting seconds, so a backgrounded tab comes back with the right time.
  - **It works with no signal.** Your routines, the exercise library and each
    movement's last session are cached to the device, and the history for a whole
    workout is fetched the moment you start — while you still have signal.
  - Leaving the screen minimises rather than closes; a bar across the top of
    every page shows the session is still running.
  - Signing out with a workout open now warns you, naming how many sets would be
    lost. The update prompt waits until the workout is finished.

### Fixed

- **"What did I lift last time" did not work in a gym.** It went straight to the
  network with no cache, so the one feature that makes this faster than a notes
  app was blank in exactly the place it was written for.

## [2.7.0] - 2026-09-27

Alembic head: `add_app_mode`

Everything an adversarial review of this release series turned up, cleared.

### Fixed

- **Restoring a backup onto a different install could attach your data to the
  wrong records.** Backups preserve ids, so a record whose id already existed
  was skipped — and its children were then checked against whatever *local*
  record held that id. A 150 kg squat set ended up inside an easy run on the
  wrong date, reported as success. Child rows now attach only to records the
  same restore actually inserted; anything left out is counted and explained in
  the result. Restoring onto a fresh install is unaffected, and re-running a
  restore is still a no-op.

- **A corrupt or hostile backup could permanently break your daily log.** The
  restore checked dates, booleans and enums but let any number or string
  through, so `{"steps": "lots"}` stored happily and then failed validation on
  every read — `GET /api/daily-log/` returned 500 for good, and the row could
  not be deleted because the list would not load. Numbers, text and text length
  are now checked, as is `app_mode`, which the file could previously set to
  anything.

- **A change queued offline could overwrite newer server data.** The
  create-that-becomes-an-update path skipped the server-wins timestamp check
  that the update path makes.

- **The Garmin step report mis-read genuine zero-step days** as "MISSING — never
  imported", and `--repair` offered to fill days Garmin has nothing for. It
  compared raw Garmin values against normalised stored ones; it now normalises
  both through the importer's own function. `--offline --repair` also no longer
  suppresses its own safety warning — that was the run with the least
  information behind it.

- **The weight/sleep/steps tile showed yesterday's date** anywhere west of
  Greenwich. `new Date('2026-09-26')` parses as UTC midnight and was formatted
  with local getters.

- **The sleep chart's ranges were one night short** — "1W" showed six. The
  cutoff carried the current time of day while each night parses to midnight.

- Two more unkeyed loops in the five-week calendar, the same pattern that put
  the Shared icon on Daily Log; and its "days trained" count could exceed its
  own total when an activity was logged for a future date.

- The strength-mode part list named six keys that nothing consulted, so its
  "hidden until someone decides it belongs" guarantee did not hold. Every card
  it names now consults it, and an unknown key warns in development.

- Removed a sleep-target line that was wired up but never passed a value.

## [2.6.4] - 2026-09-27

Alembic head: `add_app_mode`

### Fixed

- **Clearing your weight, water, notes or feelings did nothing.** The form sent
  `undefined` for an emptied field, which `JSON.stringify` drops — so the server
  could not tell "I cleared this" from "this request isn't about that field",
  and the old value came back on the next sync. Steps, sleep and caffeine were
  always fine; these four were not. Found by the review, and it quietly
  contradicted the promise made one release earlier that a field you clear on
  purpose stays clear.

## [2.6.3] - 2026-09-27

Alembic head: `add_app_mode`

### Fixed

- **Garmin step counts could still freeze, and this time the cause is closed
  rather than narrowed.** The previous fix marked a field as hand-entered when
  its value differed from the server's — but a tab left open across a Garmin
  correction sends the *old* value, which differs in exactly the same way. Same
  symptom as before: a partial early-morning count stuck permanently, with
  re-syncing unable to shift it.

  Authorship cannot be inferred from the data, so the app no longer tries. The
  page already knew which field you edited; it now says so, and nothing else in
  the request can be claimed. A field an importer owns that you did not edit is
  left exactly as the importer left it.

  A number you type by hand still beats the importer, and a field you clear on
  purpose still stays clear — both are checked by
  `backend/scripts/check_steps_paths.py`, which now exercises all thirteen write
  paths in one run rather than the single path each previous fix verified.

- **Clearing your last "feeling" no longer fails.** An empty list reached SQLite
  unjoined and raised; the offline path had always handled it correctly and the
  REST path had not.

## [2.6.2] - 2026-09-27

Alembic head: `add_app_mode`

### Changed

- **Switching app mode is blocked while offline** rather than applying and then
  being quietly undone. Settings live outside the offline mutation queue, so a
  change made with no connection looks right and is then overwritten by the next
  successful load — and for this setting that means the whole app changing back
  with no explanation. The unselected option is disabled with a line saying why;
  the selected one stays clickable, because disabling both would look like the
  setting itself had failed.

## [2.6.1] - 2026-09-27

Alembic head: `add_app_mode`

### Fixed

- **Switching modes can't lock you out.** Settings is reachable in every mode
  regardless of what that mode's route list says, and the mode picker is never
  hidden by the mode it sets. Both were already true by hand; they are now true
  by construction, because a mode that hid Settings would be a one-way door with
  no way back short of editing the database.

- **A settings change that fails to save now says so.** Settings are not in the
  offline mutation queue, so a write made with no connection applies locally and
  is then silently reverted by the next successful load. Tolerable for a font
  size, confusing for the app mode — the whole app changes and then changes back
  with no explanation. It now raises the same toast the sync errors use.

## [2.6.0] - 2026-09-27

Alembic head: `add_app_mode`

### Added

- **Each account chooses what the app is.** At the top of Settings: *Everything*
  (as before) or *Strength only* — a gym logger with workouts, routines, the
  exercise library and body weight, and nothing else. Two people share this
  install and use it for different things; rather than build a second app, an
  account picks a mode and the shell shows only what that mode is about.

  Body weight stays in strength mode because it is standard in lifting apps and
  it is what the weight trend feeds on — and Garmin fills the sleep and step
  fields on the same row without anyone typing. Measurements, progress photos
  and the calendar are hidden; the dashboard's five-week grid already answers
  what the calendar did.

  Nothing is deleted or stopped. A hidden section's rows stay in the database,
  keep syncing, and reappear untouched when the mode changes back. The setting
  is per account, so one person switching does not affect the other.

### Fixed

- **Sidebar icons could belong to the wrong item.** An unkeyed `{#each}` updates
  by index and `<svelte:component>` then keeps the instance it already had, so
  filtering the nav relabelled the rows while leaving the previous icons in
  place — "Daily Log" rendered with the Shared icon. Keyed by route now.

## [2.5.0] - 2026-09-27

Alembic head: `add_step_target`

### Added

- **A daily step target.** Set it under Settings → Daily Targets and it is drawn
  on the steps chart as a solid red line, against the average's dashed green —
  one is where you mean to get to, the other is where you have been. Clear the
  field to remove the line.

- **The dashboard's last card is now a calendar of the last five weeks**, with
  the icons for what you did under each date, replacing the eight-week distance
  bar chart. The chart answered a question the Weekly Targets tile above already
  answers better — against a target rather than in the abstract — while nothing
  showed the *shape* of a month: which days you trained, where the rest days
  fell, how long a gap ran. Rolling rather than calendar-month, so the current
  week is always complete; tapping a day opens the same detail dialog as the
  other charts.

### Changed

- **The sleep trend is bars per night with the 7-night average over them**, not
  one line through both. A night's sleep is a measured quantity and a bar is how
  quantities compare; the average is a trend and a line is how a trend reads.
  The bars are zero-based, so a bar's height means the hours in it.

- **Tighter dashboard spacing.** One 16px rhythm between every row and column,
  down from 24–32px, which was costing most of a phone screen to whitespace.

- The sleep chart's y-axis lands on whole hours. Five evenly-spaced ticks across
  0–10 fall on 2.5s, which printed as "0 3 5 8 10".

- Every target is now clearable, not just the weekly training ones. `calorie_target`
  and `protein_target` were guarded in a way that made them permanent once set —
  the same trap the daily log's blank-a-field bug fell into.

### Fixed

- **`./db.sh new` was generating a migration that dropped every table.**
  `migrations/env.py` imported `Base` but never `app.models`, so the metadata
  Alembic compared the database against was empty and autogenerate concluded the
  whole schema had been removed. Nothing was ever applied — every migration in
  this repo happens to be hand-written — and CI could not have caught it, because
  dropping everything and recreating it round-trips cleanly on a fresh database.

## [2.4.2] - 2026-09-27

Alembic head: `add_routine_exercises`

### Fixed

- **`--repair` now fixes every locked day, not just the visibly wrong one.**
  A real run found four days carrying a false "hand-entered" claim on their
  step count and the repair offered to fix one. The two it missed:

  - a **blank** that the importer can never fill. It renders as an ordinary
    missing day, so nothing on screen suggests it is locked rather than simply
    absent.
  - a value that **already matches** Garmin exactly. Harmless today, but the
    claim is false, so the next revision of that figure is refused too. Nobody
    types a number that lands exactly on the watch's, so an exact match is
    evidence the value came from the importer and was mislabelled.

  The dry run now says which of the three shapes each day is and what repairing
  it will do — "will be filled from Garmin" and "relabelled, value unchanged"
  deserve different consent. A blank is also what a day you deliberately cleared
  looks like, so that case prints a warning naming the dates.

- `--offline` no longer guesses at the reason: with no Garmin session there is
  nothing to compare against, so it reports the shape as unchecked rather than
  claiming the stored value is already correct.

## [2.4.1] - 2026-09-26

Alembic head: `add_routine_exercises`

### Fixed

- **Garmin step counts could freeze at a partial number and never correct.** If
  the scheduled sync ran early — writing, say, 43 steps for a day barely started
  — and you then logged anything else for that day, that edit silently claimed
  the step count as hand-entered. The importer honours a person's entry by never
  overwriting it, so the partial number stuck for good and re-syncing could not
  shift it.

  The cause: clients push whole rows rather than diffs, so a request sent to
  record a weight also carries that day's steps exactly as the client received
  them. Every field in the payload was being marked as hand-entered. Now only
  fields whose value actually changed are. Clearing a field still counts as an
  edit, so a blank you set deliberately is still protected from the importer.

### Added

- **`scripts/garmin_steps_report.py`** — shows Garmin's ranged call, Garmin's
  per-day call, the stored value and who owns it, side by side for each day, so
  a disagreement between the four is visible rather than inferred. `--repair`
  hands a wrongly claimed day back to the importer (dry run by default);
  `--offline` reports on the database alone, without a Garmin session.

## [2.4.0] - 2026-09-25

Alembic head: `add_routine_exercises`

### Changed

- **The dashboard's top row is three cards, not four.** Water is gone — it was
  never logged, and a permanently empty card was taking the space that lets
  weight, sleep and steps sit on one line. Tapping any of the three now scrolls
  to that metric's chart and highlights it briefly: the snapshot says where you
  are, the chart says which way you are going.

- **The week summary shows averages only.** Total calories sat in the first slot
  beside three macro *averages*, so the four numbers were different kinds of
  thing and the row could not be read across. All four are now the average per
  day logged, and the heading says how many of the seven days that was.

### Added

- **A sleep trend chart**, alongside the weight one: per night, with a 7-night
  rolling average and the same range selector. Nights with no figure are gaps,
  not zeros — an unworn watch should not read as insomnia.

### Fixed

- **The Calories & Protein average was still dividing by seven.** The dashboard
  heading was corrected in 2.2.2 but the chart's own label was not, so a week
  with four logged days reported 1,261 cal/day instead of 2,208. It now divides
  by the days that have a figure and says how many those were.

- **Bars in the Calories & Protein chart sat out of line with each other.** The
  burn figure under a day's label only rendered on days with recorded activity,
  and the row is bottom-aligned — so every day *without* one started its bars a
  line lower. The slot is now always present.

- **The dashed target and average lines were a few pixels off the bars** they
  exist to be compared against, on both the Calories & Protein and the Steps
  chart. Each was positioned with a hardcoded offset that no longer matched what
  sits under the bars.

- The dev server's API proxy target can be overridden with `API_PROXY_TARGET`,
  for a machine where something else already holds `:8000`.

## [2.3.1] - 2026-09-25

Alembic head: `add_routine_exercises`

### Fixed

Everything here was found by an adversarial review of 2.3.0 before it was
deployed, so none of it ever reached the server. **Do not deploy 2.3.0.**

- **Restoring a backup no longer fails.** The strength tables added the first
  child-of-a-child to the backup format (`exercise_sets` → `exercises` →
  `activities`), which hit a guard that raised an error the handler did not
  catch: an Internal Server Error, half the data already written, and no set
  rows — every time, permanently.

- **The shared exercise library travels with your backup.** It was exported as
  zero rows, because every entry belongs to the household rather than to an
  account. Restoring onto a fresh install would have rebuilt your whole training
  history with every exercise unlinked from the library.

- **A migration that would have crash-looped the server on PostgreSQL.** The
  backfill read back inserted ids with `lastrowid`, which psycopg2 answers with
  `0` rather than nothing — the next statement would have died on a foreign key
  violation, taking the container's startup with it. SQLite hides this, which is
  why it survived testing.

- **Logged sets were invisible.** The activity list still rendered the old
  four-column summary, so every set, RPE and note recorded by the new logger
  showed as blank. Sets now render individually, coloured by kind.

- **Editing a session no longer deletes its sets.** An edit that says nothing
  about exercises — renaming a workout, a mutation queued by a client from
  before this release, anything at all on a cardio activity — left them alone,
  but an empty list was indistinguishable from silence and cleared them. The two
  are now different instructions on all three write paths.

- **Weights are logged in your own unit.** The logger read and wrote kilograms
  whatever the setting said, so logging in pounds would have rewritten your
  training history by a factor of 2.2 — and looked correct on the screen that
  entered it.

- **"Same as last time" no longer offers a warm-up.** Last session's numbers were
  matched by position, so if you had opened with a warm-up, set one of today's
  working block suggested that lighter weight — and one tap accepted it, which is
  then what the session after that suggested.

- **A malformed sync push can no longer break the activity list.** Values pushed
  from a buggy client were stored unchecked and then rejected on the way back
  out, which made `GET /api/activities` fail for good: the activity could not be
  deleted, because it could not be loaded.

- Duplicate exercise names are caught regardless of case, on rename as well as
  creation; a blank name is refused; `%` and `_` in a search are searched for
  rather than treated as wildcards; an exercise can no longer point at a
  catalogue entry that does not exist or belongs to someone else; and the
  MCP server's shared-table helper takes an allow-list instead of guessing from
  a table's shape — it would have accepted `Activity`, and served every
  account's sessions.

### Added

- **An Exercises page.** The shared library is now manageable: search it, give a
  movement a video link and form notes, and archive one you no longer use.
  Archive rather than delete, because sessions — including the other person's —
  reference it. Until now the video link and form notes could not be set at all.

## [2.3.0] - 2026-09-25

Alembic head: `add_routine_exercises`

### Added

- **Routines.** Save a workout you repeat, with target sets, reps and weight per
  movement, then start a session from it. Starting copies the movements and
  leaves the numbers blank — a target is what you intended, and recording it as
  what you did would make "did I hit my target" compare a number with itself.
  Routines are per-account; the exercise library they draw on is shared.

- **Claude can see your strength training.** `get_activity` now returns real per-set
  data, and a new `get_exercise_history` reports how one movement has progressed —
  heaviest working set, volume and an estimated one-rep max per session. Warm-ups
  are excluded. The movement is matched against the shared library while every
  session read stays scoped to your own account.

### Fixed

- **Strength sessions work offline.** Sets travel nested inside the activity, and
  the exercise library syncs to the device so the picker works without signal.
  Two long-standing sync bugs fixed on the way: shared library rows were filtered
  out of the changes feed entirely (they have no owner to match), and clearing
  every exercise from an activity offline silently did nothing while the same
  edit online cleared them.


### Added

- **Log a strength session properly.** Picking an exercise from the shared library
  gives a real set table — weight, reps, warm-up/working/failure, and RPE — with
  per-exercise notes for the session and a link to the movement's video. Adding a
  set repeats the one above it, and an exercise missing from the library can be
  added without leaving the form.

  Each field shows what you did for that movement **last time** as its
  placeholder, and tapping an empty field accepts that number. Prefilling outright
  would record sets you never performed; leaving it blank would mean retyping a
  workout to repeat it. Volume and set counts exclude warm-ups.

- **Strength training groundwork (no UI yet).** A shared exercise catalogue and
  real per-set logging, replacing a shape that could only record `sets=4`,
  `reps="10,10,8,8"` and one weight for a whole movement — so 3×5@100 then
  1×3@110 had no representation at all.

  The catalogue is **shared across the install**, following `food_items`: a NULL
  `user_id` means the entry belongs to the household, so an exercise one person
  adds is immediately usable by the other, with its video link and form notes
  entered once. Training history stays private to each account.

  Existing rows are migrated rather than discarded: `"10,10,8,8"` becomes four
  set rows at the recorded weight, and rep values that are not counts (the
  seeder writes `"60s"` for planks) are preserved in the exercise note instead of
  being dropped. Reversible, though lossy in that direction by nature.

## [2.2.3] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **The weekly calorie average divided by seven no matter how many days were
  logged.** Two days totalling 4,419 calories reported as 631/day. It now averages
  over the days that actually have a figure — matching the protein, carbs and fat
  averages beside it, which already did — and the heading says how many days it
  covers when that is fewer than a full week.

### Changed

- **Reclaimed width the mobile rail had taken.** The rail is 48px instead of 56px,
  the page gutter 12px instead of 16px on phones, and dashboard cards use tighter
  padding below `md`. Content inside a card on a 390px screen goes from 254px back
  to 286px. The snapshot tiles also stop breaking between a value and its unit, so
  "2761 ml" no longer wraps onto two lines.

## [2.2.2] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **A day missing from the Garmin steps response was missed forever.** Steps for
  the whole sync window arrive in one ranged request. If that response omitted a
  day, the day was skipped — and because every later sync issued the same ranged
  request, it was skipped again every time. The overlapping window exists so a
  missed run gets repaired by the next one, and this was the one gap it could not
  close: re-syncing filled today and left yesterday permanently blank.

  A day absent from the ranged response now gets its own single-day request. Days
  repaired that way are listed in the sync summary rather than fixed silently, so
  a pattern of them is visible instead of folklore.

## [2.2.1] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **Today's step count is no longer withheld.** The Garmin importer deliberately
  skipped cumulative totals — steps and water — for a day still in progress, on
  the grounds that a partial figure is meaningless until the day ends. In practice
  that meant the dashboard showed no walking for today while today's *rides* did
  appear, which looks like a failed import rather than an intentional gap.

  The suppression bought nothing: a field the importer owns is refreshed on every
  later run and the sync window re-reads the last few days, so a partial count is
  corrected as the day fills in and settles once it is over. The protections that
  matter are unaffected — a value you entered by hand is still never overwritten,
  and a field you deliberately cleared stays cleared.

## [2.2.0] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Changed

- **The Daily Log page is now built around the two things still entered by hand.**
  Garmin supplies steps, sleep and activities; the scale and the food tracker do
  not sync, so weight and calories are the actual daily task. The page opens with
  a single card: weight, four meal calorie boxes with a running total, and
  protein/carbs/fat. Sleep, steps, water, caffeine, ate-out, feelings and notes
  are unchanged but collapsed under "More" — nothing was removed.

  This needed no migration. A meal row carrying a label and a calorie count with
  no itemised foods is already valid, and both the nutrition tab and the dashboard
  simply sum `calories`. Where a label has several rows — because it *was*
  itemised — the box shows the sum, becomes read-only, and links to Nutrition
  rather than guessing which row a typed number belongs to.


### Changed

- **The mobile bottom navigation is now a left icon rail.** The bar carried eleven
  destinations in a strip that fits about five, so reaching the rest meant
  scrolling a nav that gave no indication it scrolled — and it consumed the bottom
  of every screen, on the axis where phones have least room. The rail mirrors the
  desktop sidebar, so the app is laid out the same way at both sizes, and keeps
  navigation to a single tap. The existing slide-out menu still provides the full
  labelled list.

### Added

- **Cycling now shows as equivalent steps**, stacked on the walked figure in the
  Steps card in a second colour. The conversion is energy-based rather than a flat
  per-minute rate: cycling to work is 6.8 METs against walking's 3.5 (2011
  Compendium of Physical Activities), so a ride is converted to kilocalories and
  then to the number of walking steps costing the same. A measured calorie figure
  from Garmin is preferred, then a MET derived from average speed, then the commute
  default. A 30-minute commute comes out at roughly 6,400 equivalent steps; a flat
  "150 steps per minute" rule would have said 4,500.

## [2.1.2] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **The MCP service started with no database password and failed only on use.**
  `docker-compose.yml` has to interpolate `MCP_DB_PASSWORD` with a default rather
  than a requirement — compose resolves the whole file before running anything, so
  a required value on an unused service would break `docker compose up` for the
  *app*. The cost was that an unset or misnamed variable produced a valid DSN with
  an empty password: the container came up, `/healthz` reported `ok` because it
  issues no queries, and every real request returned 500. `mcp_server/config.py`
  now refuses to start without one, as every other setting there already does.

  It also refuses a `DATABASE_URL` naming the app's `askesis` role. Reusing the
  app's connection string is the intuitive response to a database auth error, and
  it would silently discard the least-privilege role that is the only thing
  stopping a compromised connector from rewriting `users.password_hash`.

- **The two OAuth discovery documents disagreed about the issuer.** The SDK builds
  `authorization_servers` from a pydantic `AnyHttpUrl`, which appends a trailing
  slash to a bare origin, so the protected-resource document advertised
  `https://host/` while the authorization-server document reported `issuer` as
  `https://host`. A client that validates those match rejects the server, and one
  that builds the metadata URL by concatenation requests
  `https://host//.well-known/oauth-authorization-server` — a 404. Both failures
  surface only as a generic connection error. Askesis now serves its own
  RFC 9728 document ahead of the SDK's, so both come from one place.


### Fixed

- **The MCP service started successfully with no database password and failed only
  on use.** `docker-compose.yml` must interpolate `MCP_DB_PASSWORD` with a default
  rather than a requirement — compose resolves the entire file before running
  anything, so a required value on an unused service would break `docker compose up`
  for the *app*. The consequence was that an unset password produced a valid DSN
  with an empty one: the container came up, `/healthz` reported `ok` because it
  issues no queries, and every real request returned 500 (`fe_sendauth: no password
  supplied`). `mcp_server/config.py` now refuses to start without one, matching how
  every other setting there behaves.

  It also refuses a `DATABASE_URL` naming the app's `askesis` role — the intuitive
  response to a database auth error is to reuse the app's connection string, which
  would silently discard the least-privilege role that is the only thing preventing
  a compromised connector from rewriting `users.password_hash`.

## [2.1.1] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **The MCP connector answered every request with `Invalid host header`.** Tailscale
  Serve replaces the `Host` header with the proxy target's host when the backend is
  a unix socket, so the hostname allowlists in `TrustedHostMiddleware` and the SDK's
  `TransportSecuritySettings` only ever saw `localhost` and rejected everything.

  `localhost` is now accepted — but that alone would have removed the DNS-rebinding
  protection rather than fixed it, since those allowlists can no longer see a real
  hostname at all. The check moved to a new `ForwardedHostMiddleware`, which
  validates `X-Forwarded-Host`: Serve sets that to the true incoming hostname and
  overwrites rather than appends, so a client cannot forge one. Requests with no
  forwarded header (the TCP fallback, the test client) still pass — neither is
  reachable from the internet.

## [2.1.0] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **Docker builds now name their stage explicitly.** Adding the `mcp` stage made
  it the last one in the `Dockerfile`, and an untargeted `docker build` builds the
  last stage — so `docker compose build` would have given the **app** container
  the MCP image (no routers, no SPA, no `app.main`). `docker-compose.yml` pins
  `target: app` and `release.sh` passes `--target app`; it also now builds the
  `mcp` stage, whose own assertions make the dependency split a release gate.
- **`deploy.sh`'s smoke test cried wolf on the first v2.0.0 deploy.** A trailing
  slash in `PUBLIC_URL` made the probe request `//api/version`, which the SPA
  catch-all answers with `200` and `index.html` rather than a 404 — so the commit
  check found nothing and reported the app as down while it was serving perfectly.
  Trailing slashes are now stripped, and "answered with the wrong commit" is
  reported differently from "never answered". A safety net that fires falsely is
  one you learn to ignore.
- **The failure message could suggest rolling back to the version that just
  failed**, when the checkout was already sitting on the tag being deployed. It
  now names the highest release tag that isn't the one being deployed.
- **`deploy.sh` now fetches tags with `--force`.** A rewritten tag — from the
  history purge, or a re-cut release — otherwise aborts the whole deploy with
  `would clobber existing tag` before anything else runs.

### Added

- **MCP connector for Claude Cowork — the container, not yet exposed.** A second
  service (`mcp`) with its own Tailscale sidecar, its own tailnet hostname and its
  own Funnel; the app stays tailnet-only and is never Funnel'd. Off unless
  `COMPOSE_PROFILES=mcp` is set, so existing deploys are unaffected.

  It is built as defence in depth rather than one lock, on the rule that *a fully
  compromised MCP container must not be able to touch the app*: its own image with
  no FastAPI and only the six `app/` modules it imports (the routers and `/auth/*`
  do not exist there); no `env_file`, so it never receives `SECRET_KEY`,
  `TS_AUTHKEY`, `GEMINI_API_KEY` or `GARMIN_PASSWORD`; its own Postgres role that
  can read the health tables, write only its three `mcp_*` tables, and **not write
  to `users` at all**; and a Docker network split where `db` is the only thing
  spanning the app side and the internet-facing side.

  Enabling it needs a tailnet ACL, a second tagged auth key and the database role
  — see `SELF_HOSTING.md` ("MCP connector"). `backend/scripts/mcp_db_role.sql`
  creates and self-verifies the role.

## [2.0.0] - 2026-09-24

Alembic head: `add_mcp_oauth_tables`

**The app no longer listens on a TCP port.** It serves on a Unix domain socket and
the Tailscale sidecar dials that socket instead of `127.0.0.1:8000`. That is a
change to the deployment's shape rather than to any feature, which is why this is a
major version: the container, the sidecar and `tailscale/serve.json` now have to
agree, and a sidecar or compose file from before this release will not work with an
image from after it (or vice versa). `deploy.sh` moves all three together, so a
normal tag deploy is still one command.

**Upgrading:** add `PUBLIC_URL=https://askesis.<your-tailnet>.ts.net` to `.env`
before deploying, or `deploy.sh` will skip the half of its new smoke test that
checks the app is actually serving. Nothing else is required — the new `./data/run`
mount is created automatically and holds only a transient socket, so it needs no
backup. Rolling back is `./deploy.sh <previous-tag>`; do not hand-revert only one
of `APP_SOCKET` or `serve.json`, as either alone returns 502 on every request.

### Fixed

- **Port 8000 is closed — properly this time.** `http://<tailnet-ip>:8000` answered
  in plain HTTP to anything on the tailnet. v1.2.5 tried to fix this by binding
  `127.0.0.1` instead of `0.0.0.0` and **did not work**: in userspace mode
  tailscaled's netstack rewrites every inbound tailnet connection to `127.0.0.1`
  with the port unchanged and no allowlist, so loopback is exactly where it
  delivers and no bind address can close a port. The app now serves on a **Unix
  domain socket** (`/run/askesis/app.sock`, on a `./data/run` mount shared with the
  sidecar) and has no TCP listener at all, so netstack's dial fails and the peer
  gets a RST. `tailscale/serve.json` dials `unix:` that path.

  Two consequences worth knowing. `--forwarded-allow-ips` had to become `'*'` on
  the socket path: over a UDS uvicorn reports the client as `None`, so a numeric
  allowlist silently drops every `X-Forwarded-*` header with no error — `'*'` is
  tighter here than the old loopback value, because only a process with filesystem
  access to the socket can connect at all, and Serve *sets* those headers rather
  than appending. And Serve rewrites `Host` to `localhost` for socket targets; the
  real value stays in `X-Forwarded-Host`. Nothing reads `Host` today.

### Added

- **`deploy.sh` now smoke-tests the deploy.** It polls `$PUBLIC_URL/api/version`
  (new, optional, in `.env`) until the commit just deployed is served, then asserts
  `http://<tailnet-ip>:8000` is refused, and prints the exact recovery on failure —
  including `git checkout -- docker-compose.yml tailscale/serve.json`, without which
  the dirty-tree guard refuses the documented rollback. Nothing else in the repo
  makes an HTTP request: `release.sh` overrides the `CMD`, so the uvicorn line is
  executed by no gate and a broken serve target would otherwise ship undetected.

### Changed

- **The Tailscale sidecar image is pinned** (`v1.102.4`) instead of tracking
  `:latest`. `docker compose up` does not re-pull a floating tag, so the deployed
  version was whatever happened to be on the box — for the one dependency the
  socket design rests on.

- **Personal names removed from a public repo.** `scripts/garmin_sync.py` used a
  real account username in its usage examples, and the login screen's form
  placeholders used two household first names — one of which was added by the
  signup form in v1.3.0. Replaced with `<username>`, `username or email` and
  `your name`.
  A username is half a credential and `/auth/login` distinguishes "no password
  set" from "wrong password", so publishing one is not free even on a
  tailnet-only app.

## [1.3.0] - 2026-08-30

Alembic head: `add_mcp_oauth_tables`

### Added

- **Create an account from the login screen**, gated on a shared registration
  code. `POST /auth/signup` plus a "Create account" form; the new account is
  signed straight in.
  **Off unless `REGISTRATION_CODE` is set**, which keeps the previous behaviour
  — accounts only via `scripts/manage_users.py` — as the default. With signup
  off the endpoint returns 404 rather than 403, so it does not advertise a
  feature waiting to be unlocked.
  The code is the entire access control on account creation, so treat it as a
  password (`openssl rand -hex 16`), not a label. Guessing it is throttled the
  same way password guessing is, and the check runs before anything touches the
  database. A new account can read nothing but its own rows — every query is
  scoped by `user_id` and sharing requires the *owner* to grant it — so a leaked
  code costs you unwanted accounts, not access to existing data.
  Note the login screen already had a "claim your account" flow for password-less
  rows; what was missing was any way to create the row, since
  `manage_users.py create` always prompts for a password.

## [1.2.5] - 2026-08-29

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **The app was listening on the tailnet in plain HTTP, not just behind the
  HTTPS proxy.** It bound `0.0.0.0`, and because the container shares the
  Tailscale sidecar's network namespace, "all interfaces" included the tailnet
  one — so `http://<tailnet-ip>:8000` answered alongside the intended
  `https://askesis…` on 443. Both required a login and neither was reachable
  from the internet (`100.x` is Tailscale's internal range), so nothing was
  exposed publicly; but it was a second door nobody meant to open, and it is how
  the deployed manifest got fetched while debugging the PWA icon.
  It now binds `127.0.0.1`. Serve reaches the app over loopback inside the same
  namespace, so nothing changes for real traffic.
- **`--forwarded-allow-ips` narrowed from `*` to loopback.** That setting decides
  whose `X-Forwarded-*` headers uvicorn believes, and those headers determine the
  scheme, host and client IP the app sees. The wildcard was justified in a
  comment by the claim that only the loopback proxy could reach port 8000 — which
  the bind above made untrue. Now the justification holds by construction.
  This matters ahead of the MCP connector: its safety argument is that a
  compromised MCP container cannot reach the app, and that assumed the app was
  reachable only through its own proxy.

## [1.2.4] - 2026-08-27

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **The web app manifest was never linked from the HTML**, so no browser has
  ever read it. `vite-plugin-pwa` generated and served `/manifest.webmanifest`
  correctly — it returns 200 — but SvelteKit renders `app.html` verbatim, the
  plugin does not inject the link into it, and nothing else did.
  On Android that is the whole story behind the icon. With no manifest, Chrome
  never sees `purpose: "any maskable"`; it falls back to the
  `<link rel="icon">` favicon and installs it the legacy way — white plate, icon
  shrunk to two-thirds, centred. Three releases of icon changes (v1.2.1, v1.2.2,
  v1.2.3) could not fix that, because the icons were never what was being read.
  Found by diffing against `artha.app`, which carries
  `<link rel="manifest" href="/manifest.json">` in its `index.html`; Askesis
  carried nothing.
  `theme_color`, `display: standalone`, `start_url` and `scope` have never taken
  effect either, for the same reason — they should now.

## [1.2.3] - 2026-08-27

Alembic head: `add_mcp_oauth_tables`

### Fixed

- **The white padding around the Android icon, properly this time.** It was
  never the artwork — it was the manifest. The app declared a separate
  `purpose: 'any'` pair alongside a `purpose: 'maskable'` icon, and yesterday's
  fix restored the `any` pair to transparent-corner circles. Android composites
  transparency onto a white plate and then insets the result, so the padding
  came back.
  Now matched to how `artha.app` does it: **two icons, both fully opaque, both
  declared `purpose: 'any maskable'`**, and no separate maskable file. Android
  applies its own mask, so the icon is round on a circular launcher without a
  single transparent pixel being involved. **The round look comes from the mask,
  not from the file** — which is the thing I had wrong twice.
  The mark stays at 76% (`artha` sits at 77%, so the two agree independently),
  and `vite.config.ts` now carries a comment saying not to reintroduce a
  transparent-corner icon.
  Still needs the PWA uninstalled and reinstalled — Android caches the WebAPK
  icon at install time.

### Added

- **OAuth 2.1 for the MCP connector** — discovery, dynamic registration, a
  login/consent screen, token issuance and revocation
  (`backend/mcp_server/{oauth,tokens,templates,ratelimit}.py`, plus three
  tables). Still nothing exposed: no container, no Funnel, tailnet-only.
  Hardened past what would merely work: **PKCE S256 is mandatory** and `plain`
  is refused; **redirect URIs are allowlisted at registration**, which makes a
  stolen authorization code unredirectable and keeps an unauthenticated
  `/register` from being an open redirect factory; **public clients only**, so
  there is no secret to leak; **codes and refresh tokens are hashed at rest**,
  correcting the `report_tokens` precedent; **refresh tokens rotate**, so a
  stolen one works at most once; and every access token carries its grant id, so
  **revocation takes effect on the next request** rather than whenever the hour
  expires.
  Tokens also carry the app's existing `pwd_at` password-epoch claim, so
  **changing your Askesis password kills Claude's access** exactly as it kills a
  browser session — no separate disconnect step to remember.
  The consent screen is the only place anyone sees what is actually being
  shared, so it names things in plain words — free-text notes, mood tags, body
  measurements — rather than hiding them behind a scope string.
  Verified end to end: 33 assertions covering the whole flow plus the attacks it
  must refuse — a non-Claude redirect URI, `code_challenge_method=plain`, a wrong
  PKCE verifier, a replayed authorization code, a forged token, one signed with
  the wrong key, one minted for a different audience, a rotated refresh token,
  revocation, and a password change.
- **Login throttling and `TrustedHostMiddleware` on the MCP service**, pulled
  ahead of the exposure work rather than left until after it. The login limiter
  keys on `(client_ip, identifier)`, deliberately unlike the app's
  identifier-only throttle: that one is keyed as it is *because* every request
  behind the sidecar shares an apparent IP, and the reasoning inverts on an
  endpoint reachable from the open internet, where identifier-only keying would
  let anyone who learns a username lock the account out.

### Fixed

- **The MCP OAuth tables are excluded from backup/restore.** They default to
  excluded, but naming them in `_NEVER_TOUCH` makes `_check_spec` reject any
  future attempt to add them: a restore able to write `mcp_grants` would let an
  uploaded file mint standing API access to the account.

## [1.2.2] - 2026-08-27

Alembic head: `add_weekly_training_targets`

### Fixed

- **The launcher icon shrank the logo, and the circular mark was replaced with
  a square.** Both were mine, from the icon rebuild in v1.2.1.
  The mark in `icon-maskable.png` was sized to 60% of the canvas to clear the
  conservative 80% safe circle, which left it visibly floating in green instead
  of filling the icon the way the original did. It is now 76% — measured, not
  guessed: at that size **no** non-background pixel falls outside what a
  circular launcher mask actually crops, and only a few antialiased corners of
  the "A" cross the conservative safe circle. It stays full-bleed so Android
  masks it to whatever shape the launcher uses, with nothing composited onto
  white.
  Separately, `icon-192.png` and `icon-512.png` were **circular** — a green disc
  with transparent corners — and the rebuild turned them into full-bleed
  squares. That is a design change, not a rendering fix, and it was not asked
  for. They are circular again. Those three surfaces (browser tab, install
  prompt, task switcher) do not mask, so the circle is the shape there.
  **Android caches the WebAPK icon**, so this still needs the PWA uninstalled
  and reinstalled after deploying.

### Added

- **Groundwork for an MCP connector** (`backend/mcp_server/`), so Askesis can
  eventually answer questions from Claude Cowork. Not wired to anything yet:
  no protocol layer, no auth, no container, nothing exposed. This is the read
  layer and its dependency split.
- **`backend/requirements-mcp.txt`** — the MCP service will run as its own
  container from its own Dockerfile stage, because `mcp` 2.x needs
  `pydantic>=2.12` while the app pins `pydantic==2.5.3`/`fastapi==0.109.0`.
  Installing the SDK into the app image would force a FastAPI + pydantic
  upgrade across every router in a repo with no test suite.
  It works because the modules the MCP service needs (`models`, `database`,
  `units`, `security`, `provenance`) import no FastAPI. The security dividend
  is the point rather than a side effect: the one container that will face the
  public internet contains no image decoders, no Gemini SDK, no unofficial
  Garmin client and no FastAPI — so `/auth/*` and the SPA are not merely
  unrouted there, they do not exist.
- **`backend/app/disciplines.py`** — a port of the frontend's activity
  classifier, so the backend can finally tell a swim from a hike. Verified
  equivalent to `frontend/src/lib/utils/disciplines.ts` against the same cases,
  including the SQLAlchemy enum shape the TypeScript original never sees. The
  two files must be kept in sync; both say so.
- **`backend/mcp_server/queries.py`** — one constructor for every read, because
  a tool that forgets `user_id` or `deleted_at IS NULL` fails silently. `owned()`
  takes the user as a required positional argument and applies the soft-delete
  filter itself; `by_id` and `children_of` are the two sanctioned escape hatches
  for models with no `user_id` of their own. `db.query(` now appears nowhere
  else in the package, so the invariant holds by construction rather than by a
  reader noticing a filter two lines away.
- **The MCP endpoint itself** (`backend/mcp_server/{server,config,main}.py`) —
  the eight read tools served over Streamable HTTP, still tailnet-only and
  behind a static dev token rather than OAuth. Verified against the wire
  contract: `tools/list` returns all eight with `db`/`user_id` correctly absent
  from the generated schemas, an unknown method is `404`/`-32601`, an
  `Mcp-Name` that disagrees with the body is `400`/`-32020`, a bad `Origin` is
  `403`, a bad `Host` is `421`, and a request without a token is `401` carrying
  `resource_metadata`.
  **The deprecated protocol legs are refused.** Revision 2026-07-28 removed the
  GET stream and protocol-level sessions, but the SDK still serves older
  revisions — a `GET /mcp` with no version header was observed being treated as
  a legacy client and *minting a session*. Both `GET` and `DELETE` now answer
  `405`, so no session is ever created and the only verb is POST.
  Error containment is the SDK's own policy rather than a second one layered on
  top: a deliberate `ToolError` carries its message to the model ("Range is 2430
  days; the maximum is 180"), and anything else is logged in full server-side and
  reported generically. That distinction matters because SQLAlchemy embeds the
  failing SELECT *and* its bound parameters in the exception message, so a single
  out-of-range id would otherwise hand the caller a table's entire column list.
  Startup fails closed on `DEV_MODE=true` (a total auth bypass), on
  `MCP_TOKEN_SECRET` equal to the app's `SECRET_KEY`, and on a non-HTTPS or
  missing public origin.
- **`backend/mcp_server/tools.py`** — eight read-only functions taking
  `(db, user_id, ...)` and returning plain dicts, deliberately with no MCP
  dependency so they can be exercised from a shell against a real database.
  **Every numeric field carries its unit in its key** (`weight_kg`,
  `distance_km`, `waist_cm`): the app stores canonical metric and converts in
  the client, and `GET /api/report/{token}` already ships the user's preference
  string "lb" beside an unconverted kilogram number. A model reading that
  believes the label.

## [1.2.1] - 2026-08-26

Alembic head: `add_weekly_training_targets`

### Fixed

- **The app icon wasted a third of its space.** `icon-192` and `icon-512` had
  fully transparent corners, so Android composited them onto white and then
  inset the result into the adaptive-icon safe zone — a white ring around a
  shrunken logo. All four icons are now full-bleed brand green, which is what
  a launcher expects to mask itself.
  The mark is unchanged: it was lifted from the existing artwork, not redrawn.
  What went with it was packaging damage — a vignette, the edge of the old
  circular icon showing through the flattened background, and a stray grey
  sparkle watermark in the bottom-right corner.
  `icon-maskable` now also respects the safe zone. Its artwork previously ran
  edge to edge, which a circular mask would have clipped; the mark is sized so
  that no non-background pixel falls outside the 80% safe circle.
  **Android caches the WebAPK icon**, so seeing this needs the PWA uninstalled
  and reinstalled after deploying — a refresh is not enough.

## [1.2.0] - 2026-08-25

Alembic head: `add_weekly_training_targets`

### Added

- **A weekly targets tile on the dashboard.** Two progress bars for run and bike
  distance, and a row of discipline chips that light up once you log an activity
  of that kind — a plan for the week rather than a tally, so each chip is either
  done or not. Targets live in `user_settings` (`weekly_run_km`,
  `weekly_bike_km`, `weekly_disciplines`) and are set in Settings → Weekly
  Training Plan; distances are stored in km and converted for display, so
  switching between mi and km cannot move the goalposts. A target left blank
  renders no bar at all, rather than a goal of zero you are permanently short of.
- **`lib/utils/disciplines.ts`** — one answer to "what kind of training was
  that?", shared rather than re-derived per call site. The dashboard previously
  matched run and bike by name inline, and nothing could recognise the rest.
  Evidence is weighted: name first (the only signal that survives hand entry,
  and Garmin puts the discipline in it), then `icon`, then `activity_type` —
  which has two values and so can only ever be a fallback. An unrecognised
  cardio activity stays unclassified rather than being guessed as a run, since a
  guess lights the wrong slot in the plan.

### Fixed

- **Garmin gave yoga and pilates no icon**, and files both under `strength`, so
  a stretching session was indistinguishable from a lifting one. They now map to
  a `stretch` icon.
- **A trail run counted as a hike.** `trail_running` mapped to the `mountain`
  icon, which is also what `hiking` maps to, so nothing downstream could tell
  them apart. It maps to `footprints` now, like every other kind of running.

## [1.1.2] - 2026-08-25

Alembic head: `add_daily_log_sources`

### Fixed

- **`garmin_sync.py --dry-run` wrote everything and said it hadn't.**
  `sync_user` owns the transaction and commits at the end of its own body; the
  script then called `db.rollback()`, which by that point is a no-op on an
  already-committed transaction. So a dry run performed a full sync and printed
  "DRY RUN — rolled back." The flag existed to make a first sync safe to try,
  and it did the one thing it promised not to.
  `dry_run` is now a parameter of `sync_user`, next to the commit it has to
  suppress — a caller cannot undo that commit from outside, so it cannot be the
  caller's decision. No data was ever lost by this, only written earlier than
  intended: the fill-blanks and dedupe rules mean a sync is the same operation
  whenever it runs.

## [1.1.1] - 2026-08-25

Alembic head: `add_daily_log_sources`

### Fixed

- **v1.1.0 could not be built.** `garminconnect` requires Python >= 3.12 from
  0.3.3 onward, and the Dockerfile pinned `python:3.11-slim`, so
  `pip install -r requirements.txt` failed on the server. The image is now
  `python:3.12-slim`, matching `backend/venv` — the skew between the two is the
  whole reason this got through, since every pre-release check runs against the
  venv. Pinning `garminconnect` back to 0.3.2 was the alternative and was
  rejected: it means an older client of a library that already tracks a moving
  target. Nothing was ever deployed with the broken build; `deploy.sh` failed
  closed and left v1.0.0 running.
- **`scripts/release.sh` now builds the Docker image** and runs the import and
  migration smoke tests inside it. Deploying *is* `docker compose build`, so
  every earlier check — all of which ran against the venv — could pass while
  the deployable artifact was broken. That is exactly what happened, and a tag
  is the expensive place to discover it, releases being immutable.

## [1.1.0] - 2026-08-24

Alembic head: `add_daily_log_sources`

### Added

- **`docker-compose.dev.yml`** — the frontend toolchain as compose services, so
  a machine with Docker but no Node can run the dev server and the pre-commit
  checks: `docker compose -f docker-compose.dev.yml run --rm npm run check`, and
  `... up vite` for the dev server. `frontend/npm.sh` wraps it (execing the real
  `npm` when one exists, so it is a no-op where Node is installed) and
  `run-dev.sh` goes through that, keeping one definition of the toolchain rather
  than two that drift.
  A separate file rather than a service in `docker-compose.yml`, because that
  one is the production deploy and declares `POSTGRES_PASSWORD`/`TS_AUTHKEY` as
  required — Compose interpolates the whole file before running anything, so a
  dev service there would refuse to start on any machine without the production
  secrets, and `profiles:` gates startup rather than interpolation. It pins
  `name: askesisapp-dev` so it cannot share the production stack's namespace,
  and Compose does not auto-merge a `.dev.yml`, so `deploy.sh` is unaffected.
  Three details worth keeping: the *repo root* is mounted rather than
  `frontend/`, since `vite.config.ts` reads `../VERSION`; the container runs as
  the calling uid, or `build/` and `.svelte-kit/` come back root-owned; and the
  dev server needs `network_mode: host` because the vite proxy targets
  `http://localhost:8000`, which inside a bridged container is the container
  itself — which makes that one service Linux-only.
- **`scripts/release.sh` runs its frontend checks through `frontend/npm.sh`**, so
  a release can be cut from a machine that has Docker but no Node. It called
  `npm` directly, which simply is not there on such a box.
- **A Garmin panel in Settings**, and the two endpoints behind it
  (`GET/POST /api/integrations/garmin/{status,sync}`). The import had no UI at
  all: no way to tell whether it was alive, when it last ran, what it filled, or
  whether a value came from the watch or from you. It now reports all four and
  gives you a **Sync now** button.
  It diagnoses but does not connect — logging in stays the one-time
  `scripts/garmin_sync.py --login`, because that needs an interactive MFA code
  and would otherwise mean this app handling a Garmin password. When the cached
  session dies the panel says so and shows the command to run. A 429 is reported
  as its own state, deliberately distinct: telling someone to log in again while
  Garmin is rate-limiting them is how a short block becomes a long one.
  The manual trigger runs on a thread and shares a lock with the scheduled job,
  so a hand-pressed sync can never land on top of the nightly one — two
  concurrent Garmin sessions is precisely the 429 trap the module warns about.
  Run state is held in memory and lost on restart, which the panel reports as
  "not since the server started" rather than as "never".
- **Per-field provenance on daily logs** (`daily_logs.sources`,
  `app/provenance.py`), surfaced as a small watch icon next to any value your
  device filled in. Comma-separated `field:owner` pairs, matching how `feelings`
  is already stored. An absent entry means *unknown*, which is every row
  predating the column and which behaves exactly as before, so the migration
  changes the meaning of no stored data.
  The badge is the visible half. The half that matters is that Garmin can now
  correct **its own** values: fill-blanks-only was the only safe rule without
  provenance, and it froze whatever first landed in a NULL column forever. The
  rule is now "fill a blank, or update a value I wrote myself", and the
  never-overwrite-a-person guarantee gets *stricter* — a field you deliberately
  cleared is marked `manual` on a NULL and is left blank rather than refilled.
  `sources` is server-owned: it is stripped from anything the client pushes
  back, so a cached row round-tripping through the sync queue can't relabel the
  watch's numbers as your own.
- **Nightly Garmin sync** (`app/scheduler.py`, APScheduler — the same library
  `briefing-bot` uses). Off unless `GARMIN_SYNC_ENABLED=true`. Once enabled the
  integration needs no shell at all: the cached session refreshes itself on
  every run and writes the renewed token back, so a schedule that runs keeps
  itself logged in indefinitely.
  The job never raises — a failed night logs and waits for tomorrow — and it
  refuses to guess which account the watch belongs to when more than one exists.
  Started from a FastAPI lifespan rather than at import, so `import app.main`
  still spins up no threads and touches no network.
- **`GARMIN_EMAIL` / `GARMIN_PASSWORD` as unattended recovery.** Consulted only
  when the cached token is missing or rejected — a lost volume, a changed
  password — so recovery doesn't need a terminal. Unset by default: a password
  in `.env` is readable through `docker inspect`, and it cannot help an account
  with 2FA. A 429 is never escalated into a credential login, because answering
  a rate limit with a fresh login is how a short block becomes a long one.
- **Garmin Connect import** (`app/garmin.py`, `scripts/garmin_sync.py`). Pulls
  steps, sleep and activities into `DailyLog` and `Activity`. Two rules make it
  safe to re-run on an overlapping window, which is the intended mode:
  activities dedupe on `(user_id, source, external_id)` via the new unique
  constraint, and daily logs **only fill blank fields** — a hand-entered step
  count or sleep figure is never overwritten by the watch.
  Garmin rate-limits logins by IP, so the session token is cached on disk and
  reused: an operator runs `--login` once, interactively, answering MFA at the
  prompt. **No Garmin password is stored** in `.env` or the database, which
  keeps the reversible-secret mechanism removed in v1.0.0 removed.
  Units convert at the boundary as everywhere else — Garmin's metres and float
  seconds become km and minutes — and the activity date comes from
  `startTimeLocal`, the device's own wall clock, so an evening workout stays on
  the day it happened.

### Fixed

- **Garmin wrote the in-progress day as if it were finished.** `sync_user`
  always included today, and steps and hydration are running totals — so a pull
  at midday recorded a lunchtime figure. Because daily logs only ever fill NULL
  columns, that partial number was then frozen: no later sync could correct it,
  and the day stayed wrong until you noticed and retyped it. Day totals are now
  skipped for a day still in progress and picked up once it closes. Sleep is
  still written for the current day — under the wake-up-day convention the night
  ending this morning is already complete.
- **A zero step count from Garmin was permanent.** `sleep_hours_from` and
  `water_ml_from` both guard against a falsy reading; the steps path did not, so
  a `0` for a day Garmin had no data on was written into the blank and locked
  there. Same guard now applies.
- **The Garmin schedule ran on the container's clock, not yours.** The image
  runs UTC, so both the cron hour and the day boundary were UTC — for anyone
  west of Greenwich the "nightly" pull fired in the evening and closed a day
  that had not ended. New `GARMIN_SYNC_TZ` (an IANA zone) drives both; with it
  set, `GARMIN_SYNC_HOUR=3` means 03:17 local everywhere. `tzdata` is now a
  dependency — a pure-Python wheel `zoneinfo` falls back to, so the image needs
  no system timezone database and no `TZ` plumbing.
- **Operator docs pointed `pg_dump` at a service that doesn't exist.**
  `SELF_HOSTING.md` said `docker compose exec -T postgres`; the Compose service is
  `db`, so the documented backup command failed outright.
- **The documented volume migration could silently do nothing.** The one-time copy
  out of the old `uploads` named volume hardcoded `askesis_uploads`, but Compose
  derives the project name from the directory (`askesis.app` → `askesisapp`), so
  the real name is `askesisapp_uploads`. `docker run -v <name>:/from` *creates* a
  missing volume rather than failing, and the command swallowed errors with
  `2>/dev/null || true`, so a wrong name copied nothing and read as "nothing to
  migrate". Now it confirms the name first and fails loudly.

### Changed

- **Database dumps are written to `~/.askesis/backups/`**, not into the checkout.
  Both docs used a bare redirect, which put a file containing every health record
  and the `users` bcrypt hash inside the git working tree. `*.sql` is now
  gitignored as well, so a stray dump can't be committed.

## [1.0.0] - 2026-08-12

Alembic head: `add_password_changed_at`

### Added

- **Self-service first password.** Accounts created under the old Google sign-in
  carry `password_hash = NULL` and could not log in at all; the only fix was
  `manage_users.py set-password` on the server. Now `POST /auth/login` answers
  `409 {"code": "password_not_set"}` for such an account and the login screen turns
  into "set your password", which calls the new `POST /auth/set-initial-password`
  and signs the browser straight in.
  The endpoint is gated on `password_hash IS NULL`, so it closes permanently once
  an account has a password — it is a claim, not a reset, and cannot be used to
  take over an account that already has one. Every claim is logged at INFO.
  The trade-off: it does reveal that an unclaimed account exists for an identifier,
  and anyone who can reach the app can claim one. Accounts that already have a
  password keep the byte-identical generic 401. See `SELF_HOSTING.md` — claim your
  accounts promptly.
- `manage_users.py list` marks passwordless accounts `CLAIMABLE` and warns about
  them on stderr.
- A real release process. `./scripts/release.sh X.Y.Z` guards (semver, increasing,
  clean `main` in sync with origin, unused tag, non-empty `[Unreleased]`), runs the
  CI-equivalent checks, writes `VERSION`, rolls this changelog, commits and creates
  an annotated `vX.Y.Z` tag — then prints the push commands rather than pushing.
- `RELEASING.md`: cut, deploy, roll back, and what the version in the UI means —
  including the rollback caveat that the database does not roll back with the
  container.
- `GET /api/version` now returns `{version, commit, ref}`. The commit and ref are
  passed into the image as build args (`GIT_SHA`, `GIT_REF`) by `deploy.sh`, since
  `.dockerignore` excludes `.git/` and the container cannot work them out itself.
- The version under the sidebar logo is fetched from `/api/version` at runtime.
  A clean release reads `v0.2.0`; anything else reads `v0.2.0 (main@e4230a8)`, so a
  build from `main` can never be mistaken for a release. It degrades to the
  build-time version when the endpoint is unreachable (offline PWA).
- CI guards against version drift: a `vX.Y.Z` tag build fails unless `VERSION`
  matches the tag, and a change to `VERSION` fails unless `CHANGELOG.md` changed too.
- This changelog, seeded from the git history.

### Changed

- **`deploy.sh` now deploys the latest `vX.Y.Z` release tag by default**, not the tip
  of `main`. `./deploy.sh v0.2.0` pins or rolls back to a specific release;
  `./deploy.sh main` deploys unreleased work, explicitly. Tag resolution uses git's
  version sort, so `v0.10.0` beats `v0.9.0`.
- `deploy.sh` fetches and `git checkout --detach`es instead of `git pull --ff-only`
  (which cannot work from the detached HEAD a tag deploy leaves behind), refuses to
  run against a dirty working tree, and prints the target ref/commit alongside what
  is currently deployed before it touches anything.

### Security

- **`POST /api/settings/backup` handed every logged-in user the whole database.**
  It dumped every table for every user behind a bare `get_current_user`, bypassing
  `check_view_permission` entirely — so one household member could download the
  other's complete health data. Once password auth landed (0.2.0) that dump also
  carried `users.password_hash`, a bcrypt hash to crack offline and take the
  account over. It is now a **per-user** export: portable JSON, the caller's own
  rows only, driven by an explicit table allow-list (`_BACKUP_SPEC`) whose column
  set comes from SQLAlchemy metadata. `users`, `report_tokens` and `data_shares`
  are outside the format by construction, so no credential can be in a backup even
  if a future column is added. A whole-database snapshot is now an operator task
  (`pg_dump` on the box, see `SELF_HOSTING.md`); the app has no admin role and
  inventing one for two people was the wrong lever.
- **`POST /api/settings/restore` was an arbitrary-row-insert primitive.** It built
  `INSERT INTO "<table>" (<cols>)` from the uploaded file with no allow-list, so any
  authenticated user could insert a `data_shares` row granting themselves the other
  person's data, or a `users` row with a password hash of their choosing — and a
  table or column name containing `"` broke out of the quoting into raw SQL. Restore
  now validates every table and column against SQLAlchemy's metadata *before* it
  writes anything, builds statements from the `Table` object (no identifier from the
  file ever reaches SQL) with bound parameters for values, overwrites `user_id` with
  the caller's id, and skips rows whose parent meal/activity/plan is not theirs.
  `users`, `data_shares`, `report_tokens` and `alembic_version` are never written —
  an old v1 backup naming them is reported as skipped rather than failing.
- Both endpoints keep working for what they were for: back up your data, restore it.
  Value coercion is now driven by column type instead of guessing from the string's
  shape, so a note that looks like a date is no longer parsed into one.

## [0.2.0] - 2026-08-09

Alembic head: `normalize_photo_paths`

The self-hosting simplification. Everything that existed to support a hosted
deployment and native clients is gone; what is left is one PWA, one container, one
box on the tailnet.

### Removed

- Google Drive, Google Sheets and Google OAuth, along with `google_drive.py`,
  `google_sheets.py`, `encryption.py` and `scheduler.py`. Google sign-in is gone;
  username/password is the only way in.
- The native Kotlin Android app (`android-native/`), the Capacitor wrapper and its
  build scripts, and Railway support (`railway.json`, `nixpacks.toml`). Recoverable
  from tag `v0.1.0-pre-simplify`.
- Bearer-token auth. The deleted native apps were its only consumers; the httponly
  `access_token` cookie is now the single session mechanism.
- Local-profile mode (`askesis_local_user`), which existed so a native client could
  run without an account and cost four silent sync kill-switches. Stranded rows get a
  dismissible in-page migration offer after login.

### Added

- Username + password auth (bcrypt, constant-time miss path), with accounts created
  server-side via `backend/scripts/manage_users.py`. There is no self-signup.
- Photos are stored on the server's own disk under `UPLOADS_DIR`, bind-mounted at
  `./data/uploads`. `app/storage.py` owns the root with atomic writes and containment
  checked on the *resolved* path. `scripts/adopt_photos.py` links a hand-copied Drive
  export to existing rows (dry run by default; `--apply` to write).
- Self-hosted fonts (23 woff2). `fonts.googleapis.com` was the last external host and
  a cold load on a Tailscale-only box blocked on reaching Google.
- CI: an `import app.main` smoke test (ruff does not resolve imports, so deleting a
  module while an importer remains would otherwise pass lint and crash-loop the
  container) and an Alembic `upgrade head` / `downgrade base` round-trip, which
  catches `batch_alter_table` mistakes on SQLite and proves every migration reverses.
- `VERSION` at the repo root as the single source of truth, read by both the backend
  (OpenAPI version, `GET /api/version`) and the frontend (inlined by Vite).

### Fixed

- **Offline nutrition edits were silently discarded.** `getDailyNutrition` /
  `saveDailyNutrition` never touched Dexie at all, so an offline save returned a
  fabricated `{id: 0}` and the user's macros were lost. Daily nutrition now has a
  Dexie table and queues like everything else, with matching backend support in
  `sync.py`'s `TABLE_MAP`.
- **Sync clobbered unrelated rows that shared a date.** `mergeServerRecord` matched an
  incoming row by `serverId` and then fell back to *any* local row with the same date
  — for tables that legitimately hold several rows per date, an arbitrary other row.
  A pull could overwrite one activity with another, and the tombstone branch could
  hard-delete a local-only row. The date fallback now applies only to tables with a
  unique `(user_id, date)` constraint and only adopts rows the server has never seen.
- **Sign-out did not clear the session cookie.** It was a bare
  `<a href="/auth/logout">`: SvelteKit's router intercepted the click and the request
  never reached the server, and when it did the service worker could answer it from
  the cached shell. Sign-out is now a `POST /auth/logout` via `fetch`, `/auth/` is on
  the `navigateFallbackDenylist`, and `clear_auth_cookie` mirrors the flags
  `set_auth_cookie` sets instead of emitting a bare `SameSite=lax`.
- **The SQLite backup was WAL-unsafe.** `POST /api/settings/backup` read the database
  file raw, which can silently omit pages still sitting in the `-wal` file. It now
  uses the online `sqlite3.backup()` API.
- The offline read path was inverted: six list reads awaited the network and only fell
  back to Dexie on failure, so every page load blocked on a round-trip before
  painting. Reads now return Dexie immediately and revalidate in the background.
- All queued mutations failed on SQLite — `_handle_create` passed the client's
  `"YYYY-MM-DD"` string into a `Date` column, which SQLite rejects. Invisible on
  Postgres, which casts the literal.
- `/settings` minted a public report token on every page view; it now GETs the
  existing one and only mints on an explicit action.
- Unknown `/api/*` and `/auth/*` paths returned the SPA shell with HTTP 200 instead of
  a JSON 404, turning "this endpoint doesn't exist" into "HTML where JSON expected".
- Soft-deleted photos stayed fetchable by ID — `get_photo_file` ignored `deleted_at`
  while `get_photos` filtered on it.
- `sync.py`'s `_handle_delete` would `AttributeError` on `DailyNutrition`, the one
  synced table with no soft-delete column.
- Duplicate rows in Dexie survived the one-shot cleanup, which only covered daily logs
  and measurements and only matched by date. Dexie `version(4)` dedupes by `serverId`
  across every synced table, never touching rows the server has not seen.
- At narrow heights the mobile drawer's "Sign out" button overlapped the "Settings"
  nav row by 20px, so a mis-tap on Settings hit Sign out.

### Notes

- No schema change accompanied the Google removal. The nine Google columns
  (`users.google_refresh_token`, `users.picture`, five Drive/Sheets columns on
  `user_settings`, `drive_file_id` on `progress_photos` and `meals`) are still in the
  database: `drive_file_id` is the only remaining row→file mapping until the
  operator's photo export is verified. Dropping them is a separate, later migration.

## [0.1.0] - 2026-08-04

Alembic head: `p4q5r6s7t8u9` (`add_drive_askesis_folder_id`)

The pre-simplification baseline, tagged `v0.1.0-pre-simplify`. Google OAuth sign-in,
Google Drive photo storage and Google Sheets export sync; three clients (the SvelteKit
PWA, a native Kotlin Android app and a Capacitor wrapper); deployable to Railway.

Check out that tag to recover anything 0.2.0 removed.

[Unreleased]: https://github.com/vkotaru/askesis.app/compare/v2.27.1...HEAD
[2.27.1]: https://github.com/vkotaru/askesis.app/compare/v2.27.0...v2.27.1
[2.27.0]: https://github.com/vkotaru/askesis.app/compare/v2.26.7...v2.27.0
[2.26.7]: https://github.com/vkotaru/askesis.app/compare/v2.26.6...v2.26.7
[2.26.6]: https://github.com/vkotaru/askesis.app/compare/v2.26.5...v2.26.6
[2.26.5]: https://github.com/vkotaru/askesis.app/compare/v2.26.4...v2.26.5
[2.26.4]: https://github.com/vkotaru/askesis.app/compare/v2.26.3...v2.26.4
[2.26.3]: https://github.com/vkotaru/askesis.app/compare/v2.26.2...v2.26.3
[2.26.2]: https://github.com/vkotaru/askesis.app/compare/v2.26.1...v2.26.2
[2.26.1]: https://github.com/vkotaru/askesis.app/compare/v2.26.0...v2.26.1
[2.26.0]: https://github.com/vkotaru/askesis.app/compare/v2.25.2...v2.26.0
[2.25.2]: https://github.com/vkotaru/askesis.app/compare/v2.25.1...v2.25.2
[2.25.1]: https://github.com/vkotaru/askesis.app/compare/v2.25.0...v2.25.1
[2.25.0]: https://github.com/vkotaru/askesis.app/compare/v2.24.3...v2.25.0
[2.24.3]: https://github.com/vkotaru/askesis.app/compare/v2.24.2...v2.24.3
[2.24.2]: https://github.com/vkotaru/askesis.app/compare/v2.24.1...v2.24.2
[2.24.1]: https://github.com/vkotaru/askesis.app/compare/v2.24.0...v2.24.1
[2.24.0]: https://github.com/vkotaru/askesis.app/compare/v2.23.0...v2.24.0
[2.23.0]: https://github.com/vkotaru/askesis.app/compare/v2.22.0...v2.23.0
[2.22.0]: https://github.com/vkotaru/askesis.app/compare/v2.21.0...v2.22.0
[2.21.0]: https://github.com/vkotaru/askesis.app/compare/v2.20.1...v2.21.0
[2.20.1]: https://github.com/vkotaru/askesis.app/compare/v2.20.0...v2.20.1
[2.20.0]: https://github.com/vkotaru/askesis.app/compare/v2.19.0...v2.20.0
[2.19.0]: https://github.com/vkotaru/askesis.app/compare/v2.18.0...v2.19.0
[2.18.0]: https://github.com/vkotaru/askesis.app/compare/v2.17.0...v2.18.0
[2.17.0]: https://github.com/vkotaru/askesis.app/compare/v2.16.0...v2.17.0
[2.16.0]: https://github.com/vkotaru/askesis.app/compare/v2.15.1...v2.16.0
[2.15.1]: https://github.com/vkotaru/askesis.app/compare/v2.15.0...v2.15.1
[2.15.0]: https://github.com/vkotaru/askesis.app/compare/v2.14.0...v2.15.0
[2.14.0]: https://github.com/vkotaru/askesis.app/compare/v2.13.0...v2.14.0
[2.13.0]: https://github.com/vkotaru/askesis.app/compare/v2.12.0...v2.13.0
[2.12.0]: https://github.com/vkotaru/askesis.app/compare/v2.11.0...v2.12.0
[2.11.0]: https://github.com/vkotaru/askesis.app/compare/v2.10.1...v2.11.0
[2.10.1]: https://github.com/vkotaru/askesis.app/compare/v2.10.0...v2.10.1
[2.10.0]: https://github.com/vkotaru/askesis.app/compare/v2.9.0...v2.10.0
[2.9.0]: https://github.com/vkotaru/askesis.app/compare/v2.8.0...v2.9.0
[2.8.0]: https://github.com/vkotaru/askesis.app/compare/v2.7.0...v2.8.0
[2.7.0]: https://github.com/vkotaru/askesis.app/compare/v2.6.4...v2.7.0
[2.6.4]: https://github.com/vkotaru/askesis.app/compare/v2.6.3...v2.6.4
[2.6.3]: https://github.com/vkotaru/askesis.app/compare/v2.6.2...v2.6.3
[2.6.2]: https://github.com/vkotaru/askesis.app/compare/v2.6.1...v2.6.2
[2.6.1]: https://github.com/vkotaru/askesis.app/compare/v2.6.0...v2.6.1
[2.6.0]: https://github.com/vkotaru/askesis.app/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/vkotaru/askesis.app/compare/v2.4.2...v2.5.0
[2.4.2]: https://github.com/vkotaru/askesis.app/compare/v2.4.1...v2.4.2
[2.4.1]: https://github.com/vkotaru/askesis.app/compare/v2.4.0...v2.4.1
[2.4.0]: https://github.com/vkotaru/askesis.app/compare/v2.3.1...v2.4.0
[2.3.1]: https://github.com/vkotaru/askesis.app/compare/v2.3.0...v2.3.1
[2.3.0]: https://github.com/vkotaru/askesis.app/compare/v2.2.3...v2.3.0
[2.2.3]: https://github.com/vkotaru/askesis.app/compare/v2.2.2...v2.2.3
[2.2.2]: https://github.com/vkotaru/askesis.app/compare/v2.2.1...v2.2.2
[2.2.1]: https://github.com/vkotaru/askesis.app/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/vkotaru/askesis.app/compare/v2.1.2...v2.2.0
[2.1.2]: https://github.com/vkotaru/askesis.app/compare/v2.1.1...v2.1.2
[2.1.1]: https://github.com/vkotaru/askesis.app/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/vkotaru/askesis.app/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/vkotaru/askesis.app/compare/v1.3.0...v2.0.0
[1.3.0]: https://github.com/vkotaru/askesis.app/compare/v1.2.5...v1.3.0
[1.2.5]: https://github.com/vkotaru/askesis.app/compare/v1.2.4...v1.2.5
[1.2.4]: https://github.com/vkotaru/askesis.app/compare/v1.2.3...v1.2.4
[1.2.3]: https://github.com/vkotaru/askesis.app/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/vkotaru/askesis.app/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/vkotaru/askesis.app/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/vkotaru/askesis.app/compare/v1.1.2...v1.2.0
[1.1.2]: https://github.com/vkotaru/askesis.app/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/vkotaru/askesis.app/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/vkotaru/askesis.app/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/vkotaru/askesis.app/compare/v0.2.0-simplified...v1.0.0
[0.2.0]: https://github.com/vkotaru/askesis.app/compare/v0.1.0-pre-simplify...v0.2.0-simplified
[0.1.0]: https://github.com/vkotaru/askesis.app/releases/tag/v0.1.0-pre-simplify
