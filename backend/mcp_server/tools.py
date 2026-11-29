"""The read-only tool implementations.

Deliberately **plain functions** taking ``(db, user_id, ...)`` and returning
plain dicts. Nothing here imports the MCP SDK, so every tool can be exercised
from a shell against a real database before any protocol, auth or container
exists — and stays that way, which is the only test harness this repo has.

``mcp_server/server.py`` is the thin layer that registers these with the SDK.

──────────────────────────────────────────────────────────────────────────────
THE UNIT RULE, which every one of these functions obeys:

**Every numeric field carries its unit in its own name, and every number is
canonical metric.** ``weight_kg``, ``distance_km``, ``waist_cm``, ``water_ml``,
``protein_g``. There is never a bare ``weight`` beside a separate
``weight_unit`` label.

That pattern is a live bug in ``GET /api/report/{token}``, which returns the
user's display *preference* string ("lb") next to an unconverted kilogram
number. A model reading that believes the label. Nothing here repeats it.

Dual emission (``weight_kg`` *and* ``weight_lb``) is also rejected: it invites
a model to quote both in one sentence or sum across representations.

The user's display preference is surfaced exactly once, in `get_profile`,
explicitly labelled as a preference rather than a unit of measure.
──────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date as date_type
from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.config import local_today
from app.disciplines import DISCIPLINE_BY_KEY, DISCIPLINE_KEYS, classify, parse_plan
from app.models import (
    Activity,
    BodyMeasurement,
    Exercise,
    ExerciseCatalog,
    DailyLog,
    DailyNutrition,
    Meal,
    MealFoodItem,
    PlannedWorkout,
    TrainingPlan,
    TrainingPlanStatus,
    User,
    UserSettings,
)
from app import challenges, food_library, history_log, intake_log, planning
from app.models import RoutineExercise, WorkoutTemplate  # noqa: F401
from app.provenance import parse_sources
from mcp_server.queries import (
    MAX_ROWS,
    by_id,
    capped,
    children_of,
    clamp_limit,
    in_range,
    iso,
    owned,
    shared,
)

logger = logging.getLogger(__name__)

#: Widest window a single call may ask for. A model asked for "this year" will
#: happily request 365 days of joined rows; this makes it say so out loud
#: instead of returning a wall of text.
MAX_DAYS = 180

MEASUREMENT_FIELDS = (
    "neck",
    "shoulders",
    "chest",
    "bicep_left",
    "bicep_right",
    "forearm_left",
    "forearm_right",
    "waist",
    "abdomen",
    "hips",
    "thigh_left",
    "thigh_right",
    "calf_left",
    "calf_right",
)


class ToolError(ValueError):
    """A bad argument. Surfaced to the model as an error result, not a crash."""


#: Postgres ``integer`` bound. A larger value reaches the driver and raises
#: NumericValueOutOfRange, whose SQLAlchemy message embeds the full SELECT --
#: column list and bound parameters included. Reject it before it gets there.
_MAX_PG_INT = 2**31 - 1


def _row_id(value: object, field: str) -> int:
    """Validate an id argument coming from a language model."""
    if type(value) is not int or isinstance(value, bool):
        raise ToolError(f"{field} must be an integer, got {value!r}")
    if not 0 < value <= _MAX_PG_INT:
        raise ToolError(f"{field} is out of range: {value}")
    return value


# ── helpers ──────────────────────────────────────────────────────────────────


def _window(
    start: str | None, end: str | None, default_days: int = 30
) -> tuple[date_type, date_type]:
    """Parse and sanity-check a date window, defaulting to the last N days."""
    today = local_today()
    try:
        e = date_type.fromisoformat(end) if end else today
        s = (
            date_type.fromisoformat(start)
            if start
            else e - timedelta(days=default_days - 1)
        )
    except (ValueError, TypeError) as exc:
        raise ToolError(f"Dates must be ISO-8601 (YYYY-MM-DD): {exc}") from exc
    if s > e:
        raise ToolError(f"start_date {s} is after end_date {e}")
    span = (e - s).days + 1
    if span > MAX_DAYS:
        raise ToolError(
            f"Range is {span} days; the maximum is {MAX_DAYS}. "
            f"Ask for a narrower window, or several in sequence."
        )
    return s, e


def _settings(db: Session, user_id: int) -> UserSettings | None:
    return owned(db, UserSettings, user_id).one_or_none()


def _meal_calories(meal: Meal) -> int | None:
    """A meal's calories: its own figure, else summed from its linked foods.

    **This deliberately diverges from what the web UI shows.** The dashboard,
    the nutrition page and the shared report all read ``meal.calories`` alone
    (nothing consumes the API's ``computed_calories``), so a meal logged purely
    as food items reads as 0 there and as its real total here. That is the
    right answer for an assistant being asked "how much did I eat", but it
    means a figure from this server can legitimately exceed the one on screen.

    The per-item rounding matches ``_compute_meal_nutrition`` in
    ``app/routers/nutrition.py`` so the two agree to the calorie rather than
    drifting by half a kcal per item. Soft-deleted food rows are skipped --
    ``link.food_item`` is a plain relationship with no ``deleted_at`` filter of
    its own, which is the one place data reaches a response without passing
    through `owned()`.
    """
    if meal.calories is not None:
        return meal.calories
    total = 0
    seen = False
    for link in meal.food_items:
        food = link.food_item
        if food is None or food.deleted_at is not None:
            continue
        if food.calories:
            total += round(food.calories * (link.quantity or 0))
            seen = True
    return total if seen else None


#: Eager-loads the meal -> link -> food chain. Without it each meal costs two
#: extra queries; a 180-day summary is ~1,100 round trips for one tool call,
#: against a connection pool shared with the app.
_MEAL_LOAD = (selectinload(Meal.food_items).selectinload(MealFoodItem.food_item),)


# ── 1. orientation ───────────────────────────────────────────────────────────


def get_profile(db: Session, user_id: int) -> dict[str, Any]:
    """Who this is, what they're aiming at, and what data exists to ask about."""
    user = by_id(db, User, user_id)
    if user is None:
        raise ToolError("This account no longer exists.")
    st = _settings(db, user_id)

    def _span(model: type) -> dict[str, Any]:
        q = owned(db, model, user_id)
        first = q.order_by(model.date.asc()).first()
        last = q.order_by(model.date.desc()).first()
        return {
            "first": iso(first.date) if first else None,
            "last": iso(last.date) if last else None,
            "count": q.count(),
        }

    return {
        # `username` is deliberately omitted. It is half of the app's login
        # credential, and the login throttle is keyed on the submitted
        # identifier -- so shipping it off the box lets anyone who has seen one
        # response lock the real account out. `name` identifies the person.
        "account": {"name": user.name},
        # The household's calendar date. A chat model has no reliable clock, and
        # "Today" on a screenshot has to resolve to the same day the app files
        # entries under -- not the server's UTC date.
        "today": local_today().isoformat(),
        "display_preferences": {
            "_note": (
                "These are the user's UI preferences, NOT the units of the numbers "
                "in any response. Every numeric field from every tool on this server "
                "is metric, as stated in its field name (weight_kg, distance_km, "
                "waist_cm). Convert only when writing prose for the user."
            ),
            # Suffixed `_unit` so this block cannot be mistaken for data even
            # when a model sees it out of context: there is no key anywhere in
            # this server whose value is a number and whose name lacks a unit.
            "weight_unit": (st.weight_unit if st else "kg"),
            "distance_unit": (st.distance_unit if st else "km"),
            "measurement_unit": (st.measurement_unit if st else "cm"),
            "water_unit": (st.water_unit if st else "ml"),
        },
        "targets": {
            "calorie_target_kcal": st.calorie_target if st else None,
            "protein_target_g": st.protein_target if st else None,
            "weekly_run_km": st.weekly_run_km if st else None,
            "weekly_bike_km": st.weekly_bike_km if st else None,
            "weekly_disciplines": parse_plan(st.weekly_disciplines if st else None),
        },
        "data_available": {
            "daily_logs": _span(DailyLog),
            "activities": _span(Activity),
            "meals": _span(Meal),
            "measurements": _span(BodyMeasurement),
        },
        "disciplines_understood": list(DISCIPLINE_KEYS),
    }


# ── 2. the workhorse ─────────────────────────────────────────────────────────


def get_daily_summary(
    db: Session,
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """One row per day: log, nutrition, meal calories and an activity roll-up.

    Days with no data are returned as explicit null-filled rows rather than
    omitted, so a gap is visibly a gap and not an absence the model has to
    infer from a missing key.
    """
    start, end = _window(start_date, end_date)

    logs = {
        log.date: log
        for log in in_range(owned(db, DailyLog, user_id), DailyLog, start, end).all()
    }
    nutrition = {
        n.date: n
        for n in in_range(
            owned(db, DailyNutrition, user_id), DailyNutrition, start, end
        ).all()
    }

    meal_kcal: dict[date_type, int] = defaultdict(int)
    meal_count: dict[date_type, int] = defaultdict(int)
    for meal in (
        in_range(owned(db, Meal, user_id), Meal, start, end).options(*_MEAL_LOAD).all()
    ):
        kcal = _meal_calories(meal)
        if kcal is not None:
            meal_kcal[meal.date] += kcal
        meal_count[meal.date] += 1

    acts: dict[date_type, list[Activity]] = defaultdict(list)
    for act in in_range(owned(db, Activity, user_id), Activity, start, end).all():
        acts[act.date].append(act)

    days = []
    for offset in range((end - start).days + 1):
        d = start + timedelta(days=offset)
        log = logs.get(d)
        nut = nutrition.get(d)
        day_acts = acts.get(d, [])
        disciplines = sorted({k for k in (classify(a) for a in day_acts) if k})
        sources = parse_sources(log.sources) if log else {}
        days.append(
            {
                "date": iso(d),
                "weight_kg": log.weight if log else None,
                "sleep_hours": log.sleep_hours if log else None,
                "steps": log.steps if log else None,
                "water_ml": log.water_ml if log else None,
                "caffeine_mg": log.caffeine_mg if log else None,
                "feelings": (
                    [f for f in (log.feelings or "").split(",") if f] if log else []
                ),
                "ate_outside": log.ate_outside if log else None,
                "notes": log.notes if log else None,
                "calories_kcal": meal_kcal.get(d),
                "meal_count": meal_count.get(d, 0),
                "protein_g": nut.protein_g if nut else None,
                "carbs_g": nut.carbs_g if nut else None,
                "fat_g": nut.fat_g if nut else None,
                "activity_count": len(day_acts),
                # `if day_acts` rather than `or None`: a strength session with
                # no duration recorded is a real zero, and must not read as
                # "no activity that day".
                "activity_minutes": (
                    sum(a.duration_mins or 0 for a in day_acts) if day_acts else None
                ),
                "activity_distance_km": (
                    round(sum(a.distance_km or 0 for a in day_acts), 3)
                    if day_acts
                    else None
                ),
                "disciplines": disciplines,
                # Which fields came from a device rather than the user's own hands.
                "sources": sources or None,
            }
        )

    return {
        "start_date": iso(start),
        "end_date": iso(end),
        "days": days,
        "_units": (
            "weight_kg=kilograms, water_ml=millilitres, distance_km=kilometres, "
            "calories_kcal=kcal, protein_g/carbs_g/fat_g=grams"
        ),
        "_note": (
            "calories_kcal is summed from logged meals. protein_g/carbs_g/fat_g "
            "are the day's totals from the separate daily-nutrition record -- "
            "they are null for days the user logged meals but no macros, which "
            "is not the same as zero. get_meals shows any per-meal breakdown; "
            "the day total can exceed it when the user entered a whole-day "
            "number by hand."
        ),
    }


# ── 3. the tool that justifies the connector ─────────────────────────────────


def get_weekly_review(
    db: Session, user_id: int, week_of: str | None = None
) -> dict[str, Any]:
    """Monday–Sunday: distance and disciplines against the weekly plan.

    Week boundaries match the app's own (``today - timedelta(days=weekday())``),
    so this agrees with the dashboard rather than quietly using a different week.
    """
    try:
        anchor = date_type.fromisoformat(week_of) if week_of else local_today()
    except ValueError as exc:
        raise ToolError(f"week_of must be ISO-8601 (YYYY-MM-DD): {exc}") from exc

    monday = anchor - timedelta(days=anchor.weekday())
    sunday = monday + timedelta(days=6)
    st = _settings(db, user_id)

    activities = in_range(owned(db, Activity, user_id), Activity, monday, sunday).all()
    by_discipline: dict[str, dict[str, Any]] = {}
    unclassified = 0
    for act in activities:
        key = classify(act)
        if key is None:
            unclassified += 1
            continue
        slot = by_discipline.setdefault(
            key,
            {
                "label": DISCIPLINE_BY_KEY[key].label,
                "sessions": 0,
                "minutes": 0,
                "distance_km": 0.0,
            },
        )
        slot["sessions"] += 1
        slot["minutes"] += act.duration_mins or 0
        slot["distance_km"] += act.distance_km or 0.0
    for slot in by_discipline.values():
        slot["distance_km"] = round(slot["distance_km"], 3)

    planned = parse_plan(st.weekly_disciplines if st else None)
    done = set(by_discipline)

    def _target(actual_key: str, target: float | None) -> dict[str, Any] | None:
        if not target:
            return None
        actual = by_discipline.get(actual_key, {}).get("distance_km", 0.0)
        return {
            "actual_km": round(actual, 3),
            "target_km": target,
            "hit": actual >= target,
            "remaining_km": round(max(0.0, target - actual), 3),
        }

    # ORDER BY is load-bearing, not tidiness: weight_change_kg is first-vs-last,
    # and an unordered scan returns heap order on Postgres, so one backfilled
    # day flips the sign and the model reports a gain in a week you lost.
    logs = (
        in_range(owned(db, DailyLog, user_id), DailyLog, monday, sunday)
        .order_by(DailyLog.date.asc())
        .all()
    )
    weights = [(log.date, log.weight) for log in logs if log.weight is not None]
    sleeps = [log.sleep_hours for log in logs if log.sleep_hours is not None]
    steps = [log.steps for log in logs if log.steps is not None]

    meals_kcal: dict[date_type, int] = defaultdict(int)
    for meal in (
        in_range(owned(db, Meal, user_id), Meal, monday, sunday)
        .options(*_MEAL_LOAD)
        .all()
    ):
        kcal = _meal_calories(meal)
        if kcal is not None:
            meals_kcal[meal.date] += kcal
    nut = in_range(
        owned(db, DailyNutrition, user_id), DailyNutrition, monday, sunday
    ).all()
    proteins = [n.protein_g for n in nut if n.protein_g is not None]

    cal_target = st.calorie_target if st else None
    pro_target = st.protein_target if st else None

    return {
        "week_start": iso(monday),
        "week_end": iso(sunday),
        "distance_targets": {
            "run": _target("run", st.weekly_run_km if st else None),
            "bike": _target("bike", st.weekly_bike_km if st else None),
        },
        "disciplines": {
            "planned": planned,
            "done": sorted(done & set(planned)),
            "missed": sorted(set(planned) - done),
            "unplanned_done": sorted(done - set(planned)),
        },
        "by_discipline": by_discipline,
        "activities_unclassified": unclassified,
        "nutrition": {
            "days_with_calorie_data": len(meals_kcal),
            "mean_calories_kcal": (
                round(sum(meals_kcal.values()) / len(meals_kcal))
                if meals_kcal
                else None
            ),
            "calorie_target_kcal": cal_target,
            "days_at_or_under_calorie_target": (
                sum(1 for v in meals_kcal.values() if v <= cal_target)
                if cal_target
                else None
            ),
            "mean_protein_g": round(sum(proteins) / len(proteins), 1)
            if proteins
            else None,
            "protein_target_g": pro_target,
            "days_at_or_over_protein_target": (
                sum(1 for p in proteins if p >= pro_target) if pro_target else None
            ),
        },
        "wellness": {
            "mean_sleep_hours": round(sum(sleeps) / len(sleeps), 2) if sleeps else None,
            "nights_logged": len(sleeps),
            "mean_steps": round(sum(steps) / len(steps)) if steps else None,
            "days_stepped": len(steps),
            "weight_first_kg": weights[0][1] if weights else None,
            "weight_last_kg": weights[-1][1] if weights else None,
            "weight_change_kg": (
                round(weights[-1][1] - weights[0][1], 2) if len(weights) > 1 else None
            ),
        },
    }


# ── 4-5. activities ──────────────────────────────────────────────────────────


def list_activities(
    db: Session,
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    discipline: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Activities in a window, with the discipline resolved server-side."""
    if discipline is not None and discipline not in DISCIPLINE_BY_KEY:
        raise ToolError(
            f"Unknown discipline {discipline!r}. Known: {', '.join(DISCIPLINE_KEYS)}"
        )
    limit = clamp_limit(limit, 200)
    start, end = _window(start_date, end_date)
    # Activity.id as a tie-break: without it, rows within one day come back in
    # planner order, so the slice below cuts arbitrarily -- and differently on
    # SQLite vs Postgres.
    q = in_range(owned(db, Activity, user_id), Activity, start, end).order_by(
        Activity.date.desc(), Activity.id.desc()
    )
    # Discipline is computed, not stored, so it cannot be a SQL filter: fetch
    # the window, then filter. capped() bounds the fetch itself -- MAX_DAYS
    # alone does not, since one day can hold any number of activities.
    rows, window_truncated = capped(q, MAX_ROWS)
    out = []
    for act in rows:
        key = classify(act)
        if discipline is not None and key != discipline:
            continue
        out.append(
            {
                "id": act.id,
                "date": iso(act.date),
                "name": act.name,
                "discipline": key,
                "activity_type": getattr(act.activity_type, "value", act.activity_type),
                "time_of_day": getattr(act.time_of_day, "value", act.time_of_day),
                "duration_mins": act.duration_mins,
                "distance_km": act.distance_km,
                "calories_kcal": act.calories,
                "tags": act.tags,
                "notes": act.notes,
                # Whether this arrived from a device or was typed in.
                "source": act.source,
            }
        )
    truncated = window_truncated or len(out) > limit
    return {
        "start_date": iso(start),
        "end_date": iso(end),
        "activities": out[:limit],
        "truncated": truncated,
        "hint": (
            f"Showing {min(len(out), limit)} of at least {len(out)} matching "
            f"activities. Raise `limit` (max 200) or narrow the date range."
            if truncated
            else None
        ),
    }


def get_activity(db: Session, user_id: int, activity_id: int) -> dict[str, Any]:
    """One activity in full, including its exercise sets."""
    activity_id = _row_id(activity_id, "activity_id")
    act = owned(db, Activity, user_id).filter(Activity.id == activity_id).one_or_none()
    if act is None:
        raise ToolError(f"No activity {activity_id} for this account.")
    return {
        "id": act.id,
        "date": iso(act.date),
        "name": act.name,
        "discipline": classify(act),
        "activity_type": getattr(act.activity_type, "value", act.activity_type),
        "time_of_day": getattr(act.time_of_day, "value", act.time_of_day),
        "duration_mins": act.duration_mins,
        "distance_km": act.distance_km,
        "calories_kcal": act.calories,
        "tags": act.tags,
        "notes": act.notes,
        "source": act.source,
        "exercises": [
            {
                "name": ex.name,
                "notes": ex.notes,
                "sets": [
                    {
                        "set_number": st.set_number,
                        "weight_kg": st.weight_kg,
                        "reps": st.reps,
                        # Not every set is weight and reps: a plank is a
                        # duration, a treadmill interval is a distance and a
                        # duration. Omitting these read as an empty set.
                        "duration_seconds": st.duration_seconds,
                        # Metres in the column, kilometres on the wire, per the
                        # unit rule at the top of this file.
                        "distance_km": (
                            None
                            if st.distance_m is None
                            else round(st.distance_m / 1000, 3)
                        ),
                        # warmup | working | drop | failure | cooldown. Only the
                        # middle three are the work; a warm-up and a cool-down
                        # are not.
                        "set_type": st.set_type,
                        "rpe": st.rpe,
                    }
                    for st in sorted(ex.sets_detail, key=lambda x: x.set_number)
                ],
                # Present only on rows predating per-set logging, where the whole
                # exercise had one weight and reps was free text.
                "legacy_reps": ex.reps if not ex.sets_detail else None,
                "legacy_weight_kg": ex.weight_kg if not ex.sets_detail else None,
            }
            for ex in sorted(act.exercises, key=lambda e: e.position)
        ],
    }


def get_exercise_history(
    db: Session,
    user_id: int,
    exercise: str,
    limit: int = 10,
) -> dict[str, Any]:
    """How one movement has progressed, most recent session first.

    Matched by name against the shared catalogue, because that is what someone
    asks with ("how is my squat going") — but every *session* read goes through
    `owned()`, so the catalogue being communal never leaks the other account's
    training.

    Per session, by what a set of the movement is (`tracking_type`): for
    weight and reps, the heaviest working set, total volume and an estimated
    one-rep max (or best and total reps when every set was bodyweight); for
    reps only, best and total reps; for time, the longest hold and the total;
    for distance and time, the longest distance and the totals. The estimate is
    Epley (w x (1 + reps/30)), which is
    reasonable up to about ten reps and increasingly optimistic beyond that --
    it is a trend line, not a number to load a bar with.
    """
    name = (exercise or "").strip()
    if not name:
        raise ToolError("exercise name is required")

    entry = (
        shared(db, ExerciseCatalog)
        .filter(ExerciseCatalog.name.ilike(f"%{name}%"))
        .order_by(ExerciseCatalog.name)
        .first()
    )
    if entry is None:
        return {
            "exercise": name,
            "found": False,
            "sessions": [],
            "note": "No exercise in the library matches that name.",
        }

    rows = (
        owned(db, Activity, user_id)
        .join(Exercise, Exercise.activity_id == Activity.id)
        .filter(Exercise.catalog_id == entry.id)
        .options(selectinload(Activity.exercises).selectinload(Exercise.sets_detail))
        .order_by(Activity.date.desc())
        .limit(clamp_limit(limit, 100))
        .all()
    )

    # What "progress" means depends on what a set of this movement IS. Top set
    # and estimated 1RM are weight-and-reps arithmetic; for a plank or a row
    # interval they are meaningless, and returning nothing for those reads as
    # "you have never done this" -- which is what this did until a timed
    # movement was actually logged and asked about.
    kind = entry.tracking_type or "weight_reps"
    summarise = _HISTORY_SUMMARIES.get(kind, _weight_reps_summary)
    sessions = []
    for act in rows:
        for ex in act.exercises:
            if ex.catalog_id != entry.id:
                continue
            work = [
                st for st in ex.sets_detail if st.set_type not in ("warmup", "cooldown")
            ]
            summary = summarise(work)
            if summary is None:
                continue
            sessions.append({"date": iso(act.date), **summary, "notes": ex.notes})

    return {
        "exercise": entry.name,
        "found": True,
        "tracking_type": kind,
        "video_url": entry.video_url,
        "sessions": sessions,
    }


def _weight_reps_summary(work: list) -> dict[str, Any] | None:
    """Heaviest set, volume and Epley 1RM -- or, all bodyweight, the best reps.

    A blank weight on a weight-and-reps movement reads as bodyweight (that is
    why pull-ups stay `weight_reps`), so a set with reps and no weight is work,
    not noise. It just has no volume and no 1RM.
    """
    work = [st for st in work if st.reps]
    if not work:
        return None
    top = max(work, key=lambda st: (st.weight_kg or 0, st.reps or 0))
    out: dict[str, Any] = {
        "sets": len(work),
        "top_set": {"weight_kg": top.weight_kg, "reps": top.reps},
    }
    if top.weight_kg:
        out["volume_kg"] = round(
            sum((st.weight_kg or 0) * (st.reps or 0) for st in work), 1
        )
        out["estimated_1rm_kg"] = round(top.weight_kg * (1 + top.reps / 30), 1)
    else:
        out["total_reps"] = sum(st.reps for st in work)
    return out


def _reps_summary(work: list) -> dict[str, Any] | None:
    reps = [st.reps for st in work if st.reps]
    if not reps:
        return None
    return {"sets": len(reps), "best_reps": max(reps), "total_reps": sum(reps)}


def _time_summary(work: list) -> dict[str, Any] | None:
    secs = [st.duration_seconds for st in work if st.duration_seconds]
    if not secs:
        return None
    return {
        "sets": len(secs),
        "longest_seconds": max(secs),
        "total_seconds": sum(secs),
    }


def _distance_time_summary(work: list) -> dict[str, Any] | None:
    work = [st for st in work if st.distance_m or st.duration_seconds]
    if not work:
        return None
    out: dict[str, Any] = {"sets": len(work)}
    dist = [st.distance_m for st in work if st.distance_m]
    secs = [st.duration_seconds for st in work if st.duration_seconds]
    if dist:
        out["longest_m"] = max(dist)
        out["total_m"] = round(sum(dist), 1)
    if secs:
        out["total_seconds"] = sum(secs)
    return out


_HISTORY_SUMMARIES = {
    "weight_reps": _weight_reps_summary,
    "reps": _reps_summary,
    "time": _time_summary,
    "distance_time": _distance_time_summary,
}


# ── 6. measurements ──────────────────────────────────────────────────────────


def get_measurements(
    db: Session,
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    latest_only: bool = False,
) -> dict[str, Any]:
    """Body measurements, with the change since the previous entry.

    Every field is centimetres and shares one validation range (10-200 cm), so
    an implausible-looking value is data, not a bug.
    """
    q = owned(db, BodyMeasurement, user_id).order_by(
        BodyMeasurement.date.desc(), BodyMeasurement.id.desc()
    )
    truncated = False
    if latest_only:
        # Two rows, not one: the second is what change_since_previous_cm is
        # measured against.
        rows = q.limit(2).all()
    else:
        # default_days must not exceed MAX_DAYS, or the zero-argument call --
        # the first one a model makes -- raises before it queries anything.
        start, end = _window(start_date, end_date, default_days=MAX_DAYS)
        rows, truncated = capped(in_range(q, BodyMeasurement, start, end), 60)

    def _fields(m: BodyMeasurement) -> dict[str, Any]:
        return {f"{f}_cm": getattr(m, f) for f in MEASUREMENT_FIELDS}

    entries = []
    for i, m in enumerate(rows):
        entry = {"date": iso(m.date), **_fields(m), "notes": m.notes}
        nxt = rows[i + 1] if i + 1 < len(rows) else None
        if nxt is not None:
            entry["change_since_previous_cm"] = {
                f"{f}_cm": round(getattr(m, f) - getattr(nxt, f), 2)
                for f in MEASUREMENT_FIELDS
                if getattr(m, f) is not None and getattr(nxt, f) is not None
            }
            entry["previous_date"] = iso(nxt.date)
        entries.append(entry)

    return {
        "entries": entries[:1] if latest_only else entries,
        "truncated": truncated,
        "_units": "all measurement fields are centimetres (valid range 10-200)",
    }


# ── 7. meals ─────────────────────────────────────────────────────────────────


def get_meals(
    db: Session,
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Meals with their calories and constituent foods.

    Photos and stored AI analysis are deliberately omitted: the photo is not
    fetchable from this service, and a stale analysis string is noise.
    """
    start, end = _window(start_date, end_date)
    limit = clamp_limit(limit, 200)
    # Meal.time is nullable, and SQLite sorts NULLs first while Postgres sorts
    # them last -- untimed meals would otherwise move between backends.
    q = (
        in_range(owned(db, Meal, user_id), Meal, start, end)
        .options(*_MEAL_LOAD)
        .order_by(Meal.date.desc(), Meal.time.asc().nullslast(), Meal.id.asc())
    )
    rows, truncated = capped(q, limit)
    return {
        "start_date": iso(start),
        "end_date": iso(end),
        "meals": [
            {
                "id": m.id,
                "date": iso(m.date),
                "label": m.label,
                "time": m.time,
                "calories_kcal": _meal_calories(m),
                "calories_are_computed": m.calories is None,
                # This meal's share of the day's macros, if it was logged per
                # meal; null means not broken out, not zero.
                "protein_g": m.protein_g,
                "carbs_g": m.carbs_g,
                "fat_g": m.fat_g,
                "description": m.description,
                "food_items": [
                    {
                        "name": link.food_item.name,
                        "brand": link.food_item.brand,
                        "quantity": link.quantity,
                        "serving": (
                            f"{link.food_item.serving_size:g} "
                            f"{link.food_item.serving_unit}"
                        ),
                        "calories_kcal": link.food_item.calories,
                        "protein_g": link.food_item.protein_g,
                    }
                    # The same soft-delete filter _meal_calories applies. A
                    # relationship traversal carries no deleted_at filter of its
                    # own, and fixing only the arithmetic left a deleted food
                    # listed while excluding it from the total -- worse than
                    # either alone, because the numbers stop adding up.
                    for link in m.food_items
                    if link.food_item is not None and link.food_item.deleted_at is None
                ],
            }
            for m in rows
        ],
        "truncated": truncated,
    }


# ── 8. training ──────────────────────────────────────────────────────────────


def get_training_plan(
    db: Session, user_id: int, plan_id: int | None = None
) -> dict[str, Any]:
    """The active race plan (or a named one): weeks, progress, what's next."""
    q = owned(db, TrainingPlan, user_id)
    if plan_id is not None:
        plan = q.filter(TrainingPlan.id == _row_id(plan_id, "plan_id")).one_or_none()
        if plan is None:
            # Distinct from "no active plan": saying that for a bad id would
            # have the model tell the user they have no plan when they do.
            raise ToolError(f"No training plan {plan_id} for this account.")
    else:
        # `== TrainingPlanStatus.ACTIVE`, never `== "active"`. SQLAlchemy's Enum
        # persists the member NAME, so the stored value is "ACTIVE" and a
        # lowercase comparison matches zero rows -- silently, since "no plan" is
        # a legitimate answer. The app filters the same way (training.py:416).
        plan = (
            q.filter(TrainingPlan.status == TrainingPlanStatus.ACTIVE)
            .order_by(TrainingPlan.created_at.desc())
            .first()
        )
        if plan is None:
            return {"plan": None, "note": "No active training plan."}

    # `plan.id` came from an owned() query above, which is what makes this safe.
    workouts = (
        children_of(db, PlannedWorkout, PlannedWorkout.plan_id, plan.id)
        .order_by(PlannedWorkout.date.asc())
        .all()
    )
    today = local_today()
    by_week: dict[int, dict[str, Any]] = {}
    for w in workouts:
        slot = by_week.setdefault(
            w.week_number,
            {"week": w.week_number, "planned": 0, "completed": 0, "target_km": 0.0},
        )
        slot["planned"] += 1
        slot["completed"] += 1 if w.completed else 0
        slot["target_km"] += w.target_distance_km or 0.0
    for slot in by_week.values():
        slot["target_km"] = round(slot["target_km"], 3)

    upcoming = [
        {
            "date": iso(w.date),
            "week": w.week_number,
            "workout_type": w.workout_type,
            "description": w.description,
            "target_distance_km": w.target_distance_km,
            "target_pace": w.target_pace_description,
            "completed": bool(w.completed),
        }
        for w in workouts
        if today <= w.date < today + timedelta(days=7)
    ]

    return {
        "plan": {
            "id": plan.id,
            "name": plan.plan_display_name or plan.plan_name,
            "status": getattr(plan.status, "value", plan.status),
            "race_date": iso(plan.race_date),
            "race_distance_km": plan.race_distance_km,
            "start_date": iso(plan.start_date),
            "days_to_race": (plan.race_date - today).days,
        },
        "weeks": [by_week[k] for k in sorted(by_week)],
        "next_7_days": upcoming,
    }


#: Registered by mcp_server/server.py. Kept here so the catalogue and the
#: implementations cannot drift apart.
# ── Write tools ──────────────────────────────────────────────────────────────
#
# Everything below changes data, and all of it goes through `app.planning` --
# the same module the REST API uses, so the rules cannot drift between the two.
# Nothing here commits: `server.py` commits once per call for a write tool, and
# rolls back on exception, so no tool can lose a write by forgetting.
#
# The line these tools do not cross: **plans, not history.** No logged workout,
# daily log, meal or measurement is writable. An assistant should be able to
# change what you intend to do, not what the record says you did.
#
# Arguments are restricted to builtins (`str`, `int`, `float`, `bool`,
# `list[str]`, `dict[str, Any]`). `server.py` copies annotation *strings* onto a
# handler in its own module, so anything needing an import that server.py lacks
# is a NameError at container boot -- which CI cannot catch, because it never
# installs the MCP dependency set.


def _entry_or_error(db: Session, user_id: int, name: str) -> ExerciseCatalog:
    """Find a movement by name, or say so in a way a model can act on."""
    clean = (name or "").strip()
    if not clean:
        raise ToolError("exercise name is required")
    entry = planning.catalog_by_name(db, user_id, clean)
    if entry is None:
        raise ToolError(
            f"No exercise called {clean!r} in the library. "
            "Use create_exercise to add it, or list_exercises to see what exists."
        )
    return entry


def _catalog_dict(entry: ExerciseCatalog) -> dict[str, Any]:
    return {
        "name": entry.name,
        "muscle_group": entry.muscle_group,
        "video_url": entry.video_url,
        "notes": entry.notes,
        "tracking_type": entry.tracking_type,
        "archived": entry.is_archived,
        "shared_with_household": entry.user_id is None,
    }


def list_exercises(
    db: Session, user_id: int, query: str | None = None, include_archived: bool = False
) -> dict[str, Any]:
    """The shared exercise library, optionally filtered by name."""
    rows = planning.search_catalog(
        db, user_id, query, include_archived=include_archived, limit=MAX_ROWS
    )
    return {"count": len(rows), "exercises": [_catalog_dict(e) for e in rows]}


def create_exercise(
    db: Session,
    user_id: int,
    name: str,
    muscle_group: str | None = None,
    video_url: str | None = None,
    notes: str | None = None,
    tracking_type: str | None = None,
) -> dict[str, Any]:
    """Add a movement to the exercise library.

    The library is **shared by everyone on this install** -- what you add here,
    the other account sees. Adding something that already exists is an error
    rather than a second copy; if it was archived, this brings it back.

    `notes` is how to perform the movement, not how a session went.

    `tracking_type` decides what the logger asks for, and getting it right is
    the difference between a plank logged as a duration and a plank logged as
    "0 kg x 10":

    * `weight_reps` (the default) -- weight and reps. Keep this for pull-ups,
      dips and push-ups too: a blank weight already reads as bodyweight, and
      people load those.
    * `reps` -- reps only, for movements nobody puts a plate on.
    * `time` -- a held or paced set: planks, stretches, skipping.
    * `distance_time` -- a machine or a swim: how far and how long.
    """
    try:
        entry, revived = planning.create_catalog_entry(
            db,
            user_id,
            name=name,
            muscle_group=muscle_group,
            video_url=video_url,
            notes=notes,
            tracking_type=tracking_type,
        )
    except planning.PlanningError as exc:
        raise ToolError(str(exc)) from None
    return {
        "created": not revived,
        "restored_from_archive": revived,
        **_catalog_dict(entry),
    }


def update_exercise(
    db: Session,
    user_id: int,
    name: str,
    new_name: str | None = None,
    muscle_group: str | None = None,
    video_url: str | None = None,
    notes: str | None = None,
    tracking_type: str | None = None,
) -> dict[str, Any]:
    """Change a movement in the shared library, found by its current name.

    Only the fields given are changed -- adding a video link leaves the form
    notes alone. This edits the entry **for everyone on this install**. Past
    workouts keep the name they were logged with, so a rename does not rewrite
    history.
    """
    entry = _entry_or_error(db, user_id, name)
    try:
        planning.update_catalog_entry(
            db,
            entry,
            user_id,
            name=new_name,
            muscle_group=muscle_group,
            video_url=video_url,
            notes=notes,
            tracking_type=tracking_type,
        )
    except planning.PlanningError as exc:
        raise ToolError(str(exc)) from None
    return {"updated": True, **_catalog_dict(entry)}


def archive_exercise(db: Session, user_id: int, name: str) -> dict[str, Any]:
    """Hide a movement from the exercise picker.

    Nothing is deleted: past workouts that used it are untouched and still read
    correctly, and `create_exercise` with the same name brings it back. It
    disappears for everyone on this install, not just you.
    """
    entry = _entry_or_error(db, user_id, name)
    planning.archive_catalog_entry(entry)
    return {"archived": True, **_catalog_dict(entry)}


def _routine_dict(routine: WorkoutTemplate) -> dict[str, Any]:
    return {
        "name": routine.name,
        "default_duration_mins": routine.default_duration_mins,
        "exercises": [
            {
                "name": e.name,
                "target_sets": e.target_sets,
                "target_reps": e.target_reps,
                "target_weight_kg": e.target_weight_kg,
                "notes": e.notes,
            }
            for e in sorted(routine.exercises, key=lambda e: e.position)
        ],
    }


def list_routines(db: Session, user_id: int) -> dict[str, Any]:
    """The saved workouts for this account.

    Unlike the exercise library, routines are **yours alone** -- the other
    account has its own. Read this before editing one, so a change replaces the
    movements you meant rather than the ones you remember.
    """
    rows = (
        owned(db, WorkoutTemplate, user_id)
        .options(selectinload(WorkoutTemplate.exercises))
        .order_by(WorkoutTemplate.name)
        .all()
    )
    return {"count": len(rows), "routines": [_routine_dict(r) for r in rows]}


def save_routine(
    db: Session,
    user_id: int,
    name: str,
    exercises: list[dict[str, Any]] | None = None,
    default_duration_mins: int | None = None,
) -> dict[str, Any]:
    """Create a routine, or update the one with this name.

    `exercises` is a list of objects, in the order they should be performed:

        {"name": "Barbell Bench Press",   # required, must be in the library
         "target_sets": 3,                # optional, 1-100
         "target_reps": 5,                # optional, 1-1000
         "target_weight_kg": 60,          # optional, kilograms
         "notes": "pause at the chest"}   # optional

    **Omitting `exercises` leaves the movements untouched** -- use that to
    rename a routine or change its length. Passing `[]` empties it deliberately.
    Passing a list **replaces** every movement, so include the ones you are
    keeping; call list_routines first if you are unsure what is in it.

    Targets here are intentions. They are never written into a logged set, so
    "did I hit my target" stays a real question.
    """
    routine = planning.routine_by_name(db, user_id, name)
    if exercises is not None:
        if isinstance(exercises, dict):
            # Iterating a dict yields its KEYS, so without this the error names
            # a field rather than the shape: "got 'name'".
            raise ToolError(
                "`exercises` must be a list of objects, not a single object. "
                'For one movement pass [{"name": "..."}].'
            )
        for item in exercises:
            if not isinstance(item, dict):
                raise ToolError(
                    f"Each exercise must be an object with a 'name', got {item!r}"
                )
            # Resolve against the library so a typo is caught here rather than
            # becoming a movement nothing can look up.
            raw_name = item.get("name")
            if raw_name is not None and not isinstance(raw_name, str):
                # `dict[str, Any]` puts no type on the value, so this is
                # reachable. Without the check it is an AttributeError, which
                # `_register` reports as a generic "unexpected error" -- telling
                # the model nothing, so it retries the same shape.
                raise ToolError(
                    f"Each exercise's 'name' must be text, got {type(raw_name).__name__}"
                )
            movement = (raw_name or "").strip()
            if not movement:
                raise ToolError("Each exercise needs a 'name'")
            entry = planning.catalog_by_name(db, user_id, movement)
            if entry is None:
                raise ToolError(
                    f"No exercise called {movement!r} in the library. "
                    "Add it with create_exercise first, or use list_exercises "
                    "to find the right name."
                )
            item["name"] = entry.name
            item["catalog_id"] = entry.id
    try:
        routine = planning.save_routine(
            db,
            user_id,
            name=name,
            exercises=exercises,
            default_duration_mins=default_duration_mins,
            routine=routine,
        )
    except planning.PlanningError as exc:
        raise ToolError(str(exc)) from None
    db.flush()
    db.refresh(routine)
    return {"saved": True, **_routine_dict(routine)}


#: Each tool may only clear what it can set. Sharing one set between them let
#: `set_targets(clear=["weekly_run_km"])` succeed, which its own description
#: says it does not touch -- and a tool that quietly does more than it claims is
#: worse than one that refuses.
_DAILY_TARGETS = frozenset({"step_target", "calorie_target", "protein_target"})
_WEEKLY_FIELDS = frozenset({"weekly_run_km", "weekly_bike_km", "weekly_disciplines"})


def _apply(
    db: Session,
    user_id: int,
    supplied: dict[str, Any],
    clear: list[str] | None,
    clearable: frozenset[str],
) -> dict[str, Any]:
    """Shared tail of the two target tools."""
    if clear:
        unknown = [f for f in clear if f not in clearable]
        if unknown:
            raise ToolError(
                f"Cannot clear {', '.join(unknown)} here. "
                f"This tool can clear: {', '.join(sorted(clearable))}"
            )
        # Applied before the supplied values are read, so naming a field in both
        # is a contradiction rather than a silent discard: setting 9000 and
        # clearing the same field used to report `changed: []` and drop the
        # 9000 with no explanation.
        conflict = [f for f in clear if f in supplied]
        if conflict:
            raise ToolError(
                f"Cannot both set and clear {', '.join(conflict)}. Pick one."
            )
        for field in clear:
            supplied[field] = None
    settings = planning.get_or_create_settings(db, user_id)
    try:
        changed = planning.apply_targets(settings, supplied)
    except planning.PlanningError as exc:
        raise ToolError(str(exc)) from None
    db.flush()
    return {
        "changed": changed,
        "targets": {
            "step_target": settings.step_target,
            "calorie_target": settings.calorie_target,
            "protein_target": settings.protein_target,
        },
        "weekly_plan": {
            "run_km": settings.weekly_run_km,
            "bike_km": settings.weekly_bike_km,
            "disciplines": parse_plan(settings.weekly_disciplines),
        },
    }


def set_targets(
    db: Session,
    user_id: int,
    step_target: int | None = None,
    calorie_target: int | None = None,
    protein_target: int | None = None,
    clear: list[str] | None = None,
) -> dict[str, Any]:
    """Set the daily targets shown on the dashboard.

    Only the ones you pass change; the others are left exactly as they are. To
    remove a target, name it in `clear` (for example `["protein_target"]`) --
    passing null does nothing, because an omitted argument and a null one look
    identical by the time this runs.

    Calories and protein are daily intake goals; steps is a daily count. Each
    draws a target line on its chart.
    """
    supplied: dict[str, Any] = {}
    if step_target is not None:
        supplied["step_target"] = step_target
    if calorie_target is not None:
        supplied["calorie_target"] = calorie_target
    if protein_target is not None:
        supplied["protein_target"] = protein_target
    if not supplied and not clear:
        raise ToolError("Nothing to set. Pass a target, or name one in `clear`.")
    return _apply(db, user_id, supplied, clear, _DAILY_TARGETS)


def set_weekly_plan(
    db: Session,
    user_id: int,
    run_km: float | None = None,
    bike_km: float | None = None,
    disciplines: list[str] | None = None,
    clear: list[str] | None = None,
) -> dict[str, Any]:
    """Set the weekly training plan shown on the dashboard.

    `run_km` and `bike_km` are weekly distance goals in **kilometres**.
    `disciplines` is the list you intend to touch in a week, each either done or
    not -- valid keys are: calisthenics, stretch, swim, hike, bike, run,
    strength. An unknown key is refused rather than silently dropped.

    Only what you pass changes. To remove part of the plan, name it in `clear`
    (`["weekly_run_km"]`, `["weekly_disciplines"]`).
    """
    supplied: dict[str, Any] = {}
    if run_km is not None:
        supplied["weekly_run_km"] = run_km
    if bike_km is not None:
        supplied["weekly_bike_km"] = bike_km
    if disciplines is not None:
        try:
            supplied["weekly_disciplines"] = planning.clean_disciplines(disciplines)
        except planning.PlanningError as exc:
            raise ToolError(str(exc)) from None
    if not supplied and not clear:
        raise ToolError("Nothing to set. Pass a value, or name one in `clear`.")
    return _apply(db, user_id, supplied, clear, _WEEKLY_FIELDS)


def log_day_nutrition(
    db: Session,
    user_id: int,
    date: str,
    breakfast_kcal: float | None = None,
    lunch_kcal: float | None = None,
    dinner_kcal: float | None = None,
    snack_kcal: float | None = None,
    protein_g: float | None = None,
    carbs_g: float | None = None,
    fat_g: float | None = None,
    mode: str = "replace",
) -> dict[str, Any]:
    """Log one day's calories per meal and the day's protein/carbs/fat.

    Usually read off a screenshot of another food tracker (MyFitnessPal's Diary
    or Nutrition screen). Leave a field out to leave it unchanged; nothing is
    ever deleted. An existing meal total is replaced, not added to. A meal with
    several entries, or with itemised foods, is skipped and reported.
    """
    try:
        day = intake_log.parse_day(date)
        return intake_log.log_day(
            db,
            user_id,
            day,
            meals={
                "Breakfast": breakfast_kcal,
                "Lunch": lunch_kcal,
                "Dinner": dinner_kcal,
                "Snack": snack_kcal,
            },
            protein_g=protein_g,
            carbs_g=carbs_g,
            fat_g=fat_g,
            mode=mode,
        )
    except intake_log.IntakeError as exc:
        raise ToolError(str(exc)) from None


def log_meal(
    db: Session,
    user_id: int,
    date: str,
    meal: str,
    kcal: float | None = None,
    protein_g: float | None = None,
    carbs_g: float | None = None,
    fat_g: float | None = None,
    mode: str = "replace",
) -> dict[str, Any]:
    """Log one meal's calories and macros; the day's totals move to match.

    Other meals are never touched: the day's protein/carbs/fat change by
    exactly this meal's difference, so logging lunch twice replaces lunch.
    """
    try:
        day = intake_log.parse_day(date)
        return intake_log.log_meal(
            db,
            user_id,
            day,
            meal,
            kcal=kcal,
            protein_g=protein_g,
            carbs_g=carbs_g,
            fat_g=fat_g,
            mode=mode,
        )
    except intake_log.IntakeError as exc:
        raise ToolError(str(exc)) from None


def log_weight(
    db: Session,
    user_id: int,
    date: str,
    weight_kg: float | None = None,
    weight_lb: float | None = None,
) -> dict[str, Any]:
    """Set one day's body weight. Give weight_kg or weight_lb, whichever the
    user said; it is stored in kilograms. Replaces that day's weight."""
    try:
        day = intake_log.parse_day(date)
        return history_log.log_weight(
            db, user_id, day, weight_kg=weight_kg, weight_lb=weight_lb
        )
    except (intake_log.IntakeError, history_log.HistoryError) as exc:
        raise ToolError(str(exc)) from None


def log_workout(
    db: Session,
    user_id: int,
    date: str,
    name: str,
    activity_type: str = "strength",
    exercises: list[dict[str, Any]] | None = None,
    duration_mins: int | None = None,
    time_of_day: str | None = None,
    notes: str | None = None,
    allow_duplicate: bool = False,
) -> dict[str, Any]:
    """Add one finished session with its exercises and sets. Never edits one.

    Each exercise is {"name", "notes"?, "sets"?: [{"reps"?, "weight_kg"? or
    "weight_lb"?, "duration_seconds"?, "distance_m"?, "set_type"?, "rpe"?,
    "notes"?}]}. Weight in whichever unit the user said; stored in kg. Leave
    `sets` out to record only that the movement was done.
    """
    try:
        day = intake_log.parse_day(date)
        return history_log.log_workout(
            db,
            user_id,
            day,
            name,
            activity_type=activity_type,
            exercises=exercises,
            duration_mins=duration_mins,
            time_of_day=time_of_day,
            notes=notes,
            allow_duplicate=allow_duplicate,
        )
    except (intake_log.IntakeError, history_log.HistoryError) as exc:
        raise ToolError(str(exc)) from None


def search_foods(
    db: Session, user_id: int, query: str, include_online: bool = True
) -> dict[str, Any]:
    """Look a food up: your saved foods first, then USDA and Open Food Facts.

    Library foods carry their own serving size. Online results are per 100 g.
    """
    try:
        saved = food_library.search(db, user_id, query)
    except food_library.FoodError as exc:
        raise ToolError(str(exc)) from None
    online: list[dict[str, Any]] = []
    online_note = None
    if include_online:
        # The tool runs in a worker thread with no event loop, so the async
        # client gets one of its own. Failures inside are already swallowed to
        # [] by food_search (and logged) -- a lookup outage must not fail a
        # question the saved library can answer.
        import asyncio

        from app.food_search import search_external

        try:
            online = asyncio.run(search_external(query, limit=8))
        except Exception:  # noqa: BLE001 -- never let the network fail the tool
            logger.warning("online food search failed", exc_info=True)
            online = []
        if not online:
            online_note = (
                "No online results (none found, or the lookup is unavailable)."
            )
    return {
        "saved": [food_library.food_dict(f, user_id) for f in saved],
        "online": [
            {
                "name": r.get("name"),
                "brand": r.get("brand"),
                "per": "100 g",
                "calories_kcal": r.get("calories"),
                "protein_g": r.get("protein_g"),
                "carbs_g": r.get("carbs_g"),
                "fat_g": r.get("fat_g"),
                "fiber_g": r.get("fiber_g"),
                "source": r.get("source"),
            }
            for r in online
        ],
        **({"online_note": online_note} if online_note else {}),
    }


def save_food(
    db: Session,
    user_id: int,
    name: str,
    serving_size: float,
    serving_unit: str,
    calories: float,
    brand: str | None = None,
    category: str | None = None,
    protein_g: float | None = None,
    carbs_g: float | None = None,
    fat_g: float | None = None,
    fiber_g: float | None = None,
    notes: str | None = None,
    private: bool = False,
) -> dict[str, Any]:
    """Save a food to the library, or update yours with the same name and brand.

    Numbers are PER SERVING as defined by `serving_size` + `serving_unit`
    (e.g. 46 g, or 1 bowl). Saving again replaces every field, so pass them all.
    """
    try:
        food, created = food_library.save(
            db,
            user_id,
            name=name,
            serving_size=serving_size,
            serving_unit=serving_unit,
            calories=calories,
            brand=brand,
            category=category,
            protein_g=protein_g,
            carbs_g=carbs_g,
            fat_g=fat_g,
            fiber_g=fiber_g,
            notes=notes,
            private=private,
        )
    except food_library.FoodError as exc:
        raise ToolError(str(exc)) from None
    return {"created": created, **food_library.food_dict(food, user_id)}


# ── Challenges ───────────────────────────────────────────────────────────────


def get_challenge(db: Session, user_id: int, name: str | None = None) -> dict[str, Any]:
    """This account's challenge: today's day, its targets, and every day's progress.

    Without `name`, the one running today (else the next to start, else the
    last one). Progress is computed from logged sessions; nothing is ticked off
    separately.
    """
    today = local_today()
    if name:
        ch = challenges.challenge_by_name(db, user_id, name)
        if ch is None:
            raise ToolError(f"No challenge called {name!r}.")
    else:
        ch = challenges.current_challenge(db, user_id, today)
        if ch is None:
            return {"today": today.isoformat(), "challenge": None}
    data = challenges.progress(db, ch, today)
    today_entry = None
    if data["today_day"]:
        today_entry = data["days"][data["today_day"] - 1]
    return {"today": today.isoformat(), "today_plan": today_entry, "challenge": data}


def save_challenge(
    db: Session,
    user_id: int,
    name: str,
    start_date: str | None = None,
    length_days: int | None = None,
    rest_days: list[int] | None = None,
    days: list[dict[str, Any]] | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Create a challenge, or update the one with this name.

    `days` is [{"day": 1, "targets": [{"name": "Push-up", "reps": 20},
    {"name": "Plank", "seconds": 60}]}, ...]. Targets are day totals. Passing
    `days` replaces every target; omitting it leaves them alone.
    """
    start = None
    if start_date is not None:
        # Not intake_log.parse_day: that refuses future dates, which is right
        # for logging what happened and wrong for a plan that starts Monday.
        try:
            start = date_type.fromisoformat(str(start_date).strip())
        except ValueError:
            raise ToolError(
                f"start_date must be YYYY-MM-DD, got {start_date!r}"
            ) from None
    existing = challenges.challenge_by_name(db, user_id, name)
    try:
        ch = challenges.save_challenge(
            db,
            user_id,
            name=name,
            start_date=start,
            length_days=length_days,
            rest_days=rest_days,
            days=days,
            notes=notes,
            challenge=existing,
        )
    except challenges.ChallengeError as exc:
        raise ToolError(str(exc)) from None
    data = challenges.progress(db, ch, local_today())
    return {
        "saved": True,
        "created": existing is None,
        "id": data["id"],
        "name": data["name"],
        "start_date": data["start_date"],
        "end_date": data["end_date"],
        "rest_days": data["rest_days"],
        "days_with_targets": len({d["day"] for d in data["days"] if d["targets"]}),
    }


TOOLS = {
    "get_profile": get_profile,
    "get_daily_summary": get_daily_summary,
    "get_weekly_review": get_weekly_review,
    "list_activities": list_activities,
    "get_activity": get_activity,
    "get_exercise_history": get_exercise_history,
    "get_measurements": get_measurements,
    "get_meals": get_meals,
    "get_training_plan": get_training_plan,
    "get_challenge": get_challenge,
    "list_exercises": list_exercises,
    "list_routines": list_routines,
    "search_foods": search_foods,
    # ── writes ──
    "create_exercise": create_exercise,
    "update_exercise": update_exercise,
    "archive_exercise": archive_exercise,
    "save_routine": save_routine,
    "save_challenge": save_challenge,
    "set_targets": set_targets,
    "set_weekly_plan": set_weekly_plan,
    "log_day_nutrition": log_day_nutrition,
    "log_meal": log_meal,
    "log_weight": log_weight,
    "log_workout": log_workout,
    "save_food": save_food,
}

#: Read-only tools that leave this server: `search_foods` queries USDA and Open
#: Food Facts. Every other read is answered from the database alone. Drives the
#: `openWorldHint` annotation in `server.py`, which a client may use to decide
#: whether a call needs confirmation or can be retried freely.
OPEN_WORLD_TOOLS: frozenset[str] = frozenset({"search_foods"})

#: The tools that change data. Drives three things in `server.py`: the
#: `askesis:write` scope check, the commit, and the write rate limit. A tool
#: missing from here would be callable with a read-only token AND would silently
#: lose its write, so the set is the single place that fact is recorded.
WRITE_TOOLS: frozenset[str] = frozenset(
    {
        "create_exercise",
        "update_exercise",
        "archive_exercise",
        "save_routine",
        "save_challenge",
        "set_targets",
        "set_weekly_plan",
        "log_day_nutrition",
        "log_meal",
        "log_weight",
        "log_workout",
        "save_food",
    }
)
