"""Challenges: per-account plans whose progress is read from logged sessions."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import challenges as C
from app import history_log
from app.config import local_today
from app.main import app
from app.models import Activity, DataShare, ExerciseCatalog, User
from app.routers.auth import get_current_user
from mcp_server import tools as T

START = date(2026, 12, 1)


@pytest.fixture
def library(db: Session):
    db.add_all(
        [
            ExerciseCatalog(name="Push-up", tracking_type="reps"),
            ExerciseCatalog(name="Squat", tracking_type="reps"),
            ExerciseCatalog(
                name="Plank",
                tracking_type="time",
                video_url="https://example.test/plank",
                notes="Squeeze glutes",
            ),
        ]
    )
    db.commit()


def _plan(**over):
    days = [
        {
            "day": n,
            "targets": [
                {"name": "push-up", "reps": 10 + n},
                {"name": "Plank", "seconds": 30 + 5 * n},
            ],
        }
        for n in range(1, 8)
        if n != 4
    ]
    kw = dict(name="30 day", start_date=START, length_days=7, rest_days=[4], days=days)
    kw.update(over)
    return kw


def _log(db, user, day, *exercises):
    history_log.log_workout(
        db, user.id, day, "Challenge", exercises=list(exercises), allow_duplicate=True
    )
    db.commit()


def test_save_resolves_library_names_and_rest_days(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    assert ch.rest_days == "4"
    assert {t.name for t in ch.targets} == {"Push-up", "Plank"}  # library spelling
    assert len(ch.targets) == 12


@pytest.mark.parametrize(
    "over, said",
    [
        ({"days": [{"day": 1, "targets": [{"name": "Burpee", "reps": 5}]}]}, "Burpee"),
        ({"days": [{"day": 4, "targets": [{"name": "Squat", "reps": 5}]}]}, "rest day"),
        ({"days": [{"day": 9, "targets": []}]}, "between 1 and 7"),
        (
            {
                "days": [
                    {"day": 1, "targets": [{"name": "Squat", "reps": 5, "seconds": 3}]}
                ]
            },
            "exactly one",
        ),
        ({"days": [{"day": 1}, {"day": 1}]}, "twice"),
        ({"rest_days": [0]}, "between 1 and 7"),
    ],
)
def test_save_refusals(db, user, library, over, said):
    with pytest.raises(C.ChallengeError, match=said):
        C.save_challenge(db, user.id, **_plan(**over))


def test_duplicate_name_is_a_conflict(db, user, library):
    C.save_challenge(db, user.id, **_plan())
    db.commit()
    with pytest.raises(C.ChallengeError) as exc:
        C.save_challenge(db, user.id, **_plan(name="30 DAY"))
    assert exc.value.conflict


def test_progress_sums_sets_across_sessions_and_skips_warmups(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    d1 = START
    # Day 1 targets: 11 push-ups, 35 s plank. Two sessions, a warm-up ignored.
    _log(
        db,
        user,
        d1,
        {"name": "Push-up", "sets": [{"reps": 6}, {"reps": 20, "set_type": "warmup"}]},
    )
    _log(
        db,
        user,
        d1,
        {"name": "Push-up", "sets": [{"reps": 5}]},
        {"name": "Plank", "sets": [{"duration_seconds": 20}, {"duration_seconds": 15}]},
    )
    # Day 2: only push-ups -> partial.
    _log(db, user, d1 + timedelta(days=1), {"name": "Push-up", "sets": [{"reps": 12}]})
    # Day 3: did both, no numbers remembered -> done.
    _log(db, user, d1 + timedelta(days=2), {"name": "Push-up"}, {"name": "Plank"})

    p = C.progress(db, ch, today=START + timedelta(days=5))
    st = [d["status"] for d in p["days"]]
    assert st == ["done", "partial", "done", "rest", "missed", "today", "upcoming"]
    day1 = p["days"][0]["targets"]
    assert (day1[0]["done_reps"], day1[1]["done_seconds"]) == (11, 35)
    assert p["days_done"] == 2 and p["training_days"] == 6
    assert p["today_day"] == 6


def test_streak_skips_rest_days_and_waits_for_today(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    for n in (3, 5):  # day 3 and 5 done; day 4 is rest
        t = next(x for x in ch.targets if x.day_number == n and x.target_reps)
        p_ = next(x for x in ch.targets if x.day_number == n and x.target_seconds)
        _log(
            db,
            user,
            C.day_date(ch, n),
            {"name": "Push-up", "sets": [{"reps": t.target_reps}]},
            {"name": "Plank", "sets": [{"duration_seconds": p_.target_seconds}]},
        )
    # Today is day 6 and not done yet: streak still counts days 5 and 3.
    p = C.progress(db, ch, today=C.day_date(ch, 6))
    assert p["streak"] == 2


def test_update_without_days_keeps_targets(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    C.save_challenge(db, user.id, name="Renamed", challenge=ch)
    db.commit()
    assert ch.name == "Renamed" and len(ch.targets) == 12
    with pytest.raises(C.ChallengeError, match="rest day"):
        C.save_challenge(db, user.id, name="Renamed", rest_days=[1], challenge=ch)


def test_board_shows_sharer_and_hides_others(db, user, library):
    partner = User(email="two@example.test", username="two", name="Two")
    stranger = User(email="three@example.test", username="three", name="Three")
    db.add_all([partner, stranger])
    db.commit()
    today = local_today()
    for who in (user, partner, stranger):
        C.save_challenge(db, who.id, **_plan(start_date=today))
    db.add(
        DataShare(
            owner_id=partner.id, shared_with_id=user.id, categories='["activities"]'
        )
    )
    db.commit()
    stranger_ch = C.challenge_by_name(db, stranger.id, "30 day").id

    app.dependency_overrides[get_current_user] = lambda: db.get(User, user.id)
    try:
        with TestClient(app) as client:
            board = client.get("/api/challenges/board").json()
            assert [p["name"] for p in board["people"]] == ["One", "Two"]
            assert board["people"][0]["is_me"]
            assert board["people"][1]["challenge"]["today_day"] == 1
            assert client.get(f"/api/challenges/{stranger_ch}").status_code == 404
            assert client.delete(f"/api/challenges/{stranger_ch}").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_mcp_tools_round_trip(db, user, library):
    plan = _plan(start_date=local_today().isoformat())
    r = T.save_challenge(db, user.id, **plan)
    db.commit()
    assert r["created"] and r["days_with_targets"] == 6
    got = T.get_challenge(db, user.id)
    assert got["today_plan"]["day"] == 1
    assert got["today_plan"]["targets"][0]["name"] == "Push-up"
    r = T.save_challenge(db, user.id, name="30 day", notes="Go")
    assert not r["created"]
    with pytest.raises(T.ToolError, match="Burpee"):
        T.save_challenge(
            db,
            user.id,
            name="x",
            start_date="2026-12-01",
            days=[{"day": 1, "targets": [{"name": "Burpee", "reps": 1}]}],
        )


def test_progress_carries_how_to_from_the_library(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    p = C.progress(db, ch, today=START)
    plank = next(t for t in p["days"][0]["targets"] if t["name"] == "Plank")
    how = p["movements"][str(plank["catalog_id"])]
    assert how["video_url"] == "https://example.test/plank"
    assert how["notes"] == "Squeeze glutes"


def test_progress_reads_back_the_days_notes(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    history_log.log_workout(
        db,
        user.id,
        START,
        "Challenge",
        exercises=[
            {"name": "Push-up", "notes": "lower back sore", "sets": [{"reps": 5}]}
        ],
        notes="Plank: wrists hurt",
        allow_duplicate=True,
    )
    db.commit()
    day1 = C.progress(db, ch, today=START)["days"][0]
    for n in day1["session_notes"]:
        n.pop("ref")
    # "Plank: ..." in the session note is the page's way of noting a movement
    # with no sets in that Log; it is read back as Plank's.
    assert day1["session_notes"] == [
        {"exercise": "Push-up", "note": "lower back sore"},
        {"exercise": "Plank", "note": "wrists hurt"},
    ]
    assert C.progress(db, ch, today=START)["days"][1]["session_notes"] == []


def test_session_note_keeps_lines_that_name_no_movement(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    history_log.log_workout(
        db,
        user.id,
        START,
        "Challenge",
        notes="Low energy\nNote: slept badly\nplank: shaky",
        allow_duplicate=True,
    )
    db.commit()
    notes = C.progress(db, ch, today=START)["days"][0]["session_notes"]
    for n in notes:
        n.pop("ref")
    assert notes == [
        {"exercise": "Plank", "note": "shaky"},
        {"exercise": None, "note": "Low energy\nNote: slept badly"},
    ]


def _notes(db, ch):
    return C.progress(db, ch, today=START)["days"][0]["session_notes"]


def _edit(db, user, entry, new, **over):
    kw = dict(entry["ref"], exercise=entry["exercise"], old=entry["note"], new=new)
    if "exercise_id" in entry["ref"]:
        kw.pop("exercise")
    kw.update(over)
    C.edit_note(db, user.id, **kw)
    db.commit()


def test_edit_and_remove_notes_by_ref(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    history_log.log_workout(
        db,
        user.id,
        START,
        "Challenge",
        exercises=[{"name": "Push-up", "notes": "back sore", "sets": [{"reps": 5}]}],
        notes="Tired\nPlank: wrists hurt\nslept badly",
        allow_duplicate=True,
    )
    db.commit()
    by = {(n["exercise"], n["note"]): n for n in _notes(db, ch)}
    assert set(by) == {
        ("Push-up", "back sore"),
        ("Plank", "wrists hurt"),
        (None, "Tired\nslept badly"),
    }

    _edit(db, user, by[("Push-up", "back sore")], "back fine now")
    _edit(db, user, by[("Plank", "wrists hurt")], "wrists ok")
    _edit(db, user, by[(None, "Tired\nslept badly")], "Rested")
    got = {(n["exercise"], n["note"]) for n in _notes(db, ch)}
    assert got == {
        ("Push-up", "back fine now"),
        ("Plank", "wrists ok"),
        (None, "Rested"),
    }

    # Removing the Plank line leaves the general note alone.
    plank = next(n for n in _notes(db, ch) if n["exercise"] == "Plank")
    _edit(db, user, plank, "")
    got = {(n["exercise"], n["note"]) for n in _notes(db, ch)}
    assert got == {("Push-up", "back fine now"), (None, "Rested")}


def test_edit_refuses_stale_text_and_other_accounts(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    history_log.log_workout(
        db, user.id, START, "Challenge", notes="Plank: wrists", allow_duplicate=True
    )
    db.commit()
    entry = _notes(db, ch)[0]
    with pytest.raises(C.ChallengeError) as exc:
        _edit(db, user, entry, "x", old="something else")
    assert exc.value.conflict
    other = User(email="o@example.test", username="o", name="O")
    db.add(other)
    db.commit()
    with pytest.raises(C.ChallengeError):
        _edit(db, other, entry, "mine now")


def test_removing_the_only_note_deletes_a_notes_only_session(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    history_log.log_workout(
        db, user.id, START, "Note", notes="Plank: wrists", allow_duplicate=True
    )
    db.commit()
    entry = _notes(db, ch)[0]
    _edit(db, user, entry, "")
    assert _notes(db, ch) == []
    act = db.get(Activity, entry["ref"]["activity_id"])
    assert act.deleted_at is not None


def test_note_edit_endpoint_is_owner_only(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    history_log.log_workout(
        db, user.id, START, "Challenge", notes="Plank: wrists", allow_duplicate=True
    )
    db.commit()
    entry = _notes(db, ch)[0]
    body = dict(entry["ref"], exercise="Plank", old="wrists", new="wrists fine")
    other = User(email="p@example.test", username="p", name="P")
    db.add(other)
    db.commit()
    try:
        app.dependency_overrides[get_current_user] = lambda: db.get(User, other.id)
        with TestClient(app) as client:
            assert client.patch("/api/challenges/notes", json=body).status_code == 409
        app.dependency_overrides[get_current_user] = lambda: db.get(User, user.id)
        with TestClient(app) as client:
            assert client.patch("/api/challenges/notes", json=body).status_code == 200
    finally:
        app.dependency_overrides.clear()
    db.rollback()
    assert _notes(db, ch)[0]["note"] == "wrists fine"


def _page_log(client, day, *sets, notes=None, ex_note=None):
    exercises = [
        {
            "name": name,
            "notes": ex_note if i == 0 else None,
            "sets_detail": [{"reps": r} for r in reps],
        }
        for i, (name, reps) in enumerate(sets)
    ]
    r = client.post(
        "/api/challenges/log",
        json={
            "date": day.isoformat(),
            "name": "30 day · Day 1" + ("" if exercises else " · note"),
            "activity_type": "strength",
            "notes": notes,
            "exercises": exercises,
        },
    )
    assert r.status_code == 200, r.text


def _live(db, user):
    db.rollback()
    return (
        db.query(Activity)
        .filter(Activity.user_id == user.id, Activity.deleted_at.is_(None))
        .order_by(Activity.id)
        .all()
    )


def test_logging_in_batches_keeps_one_session_a_day(db, user, library):
    ch = C.save_challenge(db, user.id, **_plan())
    db.commit()
    # Logged elsewhere: never merged into the challenge's session.
    _log(db, user, START, {"name": "Squat", "sets": [{"reps": 5}]})
    try:
        app.dependency_overrides[get_current_user] = lambda: db.get(User, user.id)
        with TestClient(app) as client:
            _page_log(client, START, ("Push-up", [6]), ex_note="easy")
            _page_log(client, START, notes="Plank: wrists sore")
            _page_log(
                client, START, ("Push-up", [4, 2]), ("Plank", [40]), ex_note="harder"
            )
    finally:
        app.dependency_overrides.clear()

    acts = _live(db, user)
    assert [a.name for a in acts] == ["Challenge", "30 day · Day 1"]
    day = acts[1]
    push = next(e for e in day.exercises if e.name == "Push-up")
    assert [s.reps for s in push.sets_detail] == [6, 4, 2]
    assert [s.set_number for s in push.sets_detail] == [1, 2, 3]
    assert push.notes == "easy\nharder"
    assert day.notes == "Plank: wrists sore"
    first = C.progress(db, ch, START)["days"][0]
    assert {t["name"]: t["done_reps"] for t in first["targets"]}["Push-up"] == 12


def test_merge_sessions_tidies_days_logged_separately(db, user, library):
    C.save_challenge(db, user.id, **_plan())
    db.commit()
    for reps in (5, 5, 5):
        history_log.log_workout(
            db,
            user.id,
            START,
            "30 day · Day 1",
            exercises=[{"name": "Push-up", "sets": [{"reps": reps}]}],
            allow_duplicate=True,
        )
    db.commit()
    try:
        app.dependency_overrides[get_current_user] = lambda: db.get(User, user.id)
        with TestClient(app) as client:
            assert client.post("/api/challenges/merge-sessions").json() == {"folded": 2}
            assert client.post("/api/challenges/merge-sessions").json() == {"folded": 0}
    finally:
        app.dependency_overrides.clear()
    (day,) = _live(db, user)
    assert [s.reps for s in day.exercises[0].sets_detail] == [5, 5, 5]
