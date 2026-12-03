"""Day-by-day challenges: the plan, and how far each day has got.

Plain SQLAlchemy, no FastAPI, for the same reason as `planning.py`: the MCP
connector writes challenges ("make me a 30-day plan") and may not import the
routers. Both callers translate `ChallengeError` -- the routers to 400/409,
the tools to `ToolError` -- and keep its text, which is written to be read.

**Completion is derived, never stored.** A day is met when the sessions logged
on that date add up to its targets. Targets are day totals: 40 squats is met
by 2x20 or by four sets of 10 across the day, a 90 s plank by 3x30 s. A
movement logged with no sets at all ("did it, don't remember the numbers")
counts as met -- the same rule `log_workout` follows, where leaving `sets` out
records that the movement was done.

This module never reads `data_shares`. Who may see whose challenge is the
router's decision; the MCP role cannot read that table, by design.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app import planning
from app.models import Activity, Challenge, ChallengeTarget, Exercise, ExerciseCatalog

MAX_LENGTH_DAYS = 366
MAX_TARGETS_PER_DAY = 30
MAX_TARGET_REPS = 10_000
MAX_TARGET_SECONDS = 36_000  # ten hours: a bound, not a suggestion
MAX_NOTES = 2000
MAX_TARGET_NOTES = 255

#: Sets that are the work itself. Warm-ups and cool-downs do not count toward
#: a target, matching how volume is counted everywhere else.
_NOT_WORK = frozenset({"warmup", "cooldown"})


class ChallengeError(ValueError):
    def __init__(self, message: str, *, conflict: bool = False) -> None:
        super().__init__(message)
        self.conflict = conflict


# ── Reading the plan ─────────────────────────────────────────────────────────


def parse_rest_days(raw: str | None) -> set[int]:
    if not raw:
        return set()
    out: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            out.add(int(part))
    return out


def day_date(challenge: Challenge, day_number: int) -> date:
    return challenge.start_date + timedelta(days=day_number - 1)


def day_number_on(challenge: Challenge, on: date) -> int | None:
    """1-based day of the challenge `on` falls in, or None outside it."""
    n = (on - challenge.start_date).days + 1
    return n if 1 <= n <= challenge.length_days else None


def owned_challenges(db: Session, user_id: int):
    return db.query(Challenge).filter(Challenge.user_id == user_id)


def challenge_by_name(db: Session, user_id: int, name: str) -> Challenge | None:
    return (
        owned_challenges(db, user_id)
        .filter(func.lower(Challenge.name) == name.strip().lower())
        .order_by(Challenge.id)
        .first()
    )


def current_challenge(db: Session, user_id: int, today: date) -> Challenge | None:
    """The challenge to show for this account today.

    The one running today; failing that the next to start; failing that the
    most recently finished, so a finished challenge still shows its result.
    """
    rows = (
        owned_challenges(db, user_id)
        .options(selectinload(Challenge.targets))
        .order_by(Challenge.start_date.desc(), Challenge.id.desc())
        .all()
    )
    running = [c for c in rows if day_number_on(c, today) is not None]
    if running:
        return running[0]
    upcoming = sorted(
        (c for c in rows if c.start_date > today), key=lambda c: c.start_date
    )
    if upcoming:
        return upcoming[0]
    return rows[0] if rows else None


# ── Writing the plan ─────────────────────────────────────────────────────────


def _int_in(value: Any, low: int, high: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChallengeError(f"{field} must be a whole number, got {value!r}")
    if isinstance(value, float) and not value.is_integer():
        raise ChallengeError(f"{field} must be a whole number, got {value!r}")
    value = int(value)
    if not low <= value <= high:
        raise ChallengeError(f"{field} must be between {low} and {high}, got {value}")
    return value


def _clean_rest_days(values: Any, length_days: int) -> str | None:
    if values is None:
        return None
    if isinstance(values, str):
        values = [v for v in values.split(",") if v.strip()]
        try:
            values = [int(v) for v in values]
        except ValueError:
            raise ChallengeError(
                "rest_days must be a list of day numbers, e.g. [7, 14]"
            ) from None
    if not isinstance(values, (list, tuple)):
        raise ChallengeError("rest_days must be a list of day numbers, e.g. [7, 14]")
    days = sorted({_int_in(v, 1, length_days, "rest day") for v in values})
    return ",".join(str(d) for d in days) or None


def _resolve_targets(
    db: Session, user_id: int, days: Any, length_days: int, rest: set[int]
) -> list[ChallengeTarget]:
    if not isinstance(days, (list, tuple)):
        raise ChallengeError(
            '`days` must be a list like [{"day": 1, "targets": [{"name": '
            '"Push-up", "reps": 10}]}]'
        )
    seen_days: set[int] = set()
    unknown: list[str] = []
    rows: list[ChallengeTarget] = []
    for entry in days:
        if not isinstance(entry, dict):
            raise ChallengeError(f"Each day must be an object, got {entry!r}")
        n = _int_in(entry.get("day"), 1, length_days, "day")
        if n in seen_days:
            raise ChallengeError(f"Day {n} appears twice")
        seen_days.add(n)
        targets = entry.get("targets") or []
        if not isinstance(targets, (list, tuple)):
            raise ChallengeError(f"Day {n}: `targets` must be a list")
        if n in rest and targets:
            raise ChallengeError(f"Day {n} is a rest day but has targets")
        if len(targets) > MAX_TARGETS_PER_DAY:
            raise ChallengeError(
                f"Day {n} has {len(targets)} targets; the maximum is {MAX_TARGETS_PER_DAY}"
            )
        for pos, t in enumerate(targets):
            if not isinstance(t, dict):
                raise ChallengeError(f"Day {n}: each target must be an object")
            raw_name = t.get("name")
            if not isinstance(raw_name, str) or not raw_name.strip():
                raise ChallengeError(f"Day {n}: each target needs a 'name'")
            reps, seconds = t.get("reps"), t.get("seconds")
            if (reps is None) == (seconds is None):
                raise ChallengeError(
                    f"Day {n}, {raw_name}: give reps OR seconds (a hold), exactly one"
                )
            entry_row = planning.catalog_by_name(db, user_id, raw_name)
            if entry_row is None:
                unknown.append(raw_name.strip())
                continue
            notes = t.get("notes")
            if notes is not None and (
                not isinstance(notes, str) or len(notes) > MAX_TARGET_NOTES
            ):
                raise ChallengeError(
                    f"Day {n}, {raw_name}: notes must be text up to {MAX_TARGET_NOTES} characters"
                )
            rows.append(
                ChallengeTarget(
                    day_number=n,
                    position=pos,
                    catalog_id=entry_row.id,
                    name=entry_row.name,
                    target_reps=None
                    if reps is None
                    else _int_in(reps, 1, MAX_TARGET_REPS, f"day {n} reps"),
                    target_seconds=None
                    if seconds is None
                    else _int_in(seconds, 1, MAX_TARGET_SECONDS, f"day {n} seconds"),
                    notes=notes or None,
                )
            )
    if unknown:
        names = ", ".join(sorted(set(unknown)))
        raise ChallengeError(
            f"Not in the exercise library: {names}. Add them first "
            "(create_exercise; tracking_type 'reps' or 'time'), or use the "
            "library's names."
        )
    return rows


def save_challenge(
    db: Session,
    user_id: int,
    *,
    name: str,
    start_date: date | None = None,
    length_days: int | None = None,
    rest_days: Any = None,
    days: Any = None,
    notes: str | None = None,
    challenge: Challenge | None = None,
) -> Challenge:
    """Create a challenge, or update the one passed in.

    `days=None` leaves the targets alone; a list replaces every target, so a
    model changing day 12 must send the whole plan back. Same rule as a
    routine's movement list, for the same reason: an edit that meant "rename
    it" must never empty it.
    """
    try:
        name = planning.clean_name(name)
        notes = planning.clean_text(notes, MAX_NOTES, field="notes")
    except planning.PlanningError as exc:
        raise ChallengeError(str(exc)) from None

    if challenge is None:
        if start_date is None:
            raise ChallengeError("A new challenge needs a start_date")
        clash = challenge_by_name(db, user_id, name)
        if clash is not None:
            raise ChallengeError(
                f"You already have a challenge called {clash.name!r}", conflict=True
            )
        challenge = Challenge(
            user_id=user_id,
            name=name,
            start_date=start_date,
            length_days=_int_in(
                30 if length_days is None else length_days,
                1,
                MAX_LENGTH_DAYS,
                "length_days",
            ),
        )
        db.add(challenge)
    else:
        challenge.name = name
        if start_date is not None:
            challenge.start_date = start_date
        if length_days is not None:
            challenge.length_days = _int_in(
                length_days, 1, MAX_LENGTH_DAYS, "length_days"
            )

    if rest_days is not None:
        challenge.rest_days = _clean_rest_days(rest_days, challenge.length_days)
    if notes is not None:
        challenge.notes = notes

    rest = parse_rest_days(challenge.rest_days)
    if days is not None:
        new_targets = _resolve_targets(db, user_id, days, challenge.length_days, rest)
        challenge.targets.clear()
        db.flush()
        challenge.targets.extend(new_targets)
    else:
        # A shorter length or new rest days must not strand targets.
        for t in challenge.targets:
            if t.day_number > challenge.length_days:
                raise ChallengeError(
                    f"Day {t.day_number} has targets but the challenge is now "
                    f"{challenge.length_days} days; send `days` too"
                )
            if t.day_number in rest:
                raise ChallengeError(
                    f"Day {t.day_number} has targets and cannot become a rest "
                    "day; send `days` too"
                )
    db.flush()
    return challenge


# ── Progress ─────────────────────────────────────────────────────────────────


@dataclass
class _Done:
    reps: int = 0
    seconds: int = 0
    logged: bool = False  # the movement appears at all, even with no sets


def _tally(sessions: list[Activity]) -> dict[date, dict[Any, _Done]]:
    """Per date, per movement key, what was done. Keys: ('id', n) and ('name', s)."""
    out: dict[date, dict[Any, _Done]] = {}
    for act in sessions:
        per_day = out.setdefault(act.date, {})
        for ex in act.exercises:
            keys = [("name", (ex.name or "").strip().lower())]
            if ex.catalog_id is not None:
                keys.append(("id", ex.catalog_id))
            reps = seconds = 0
            for s in ex.sets_detail:
                if s.set_type in _NOT_WORK:
                    continue
                reps += s.reps or 0
                seconds += s.duration_seconds or 0
            for k in keys:
                d = per_day.setdefault(k, _Done())
                d.reps += reps
                d.seconds += seconds
                d.logged = d.logged or not ex.sets_detail
    return out


def _session_notes(sessions: list[Activity]) -> dict[date, list[dict[str, Any]]]:
    """What the person wrote about each day: lower back sore, wrist fine...

    Read back to Claude through get_challenge so the next days can be adjusted.
    Two places hold it: a movement's note (`Exercise.notes`, the session note,
    not the library's form cues) and the session's own note (`Activity.notes`),
    which is also where the page puts a note for a movement logged without sets.

    Each entry carries a `ref` saying where it is stored, which is what
    `edit_note` takes: an exercise row, or line numbers in a session note.
    A session note is returned whole here and split by `_attribute`.
    """
    out: dict[date, list[dict[str, Any]]] = {}
    for act in sorted(sessions, key=lambda a: (a.date, a.id or 0)):
        for ex in act.exercises:
            if ex.notes and ex.notes.strip():
                out.setdefault(act.date, []).append(
                    {
                        "exercise": ex.name,
                        "note": ex.notes.strip(),
                        "ref": {"activity_id": act.id, "exercise_id": ex.id},
                    }
                )
        if act.notes and act.notes.strip():
            out.setdefault(act.date, []).append(
                {
                    "exercise": None,
                    "note": act.notes.strip(),
                    "ref": {"activity_id": act.id},
                    "_lines": list(enumerate(act.notes.splitlines())),
                }
            )
    return out


def _attribute(entries: list[dict[str, Any]], names: list[str]) -> list[dict[str, Any]]:
    """Give "Name: note" lines in a session note back to their movement.

    The page writes a note for a movement with no sets in that Log into the
    session note as "Push-Up: lower back sore" (see _session_notes). Matched
    here against the day's targets, so it shows under Push-Up and reaches
    Claude attributed. Lines naming no target stay with the session, together.
    """
    by_lower = {n.strip().lower(): n for n in names}
    out: list[dict[str, Any]] = []
    for e in entries:
        if "_lines" not in e:
            out.append(e)
            continue
        act_id = e["ref"]["activity_id"]
        rest: list[tuple[int, str]] = []
        for i, line in e["_lines"]:
            head, sep, tail = line.partition(":")
            name = by_lower.get(head.strip().lower()) if sep else None
            if name and tail.strip():
                out.append(
                    {
                        "exercise": name,
                        "note": tail.strip(),
                        "ref": {"activity_id": act_id, "lines": [i]},
                    }
                )
            else:
                rest.append((i, line))
        text = "\n".join(line for _, line in rest).strip()
        if text:
            out.append(
                {
                    "exercise": None,
                    "note": text,
                    "ref": {"activity_id": act_id, "lines": [i for i, _ in rest]},
                }
            )
    return out


def _match(per_day: dict[Any, _Done], target: ChallengeTarget) -> _Done:
    if target.catalog_id is not None and ("id", target.catalog_id) in per_day:
        return per_day[("id", target.catalog_id)]
    return per_day.get(("name", target.name.strip().lower()), _Done())


def _movements(db: Session, challenge: Challenge) -> dict[str, dict[str, Any]]:
    """How to do each movement in the plan, from the exercise library.

    Keyed by catalog id (as a string, since it becomes a JSON object key), once
    per challenge rather than on every day's targets. A target without a
    library row has no entry; the page then shows only the plan's own note.
    """
    ids = {t.catalog_id for t in challenge.targets if t.catalog_id is not None}
    if not ids:
        return {}
    rows = db.query(ExerciseCatalog).filter(ExerciseCatalog.id.in_(ids)).all()
    return {
        str(r.id): {
            "name": r.name,
            "muscle_group": r.muscle_group,
            "video_url": r.video_url,
            "notes": r.notes,
        }
        for r in rows
    }


def progress(db: Session, challenge: Challenge, today: date) -> dict[str, Any]:
    """Every day of the challenge with its targets, what was done, and a status.

    status: done | partial | missed | rest | today | upcoming | open
    ("open" is a past or current day with no targets that is not a rest day:
    the plan has a gap, and any session logged that day marks it done.)
    """
    end = day_date(challenge, challenge.length_days)
    sessions = (
        db.query(Activity)
        .options(selectinload(Activity.exercises).selectinload(Exercise.sets_detail))
        .filter(
            Activity.user_id == challenge.user_id,
            Activity.deleted_at.is_(None),
            Activity.date >= challenge.start_date,
            Activity.date <= min(end, today),
        )
        .all()
    )
    tally = _tally(sessions)
    active_dates = {a.date for a in sessions}
    notes_by_date = _session_notes(sessions)
    rest = parse_rest_days(challenge.rest_days)

    by_day: dict[int, list[ChallengeTarget]] = {}
    for t in challenge.targets:
        by_day.setdefault(t.day_number, []).append(t)

    days: list[dict[str, Any]] = []
    for n in range(1, challenge.length_days + 1):
        d = day_date(challenge, n)
        per_day = tally.get(d, {})
        targets = []
        for t in by_day.get(n, []):
            done = _match(per_day, t)
            if t.target_reps is not None:
                met = done.logged or done.reps >= t.target_reps
            else:
                met = done.logged or done.seconds >= (t.target_seconds or 0)
            targets.append(
                {
                    "name": t.name,
                    "catalog_id": t.catalog_id,
                    "target_reps": t.target_reps,
                    "target_seconds": t.target_seconds,
                    "done_reps": done.reps,
                    "done_seconds": done.seconds,
                    "logged_without_numbers": done.logged,
                    "met": met,
                    "notes": t.notes,
                }
            )

        if n in rest:
            status = "rest"
        elif d > today:
            status = "upcoming"
        elif not targets:
            status = (
                "done" if d in active_dates else ("today" if d == today else "open")
            )
        elif all(t["met"] for t in targets):
            status = "done"
        elif any(t["done_reps"] or t["done_seconds"] for t in targets):
            status = "partial"
        else:
            status = "today" if d == today else "missed"
        days.append(
            {
                "day": n,
                "date": d.isoformat(),
                "status": status,
                "targets": targets,
                "session_notes": _attribute(
                    notes_by_date.get(d, []), [t.name for t in by_day.get(n, [])]
                ),
            }
        )

    return {
        "id": challenge.id,
        "name": challenge.name,
        "movements": _movements(db, challenge),
        "start_date": challenge.start_date.isoformat(),
        "end_date": end.isoformat(),
        "length_days": challenge.length_days,
        "rest_days": sorted(rest),
        "notes": challenge.notes,
        "today_day": day_number_on(challenge, today),
        "days_done": sum(1 for x in days if x["status"] == "done"),
        "training_days": sum(1 for x in days if x["status"] != "rest"),
        "streak": _streak(days, today),
        "days": days,
    }


def _streak(days: list[dict[str, Any]], today: date) -> int:
    """Consecutive done days ending today (or yesterday, while today is open).

    Rest days neither break a streak nor add to it.
    """
    iso_today = today.isoformat()
    past = [x for x in days if x["date"] <= iso_today]
    if past and past[-1]["date"] == iso_today and past[-1]["status"] != "done":
        past = past[:-1]
    streak = 0
    for x in reversed(past):
        if x["status"] == "rest":
            continue
        if x["status"] != "done":
            break
        streak += 1
    return streak


#: Server limits the app's own forms already use (routers/activities.py).
MAX_EXERCISE_NOTE = 500
MAX_SESSION_NOTE = 2000


def edit_note(
    db: Session,
    user_id: int,
    *,
    activity_id: int,
    exercise_id: int | None = None,
    lines: list[int] | None = None,
    exercise: str | None = None,
    old: str,
    new: str,
) -> None:
    """Change or remove one note that `progress` returned, by its `ref`.

    `old` is the text the page showed. If the stored note no longer says that
    (edited from another phone, or in Activities), this refuses with a
    conflict rather than overwrite what it has not seen. An empty `new`
    removes the note; a notes-only session left with nothing is deleted.

    A movement's note on a session note line keeps its "Name: " prefix, so it
    stays attributed (`_attribute`).
    """
    act = db.get(Activity, activity_id)
    if act is None or act.user_id != user_id or act.deleted_at is not None:
        raise ChallengeError("That note is no longer there.", conflict=True)
    new = (new or "").strip()
    old = (old or "").strip()

    if exercise_id is not None:
        ex = next((e for e in act.exercises if e.id == exercise_id), None)
        if ex is None or (ex.notes or "").strip() != old:
            raise ChallengeError(
                "That note changed since you opened it.", conflict=True
            )
        if len(new) > MAX_EXERCISE_NOTE:
            raise ChallengeError(
                f"A movement's note is at most {MAX_EXERCISE_NOTE} characters."
            )
        ex.notes = new or None
    else:
        stored = (act.notes or "").splitlines()
        idx = sorted(set(lines or []))
        if not idx or idx[0] < 0 or idx[-1] >= len(stored):
            raise ChallengeError(
                "That note changed since you opened it.", conflict=True
            )
        if exercise is not None:
            # One "Name: note" line, attributed to a movement.
            if len(idx) != 1:
                raise ChallengeError(
                    "That note changed since you opened it.", conflict=True
                )
            head, sep, tail = stored[idx[0]].partition(":")
            if (
                not sep
                or head.strip().lower() != exercise.strip().lower()
                or tail.strip() != old
            ):
                raise ChallengeError(
                    "That note changed since you opened it.", conflict=True
                )
            replacement = [f"{head.strip()}: {new}"] if new else []
        else:
            if "\n".join(stored[i] for i in idx).strip() != old:
                raise ChallengeError(
                    "That note changed since you opened it.", conflict=True
                )
            replacement = new.splitlines() if new else []
        kept = [line for i, line in enumerate(stored) if i not in idx]
        # idx is sorted, so every removed line sits at or after idx[0]: the
        # replacement goes where the first of them was.
        kept[idx[0] : idx[0]] = replacement
        text = "\n".join(kept).strip()
        if len(text) > MAX_SESSION_NOTE:
            raise ChallengeError(
                f"A session's note is at most {MAX_SESSION_NOTE} characters."
            )
        act.notes = text or None

    # The sync feed reads updated_at, so other devices pick the edit up.
    act.updated_at = datetime.utcnow()
    if not act.exercises and not act.notes:
        act.deleted_at = act.updated_at


# ── One session per day ─────────────────────────────────────────────────────


def _is_day_session(act: Activity, challenge: Challenge) -> bool:
    """A session the challenge page wrote: "<challenge> · Day N[ · note]"."""
    return act.name.startswith(f"{challenge.name} · Day ")


def _join(parts: list[str | None], limit: int) -> str | None:
    text = "\n".join(p.strip() for p in parts if p and p.strip())
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text or None


def merge_day_sessions(
    db: Session, challenge: Challenge, on: date | None = None
) -> int:
    """Fold each day's challenge-page sessions into one; return how many went.

    The page logs a batch at a time, and each Log used to be its own session,
    so a day done in three sittings read as three workouts in Activities.
    Completion never cared (it sums every session of the date), only the
    history did. The earliest session of the day is kept; a later one's sets
    join the same movement in it (matched by library id, else by name) and
    its notes are appended, so `_attribute` still finds "Name: note" lines.
    The rest are soft-deleted, which is what the sync feed carries to other
    devices. Sessions logged elsewhere (the workout screen, the connector)
    are never touched: only names the page writes are merged.
    """
    end = challenge.start_date + timedelta(days=challenge.length_days - 1)
    q = (
        db.query(Activity)
        .options(selectinload(Activity.exercises).selectinload(Exercise.sets_detail))
        .filter(
            Activity.user_id == challenge.user_id,
            Activity.deleted_at.is_(None),
            Activity.date >= challenge.start_date,
            Activity.date <= end,
        )
    )
    if on is not None:
        q = q.filter(Activity.date == on)
    # Two Logs a second apart must not both move the same rows (Postgres;
    # SQLite has one writer anyway).
    rows = q.order_by(Activity.id).with_for_update().all()
    by_date: dict[date, list[Activity]] = {}
    for act in rows:
        if _is_day_session(act, challenge):
            by_date.setdefault(act.date, []).append(act)

    now = datetime.utcnow()
    folded = 0
    for sessions in by_date.values():
        if len(sessions) < 2:
            continue
        keep, rest = sessions[0], sessions[1:]
        for other in rest:
            for ex in sorted(other.exercises, key=lambda e: e.position):
                same = next(
                    (
                        k
                        for k in keep.exercises
                        if (ex.catalog_id is not None and k.catalog_id == ex.catalog_id)
                        or k.name.strip().lower() == ex.name.strip().lower()
                    ),
                    None,
                )
                if same is None:
                    ex.position = len(keep.exercises)
                    keep.exercises.append(ex)
                    continue
                for st in sorted(ex.sets_detail, key=lambda s: s.set_number):
                    st.set_number = len(same.sets_detail) + 1
                    same.sets_detail.append(st)
                same.notes = _join([same.notes, ex.notes], MAX_EXERCISE_NOTE)
            keep.notes = _join([keep.notes, other.notes], MAX_SESSION_NOTE)
            other.deleted_at = now
            other.updated_at = now
            folded += 1
        if keep.exercises and keep.name.endswith(" · note"):
            keep.name = keep.name[: -len(" · note")]
        keep.updated_at = now
    db.flush()
    return folded
