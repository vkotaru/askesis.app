"""Challenges: a day-by-day program, and the board that shows everyone's.

A challenge belongs to one account (see `Challenge` in models.py). The board is
the one place another account's challenge is visible, and it follows the same
rule as every other cross-account read: the owner must share `activities` with
the viewer, because a challenge's progress IS their workout history.
"""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app import challenges as C
from app.config import local_today
from app.database import get_db
from app.models import Activity, Challenge, DataShare, User
from app.routers.activities import ActivityCreate, _write_exercises
from app.routers.auth import check_view_permission, get_current_user
from app.routers.sharing import parse_categories

router = APIRouter()


class TargetInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    reps: int | None = Field(None, ge=1, le=C.MAX_TARGET_REPS)
    seconds: int | None = Field(None, ge=1, le=C.MAX_TARGET_SECONDS)
    notes: str | None = Field(None, max_length=C.MAX_TARGET_NOTES)


class DayInput(BaseModel):
    day: int = Field(..., ge=1, le=C.MAX_LENGTH_DAYS)
    targets: list[TargetInput] = Field(default_factory=list)


class ChallengeInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    start_date: date
    length_days: int = Field(30, ge=1, le=C.MAX_LENGTH_DAYS)
    rest_days: list[int] = Field(default_factory=list)
    notes: str | None = Field(None, max_length=C.MAX_NOTES)
    #: Omitted means "leave the targets alone" on an update.
    days: list[DayInput] | None = None


def _http(exc: C.ChallengeError) -> HTTPException:
    return HTTPException(status_code=409 if exc.conflict else 400, detail=str(exc))


def _days_payload(days: list[DayInput] | None):
    if days is None:
        return None
    return [
        {"day": d.day, "targets": [t.model_dump() for t in d.targets]} for d in days
    ]


def _load(db: Session, challenge_id: int) -> Challenge | None:
    return (
        db.query(Challenge)
        .options(selectinload(Challenge.targets))
        .filter(Challenge.id == challenge_id)
        .first()
    )


def _owned(db: Session, user: User, challenge_id: int) -> Challenge:
    ch = _load(db, challenge_id)
    if ch is None or ch.user_id != user.id:
        raise HTTPException(status_code=404, detail="Challenge not found")
    return ch


def _sharers(db: Session, viewer: User) -> list[User]:
    """Accounts that share their activities with the viewer."""
    shares = db.query(DataShare).filter(DataShare.shared_with_id == viewer.id).all()
    ids = [s.owner_id for s in shares if "activities" in parse_categories(s.categories)]
    if not ids:
        return []
    return db.query(User).filter(User.id.in_(ids)).order_by(User.name).all()


@router.get("/board")
def board(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The current challenge of the viewer and of everyone sharing with them.

    One entry per person, the viewer first. A person with no challenge is
    still listed (with `challenge: null`) so the page can say so.
    """
    today = local_today()
    people = [current_user, *_sharers(db, current_user)]
    out = []
    for person in people:
        ch = C.current_challenge(db, person.id, today)
        out.append(
            {
                "user_id": person.id,
                "name": person.name,
                "is_me": person.id == current_user.id,
                "challenge": C.progress(db, ch, today) if ch else None,
            }
        )
    return {"today": today.isoformat(), "people": out}


@router.get("/")
def list_challenges(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        C.owned_challenges(db, current_user.id)
        .order_by(Challenge.start_date.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "start_date": c.start_date.isoformat(),
            "length_days": c.length_days,
        }
        for c in rows
    ]


class NoteEdit(BaseModel):
    """One note from a day's `session_notes`, by its `ref`, and its new text."""

    activity_id: int
    exercise_id: int | None = None
    lines: list[int] | None = Field(None, max_length=200)
    #: The movement a session-note line is attributed to ("Name: note").
    exercise: str | None = Field(None, max_length=100)
    old: str = Field(..., max_length=C.MAX_SESSION_NOTE)
    #: Empty removes the note.
    new: str = Field("", max_length=C.MAX_SESSION_NOTE)


@router.patch("/notes")
def edit_note(
    data: NoteEdit,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Edit or remove one of your own challenge notes. Online only."""
    try:
        C.edit_note(db, current_user.id, **data.model_dump())
    except C.ChallengeError as exc:
        db.rollback()
        raise _http(exc) from None
    db.commit()
    return {"ok": True}


@router.post("/log")
def log_session(
    data: ActivityCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Log a batch from the challenge page into that day's one session.

    The same body as `POST /api/activities/`, so the page can fall back to
    the offline queue with it unchanged; a session that arrives that way is
    folded in by the next log or by `merge-sessions`.
    """
    act = Activity(user_id=current_user.id, **data.model_dump(exclude={"exercises"}))
    db.add(act)
    db.flush()
    _write_exercises(db, act.id, data.exercises or [], current_user.id)
    db.flush()
    ch = C.current_challenge(db, current_user.id, data.date)
    if ch is not None and C.day_number_on(ch, data.date) is not None:
        C.merge_day_sessions(db, ch, data.date)
    db.commit()
    return {"ok": True}


@router.post("/merge-sessions")
def merge_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Fold every day of your current challenge into one session per day.

    Idempotent and cheap; the page calls it on open, which is what tidies a
    day logged in several sittings offline, or before logs were merged.
    """
    ch = C.current_challenge(db, current_user.id, local_today())
    folded = C.merge_day_sessions(db, ch) if ch is not None else 0
    db.commit()
    return {"folded": folded}


@router.get("/{challenge_id}")
def get_challenge(
    challenge_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ch = _load(db, challenge_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="Challenge not found")
    if ch.user_id != current_user.id:
        # 403 from the helper would confirm the id exists; say 404 instead.
        try:
            check_view_permission(ch.user_id, "activities", db, current_user)
        except HTTPException:
            raise HTTPException(status_code=404, detail="Challenge not found") from None
    return C.progress(db, ch, local_today())


@router.post("/")
def create_challenge(
    data: ChallengeInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        ch = C.save_challenge(
            db,
            current_user.id,
            name=data.name,
            start_date=data.start_date,
            length_days=data.length_days,
            rest_days=data.rest_days,
            notes=data.notes,
            days=_days_payload(data.days),
        )
    except C.ChallengeError as exc:
        db.rollback()
        raise _http(exc) from None
    db.commit()
    return C.progress(db, _load(db, ch.id), local_today())


@router.put("/{challenge_id}")
def update_challenge(
    challenge_id: int,
    data: ChallengeInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ch = _owned(db, current_user, challenge_id)
    try:
        C.save_challenge(
            db,
            current_user.id,
            name=data.name,
            start_date=data.start_date,
            length_days=data.length_days,
            rest_days=data.rest_days,
            notes=data.notes,
            days=_days_payload(data.days),
            challenge=ch,
        )
    except C.ChallengeError as exc:
        db.rollback()
        raise _http(exc) from None
    db.commit()
    return C.progress(db, _load(db, ch.id), local_today())


@router.delete("/{challenge_id}")
def delete_challenge(
    challenge_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """A hard delete, like a routine: it is a plan, and the workouts it counted
    are untouched -- they live in activities and stay there."""
    ch = _owned(db, current_user, challenge_id)
    db.delete(ch)
    db.commit()
    return {"status": "deleted", "id": challenge_id}
