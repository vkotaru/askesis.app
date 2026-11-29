from __future__ import annotations

from datetime import datetime, date
from sqlalchemy import (
    String,
    Integer,
    Float,
    Text,
    ForeignKey,
    Date,
    DateTime,
    Enum,
    Boolean,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum
import re

from app.database import Base

_USERNAME_STRIP_RE = re.compile(r"[^a-z0-9._-]")


def derive_username(email: str) -> str:
    """Derive a username from an email local-part.

    Lowercased and restricted to ``[a-z0-9._-]``. Used both as the Python-side
    default for rows created without an explicit username (the dev user) and,
    in duplicated form, by the ``add_password_auth`` migration that backfills
    existing rows.
    """
    local = (email or "").split("@")[0].lower()
    cleaned = _USERNAME_STRIP_RE.sub("", local)
    return cleaned[:64] or "user"


def _username_default(context) -> str:
    """SQLAlchemy column default: derive the username from the row's email.

    Keeps every existing ``User(...)`` construction site working unchanged now
    that ``username`` is NOT NULL.
    """
    params = context.get_current_parameters()
    return derive_username(params.get("email") or "")


class ActivityType(enum.Enum):
    CARDIO = "cardio"
    STRENGTH = "strength"


class TrainingPlanStatus(enum.Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PhotoView(enum.Enum):
    FRONT = "front"
    SIDE = "side"
    BACK = "back"


class TimeOfDay(enum.Enum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    NIGHT = "night"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    username: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, default=_username_default
    )
    # Nullable on purpose: rows created before password auth have no password
    # until the operator sets one. Making this NOT NULL locks them out.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Token epoch. Every access token is stamped with the value this held when
    # it was issued; a token stamped older than this is refused, so changing a
    # password kills every session that predates the change.
    #
    # NULL means "never changed since this column existed" — for those rows the
    # check is skipped entirely, which is what keeps sessions issued before the
    # migration alive across the deploy that adds it. It stops being NULL the
    # first time the account sets or changes a password, and never returns.
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    daily_logs: Mapped[list["DailyLog"]] = relationship(back_populates="user")
    meals: Mapped[list["Meal"]] = relationship(back_populates="user")
    daily_nutrition: Mapped[list["DailyNutrition"]] = relationship(
        back_populates="user"
    )
    activities: Mapped[list["Activity"]] = relationship(back_populates="user")
    settings: Mapped["UserSettings | None"] = relationship(
        back_populates="user", uselist=False
    )


class UserSettings(Base):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    theme: Mapped[str] = mapped_column(
        String(20), default="system"
    )  # light, dark, system
    font_size: Mapped[str] = mapped_column(
        String(20), default="medium"
    )  # small, medium, large
    font_family: Mapped[str] = mapped_column(String(50), default="space-grotesk")
    content_width: Mapped[str] = mapped_column(
        String(20), default="medium"
    )  # narrow, medium, wide, full
    color_scheme: Mapped[str] = mapped_column(
        String(30), default="forest"
    )  # forest, ocean, sunset, lavender, slate
    # Unit preferences (stored in metric, converted for display)
    distance_unit: Mapped[str] = mapped_column(String(10), default="km")  # km, mi
    measurement_unit: Mapped[str] = mapped_column(String(10), default="cm")  # cm, in
    weight_unit: Mapped[str] = mapped_column(String(10), default="kg")  # kg, lb
    water_unit: Mapped[str] = mapped_column(String(10), default="ml")  # ml, L, oz, cups
    # Nutrition targets
    calorie_target: Mapped[int | None] = mapped_column(Integer)  # Daily calorie goal
    protein_target: Mapped[int | None] = mapped_column(
        Integer
    )  # Daily protein goal in grams
    # What the app is, for this account. "full" is everything; "strength" is a
    # gym logger and nothing else -- see app_mode.ts on the client for the one
    # definition of what each mode shows. Per account by design: two people
    # share this install and use it for different things.
    app_mode: Mapped[str] = mapped_column(String(20), default="full")
    # Daily step goal. A count, so no unit conversion: a step is a step.
    step_target: Mapped[int | None] = mapped_column(Integer)
    # Weekly training plan. Distances are canonical metric (km) like everything
    # else -- app/units.py converts at the API boundary, never in storage.
    weekly_run_km: Mapped[float | None] = mapped_column(Float)
    weekly_bike_km: Mapped[float | None] = mapped_column(Float)
    # The disciplines you intend to touch in a week, comma-separated
    # ("strength,yoga,swim"). Same storage convention as feelings and sources.
    # A plan, not a tally: each one is either done this week or it is not.
    weekly_disciplines: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    user: Mapped["User"] = relationship(back_populates="settings")


class DailyLog(Base):
    __tablename__ = "daily_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, index=True)
    weight: Mapped[float | None] = mapped_column(Float)
    sleep_hours: Mapped[float | None] = mapped_column(Float)
    steps: Mapped[int | None] = mapped_column(Integer)
    water_ml: Mapped[int | None] = mapped_column(Integer)
    feelings: Mapped[str | None] = mapped_column(
        String(255)
    )  # Comma-separated feelings
    caffeine_mg: Mapped[int | None] = mapped_column(Integer)
    ate_outside: Mapped[bool | None] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    # Per-field provenance: "steps:garmin,weight:manual". See app/provenance.py
    # for the grammar and for why an absent entry has to mean "unknown".
    sources: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="daily_logs")

    __table_args__ = (Index("ix_daily_logs_user_date", "user_id", "date"),)


class Meal(Base):
    __tablename__ = "meals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, index=True)
    label: Mapped[str] = mapped_column(String(50))  # Breakfast, Lunch, etc.
    time: Mapped[str | None] = mapped_column(String(10))  # HH:MM format
    calories: Mapped[int | None] = mapped_column(Integer)
    # This meal's share of the day's macros, when it was logged per meal (the
    # MCP connector's log_meal). A breakdown, not the source of truth: the
    # day's total stays on DailyNutrition, and app/intake_log.py moves it by
    # each meal's change. NULL means "not broken out", not zero.
    protein_g: Mapped[float | None] = mapped_column(Float)
    carbs_g: Mapped[float | None] = mapped_column(Float)
    fat_g: Mapped[float | None] = mapped_column(Float)
    description: Mapped[str | None] = mapped_column(Text)
    photo_path: Mapped[str | None] = mapped_column(String(500))  # Path under uploads/
    ai_analysis: Mapped[str | None] = mapped_column(Text)  # Gemini analysis result
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="meals")
    food_items: Mapped[list["MealFoodItem"]] = relationship(
        back_populates="meal", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_meals_user_date", "user_id", "date"),)


class FoodItem(Base):
    """Custom food database shared across users."""

    __tablename__ = "food_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id")
    )  # NULL = system/seed item
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str | None] = mapped_column(String(200))
    category: Mapped[str | None] = mapped_column(String(100))
    # Nutrition per serving
    serving_size: Mapped[float] = mapped_column(Float, default=1.0)
    serving_unit: Mapped[str] = mapped_column(String(20), default="g")
    calories: Mapped[int | None] = mapped_column(Integer)
    protein_g: Mapped[float | None] = mapped_column(Float)
    carbs_g: Mapped[float | None] = mapped_column(Float)
    fat_g: Mapped[float | None] = mapped_column(Float)
    fiber_g: Mapped[float | None] = mapped_column(Float)
    # A recipe's ingredients, or where a label's numbers came from. Bounded by
    # FoodItemCreate (and app/food_library.py) so a stored value always fits
    # the response model -- an unbounded one would 500 the whole food list.
    notes: Mapped[str | None] = mapped_column(Text)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str | None] = mapped_column(String(50))  # manual, ai_analysis, mcp
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User | None"] = relationship("User")

    __table_args__ = (
        UniqueConstraint("user_id", "name", "brand", name="unique_food_item"),
    )


class MealFoodItem(Base):
    """Links food items to meals with quantity."""

    __tablename__ = "meal_food_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    meal_id: Mapped[int] = mapped_column(
        ForeignKey("meals.id", ondelete="CASCADE"), index=True
    )
    food_item_id: Mapped[int] = mapped_column(ForeignKey("food_items.id"), index=True)
    quantity: Mapped[float] = mapped_column(Float, default=1.0)  # number of servings
    notes: Mapped[str | None] = mapped_column(String(255))

    meal: Mapped["Meal"] = relationship(back_populates="food_items")
    food_item: Mapped["FoodItem"] = relationship("FoodItem")


class DailyNutrition(Base):
    """Daily nutrition totals - separate from meals for manual entry or import."""

    __tablename__ = "daily_nutrition"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, index=True)
    protein_g: Mapped[float | None] = mapped_column(Float)
    carbs_g: Mapped[float | None] = mapped_column(Float)
    fat_g: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    user: Mapped["User"] = relationship(back_populates="daily_nutrition")

    __table_args__ = (
        UniqueConstraint("user_id", "date", name="unique_user_nutrition_date"),
        Index("ix_daily_nutrition_user_date", "user_id", "date"),
    )


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, index=True)
    name: Mapped[str] = mapped_column(String(100))
    activity_type: Mapped[ActivityType] = mapped_column(Enum(ActivityType))
    time_of_day: Mapped[TimeOfDay | None] = mapped_column(
        Enum(TimeOfDay), nullable=True
    )
    duration_mins: Mapped[int | None] = mapped_column(Integer)
    calories: Mapped[int | None] = mapped_column(Integer)
    distance_km: Mapped[float | None] = mapped_column(Float)
    url: Mapped[str | None] = mapped_column(
        String(500)
    )  # External link (Strava, Hevy, Garmin)
    notes: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[str | None] = mapped_column(String(255))  # Comma-separated
    icon: Mapped[str | None] = mapped_column(
        String(50)
    )  # Icon name (e.g., 'dumbbell', 'bike')
    # Provenance. NULL means hand-entered, which is every row that predates the
    # first importer. A non-NULL pair is the provider's own identity for this
    # activity and is what makes a re-sync idempotent.
    source: Mapped[str | None] = mapped_column(String(32))  # e.g. 'garmin'
    external_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="activities")
    exercises: Mapped[list["Exercise"]] = relationship(
        back_populates="activity",
        cascade="all, delete-orphan",
        order_by="Exercise.position",
    )

    __table_args__ = (
        Index("ix_activities_user_date", "user_id", "date"),
        # One row per (account, provider, provider id). Both SQLite and Postgres
        # treat NULLs as distinct in a UNIQUE constraint, so this binds imported
        # rows without ever constraining the hand-entered ones.
        UniqueConstraint(
            "user_id",
            "source",
            "external_id",
            name="uq_activities_user_source_external",
        ),
    )


class ExerciseCatalog(Base):
    """The movement library, shared across everyone on this install.

    Deliberately the same shape as `FoodItem`: a nullable `user_id` where NULL
    means "belongs to the household, not to a person". This is a two-person app
    and an exercise one of them adds has to be usable by the other, so the
    default is shared. `is_shared` exists for the same reason it does on foods —
    room for a private entry later without a schema change.

    `video_url` is the how-do-I-do-this link, typed once here rather than
    re-entered every session. `notes` is form cues; the *session* note lives on
    `Exercise.notes` and answers a different question ("felt heavy today").

    Rows are archived rather than deleted: a session references one by id, and
    other people's history references it too.
    """

    __tablename__ = "exercise_catalog"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id")
    )  # NULL = shared with the whole install
    name: Mapped[str] = mapped_column(String(100), index=True)
    muscle_group: Mapped[str | None] = mapped_column(String(50))
    video_url: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)  # how to perform it
    #: What a *set* of this movement is made of, and therefore which fields the
    #: logger shows: weight_reps | reps | time | distance_time. A plain String
    #: for the same reason `set_type` is one — a SQLAlchemy Enum persists the
    #: member name rather than its value, which has already caused a silent bug
    #: here. Allowed values live in app/planning.py, which both the API and the
    #: MCP connector go through.
    #:
    #: `weight_reps` stays the default, including for pull-ups and dips: a
    #: blank weight already renders as bodyweight, and those are movements
    #: people load. `reps` is for the ones nobody puts a plate on.
    tracking_type: Mapped[str] = mapped_column(
        String(16), default="weight_reps", server_default="weight_reps"
    )
    is_shared: Mapped[bool] = mapped_column(Boolean, default=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User | None"] = relationship("User")

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_exercise_catalog_user_name"),
        # The constraint above cannot police the shared rows: SQL treats NULLs as
        # distinct, so (NULL, "Squat") twice would pass. A library two people
        # write into needs the shared half deduped explicitly.
        Index(
            "uq_exercise_catalog_shared_name",
            # lower(name): the API matches case-insensitively, so the index must
            # too, or "Squat" and "squat" both exist and the lookup finds two.
            text("lower(name)"),
            unique=True,
            sqlite_where=text("user_id IS NULL"),
            postgresql_where=text("user_id IS NULL"),
        ),
    )


class Exercise(Base):
    """One movement within one logged session.

    `name` stays denormalised alongside `catalog_id` on purpose. The catalogue is
    shared, so someone else renaming an entry would otherwise silently rewrite
    what your past workouts say you did. The id is the link; the name is what
    happened.
    """

    __tablename__ = "exercises"

    id: Mapped[int] = mapped_column(primary_key=True)
    # ondelete="CASCADE" is what this *should* be at the database level, and the
    # relationship on Activity enforces it in the ORM. The DDL does not: the FK
    # was created unnamed in the initial migration, and dropping an unnamed
    # constraint inside a SQLite batch block is the classic way to make
    # `alembic downgrade base` fail, which CI runs. Nothing in the app hard
    # deletes an activity -- deletes are `deleted_at` -- so the gap costs
    # nothing today; close it with the rest of the FK naming if that ever
    # changes.
    activity_id: Mapped[int] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"), index=True
    )
    # Nullable: rows predating the catalogue have only a name.
    catalog_id: Mapped[int | None] = mapped_column(
        ForeignKey("exercise_catalog.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)  # this session, not the movement

    # Superseded by `sets_detail` and kept only so the pre-catalogue rows stay
    # readable and the migration stays reversible. Nothing new should write them.
    sets: Mapped[int | None] = mapped_column(Integer)
    reps: Mapped[str | None] = mapped_column(String(50))  # legacy "10,10,8"
    weight_kg: Mapped[float | None] = mapped_column(Float)

    activity: Mapped["Activity"] = relationship(back_populates="exercises")
    catalog: Mapped["ExerciseCatalog | None"] = relationship("ExerciseCatalog")
    sets_detail: Mapped[list["ExerciseSet"]] = relationship(
        back_populates="exercise",
        cascade="all, delete-orphan",
        order_by="ExerciseSet.set_number",
    )


class ExerciseSet(Base):
    """One set: a weight, a rep count, and how hard it was.

    Both `weight_kg` and `reps` are nullable — bodyweight movements have no
    weight, and a timed hold has no reps. `set_type` is a plain String, not a
    SQLAlchemy Enum, because Enum persists the member NAME rather than its value
    and that has already caused one silent bug in this codebase. Allowed values
    are validated at the API boundary.
    """

    __tablename__ = "exercise_sets"

    id: Mapped[int] = mapped_column(primary_key=True)
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", ondelete="CASCADE"), index=True
    )
    set_number: Mapped[int] = mapped_column(Integer, default=1)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    reps: Mapped[int | None] = mapped_column(Integer)
    # warmup | working | drop | failure | cooldown. Only the ones that are
    # the work itself count toward volume: warm-ups and cool-downs do not.
    set_type: Mapped[str] = mapped_column(String(10), default="working")
    rpe: Mapped[float | None] = mapped_column(Float)  # 1-10, or RIR if you prefer
    notes: Mapped[str | None] = mapped_column(String(255))
    #: A held or paced set — a plank, a stretch, a rowing interval. Seconds
    #: rather than minutes because that is what gets typed at the machine, and
    #: because a float minute would round badly on the way back out.
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    #: Metres, canonical like every other distance in this app (app/units.py).
    distance_m: Mapped[float | None] = mapped_column(Float)

    exercise: Mapped["Exercise"] = relationship(back_populates="sets_detail")


class BodyMeasurement(Base):
    __tablename__ = "body_measurements"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, index=True)
    # Upper body
    neck: Mapped[float | None] = mapped_column(Float)
    shoulders: Mapped[float | None] = mapped_column(Float)
    chest: Mapped[float | None] = mapped_column(Float)
    bicep_left: Mapped[float | None] = mapped_column(Float)
    bicep_right: Mapped[float | None] = mapped_column(Float)
    forearm_left: Mapped[float | None] = mapped_column(Float)
    forearm_right: Mapped[float | None] = mapped_column(Float)
    # Core
    waist: Mapped[float | None] = mapped_column(Float)
    abdomen: Mapped[float | None] = mapped_column(Float)
    hips: Mapped[float | None] = mapped_column(Float)
    # Lower body
    thigh_left: Mapped[float | None] = mapped_column(Float)
    thigh_right: Mapped[float | None] = mapped_column(Float)
    calf_left: Mapped[float | None] = mapped_column(Float)
    calf_right: Mapped[float | None] = mapped_column(Float)
    # Notes
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship("User")

    __table_args__ = (Index("ix_body_measurements_user_date", "user_id", "date"),)


class MealTemplate(Base):
    __tablename__ = "meal_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    label: Mapped[str] = mapped_column(String(50))
    calories: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)


class RoutineExercise(Base):
    """One planned movement inside a routine.

    The parent is `workout_templates`, which existed as dead code — model,
    migration and a backup-spec entry, never a router or a writer. Reusing it
    avoids a second header table that would mean the same thing.

    `target_*` are intentions, not results. They are never copied into a logged
    set automatically: "what I planned" and "what I did" have to stay separable,
    or "did I hit my targets" stops being answerable.
    """

    __tablename__ = "routine_exercises"

    id: Mapped[int] = mapped_column(primary_key=True)
    routine_id: Mapped[int] = mapped_column(
        ForeignKey("workout_templates.id", ondelete="CASCADE"), index=True
    )
    catalog_id: Mapped[int | None] = mapped_column(
        ForeignKey("exercise_catalog.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))  # denormalised, see Exercise
    position: Mapped[int] = mapped_column(Integer, default=0)
    target_sets: Mapped[int | None] = mapped_column(Integer)
    target_reps: Mapped[int | None] = mapped_column(Integer)
    target_weight_kg: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(String(255))

    routine: Mapped["WorkoutTemplate"] = relationship(back_populates="exercises")
    catalog: Mapped["ExerciseCatalog | None"] = relationship("ExerciseCatalog")


class WorkoutTemplate(Base):
    __tablename__ = "workout_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(100))
    activity_type: Mapped[ActivityType] = mapped_column(Enum(ActivityType))
    default_duration_mins: Mapped[int | None] = mapped_column(Integer)
    default_tags: Mapped[str | None] = mapped_column(String(255))
    exercises_json: Mapped[str | None] = mapped_column(
        Text
    )  # Legacy, never written. Superseded by the `exercises` relationship below.

    exercises: Mapped[list["RoutineExercise"]] = relationship(
        back_populates="routine",
        cascade="all, delete-orphan",
        order_by="RoutineExercise.position",
    )


class ProgressPhoto(Base):
    __tablename__ = "progress_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    date: Mapped[date] = mapped_column(Date, index=True)
    view: Mapped[PhotoView] = mapped_column(Enum(PhotoView))  # front, side, back
    file_path: Mapped[str | None] = mapped_column(String(500))  # Path under uploads/
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship("User")

    __table_args__ = (Index("ix_progress_photos_user_date", "user_id", "date"),)


class MCPClient(Base):
    """An OAuth client registered against the MCP connector.

    Written by dynamic registration (RFC 7591), which is unauthenticated by
    necessity — Claude registers a fresh client on every new connection. Three
    things keep that from being an open write endpoint: the redirect URIs are
    checked against an allowlist before a row is created, registrations are
    rate-limited by IP, and the table is capped with least-recently-used
    eviction.

    Public clients only: no secret is issued or stored. PKCE plus the redirect
    allowlist is the correct OAuth 2.1 shape for a client that cannot keep one,
    and it removes a credential that would otherwise need protecting.

    These three mcp_* tables live here rather than in mcp_server/ so Alembic's
    autogenerate compares against one metadata and does not try to drop them.
    The app itself never reads them.
    """

    __tablename__ = "mcp_clients"

    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_name: Mapped[str | None] = mapped_column(String(255))
    redirect_uris: Mapped[str] = mapped_column(Text)  # JSON array
    scope: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)


class MCPAuthCode(Base):
    """A single-use authorization code, hashed at rest.

    Stored as a SHA-256 hex digest, never in the clear: `report_tokens` keeps
    its bearer value as plaintext and that is a flaw not worth copying. SHA-256
    rather than bcrypt is right *here specifically* — these are 256-bit random
    values with no entropy to brute-force, and a per-request bcrypt on the token
    path would be a self-inflicted denial of service.

    Redemption sets `consumed_at` inside the issuing transaction with the UPDATE
    conditioned on it still being NULL, which is the same conditional-write
    pattern `set_initial_password` uses to make the claim path single-shot.
    """

    __tablename__ = "mcp_auth_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    redirect_uri: Mapped[str] = mapped_column(String(500))
    code_challenge: Mapped[str] = mapped_column(String(128))
    code_challenge_method: Mapped[str] = mapped_column(String(10))
    scope: Mapped[str] = mapped_column(String(255))
    # RFC 8707: recorded here so the token minted from this code is bound to the
    # resource the user actually consented to.
    resource: Mapped[str] = mapped_column(String(500))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MCPGrant(Base):
    """A live authorization: one row per (user, client) consent.

    Access tokens are stateless JWTs, but each carries this row's id as `gid`
    and every request looks it up. That one indexed read is what buys **instant**
    revocation — without it, revoking would mean waiting out the token's hour —
    and it is where `last_used_at` for the audit trail comes from.

    The refresh token is hashed and **rotating**: redeeming one issues a new
    value and invalidates the old, so a stolen refresh token is usable at most
    once. `prior_refresh_token_hash` is the value it replaced, kept so that use
    is *detected*: whoever presents the old one second -- thief or real client --
    proves the token was copied, and the whole grant is revoked.
    """

    __tablename__ = "mcp_grants"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[str] = mapped_column(String(64), index=True)
    scope: Mapped[str] = mapped_column(String(255))
    resource: Mapped[str] = mapped_column(String(500))
    refresh_token_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True
    )
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    prior_refresh_token_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime)


class ReportToken(Base):
    __tablename__ = "report_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    user: Mapped["User"] = relationship("User")


class DataShare(Base):
    __tablename__ = "data_shares"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    shared_with_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    categories: Mapped[str] = mapped_column(
        String(255)
    )  # Comma-separated: "daily_logs,nutrition"
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    owner: Mapped["User"] = relationship("User", foreign_keys=[owner_id])
    shared_with: Mapped["User"] = relationship("User", foreign_keys=[shared_with_id])

    __table_args__ = (
        UniqueConstraint("owner_id", "shared_with_id", name="unique_share"),
    )


class TrainingPlan(Base):
    __tablename__ = "training_plans"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    plan_name: Mapped[str] = mapped_column(String(100))
    plan_display_name: Mapped[str] = mapped_column(String(200))
    race_date: Mapped[date] = mapped_column(Date)
    race_distance_km: Mapped[float] = mapped_column(Float)
    start_date: Mapped[date] = mapped_column(Date)
    status: Mapped[TrainingPlanStatus] = mapped_column(
        Enum(TrainingPlanStatus), default=TrainingPlanStatus.ACTIVE
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship("User")
    planned_workouts: Mapped[list["PlannedWorkout"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_training_plans_user", "user_id"),)


class PlannedWorkout(Base):
    __tablename__ = "planned_workouts"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("training_plans.id", ondelete="CASCADE"), index=True
    )
    week_number: Mapped[int] = mapped_column(Integer)
    day_of_week: Mapped[int] = mapped_column(Integer)
    date: Mapped[date] = mapped_column(Date, index=True)
    workout_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(500))
    target_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_pace_description: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    activity_id: Mapped[int | None] = mapped_column(
        ForeignKey("activities.id"), nullable=True
    )

    plan: Mapped["TrainingPlan"] = relationship(back_populates="planned_workouts")
    activity: Mapped["Activity | None"] = relationship("Activity")

    __table_args__ = (Index("ix_planned_workouts_plan_date", "plan_id", "date"),)


class Challenge(Base):
    """A fixed-length day-by-day program, e.g. a 30-day calisthenics challenge.

    Belongs to ONE account, like a routine: two people doing "the same"
    challenge each have their own row with their own targets, because the
    point is that each plan fits the person. The couple view is a read across
    accounts through `DataShare`, not a shared row.

    Completion is never stored. A day is done when that day's logged sessions
    meet its targets (app/challenges.py), so the challenge cannot disagree with
    the workout history, and a session logged by any path -- the app, the
    connector, a late edit -- counts without a second write.
    """

    __tablename__ = "challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date)
    length_days: Mapped[int] = mapped_column(Integer)
    #: Day numbers (1-based) with nothing to do, comma-separated: "7,14,21,28".
    rest_days: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    targets: Mapped[list["ChallengeTarget"]] = relationship(
        back_populates="challenge",
        cascade="all, delete-orphan",
        order_by="[ChallengeTarget.day_number, ChallengeTarget.position]",
    )


class ChallengeTarget(Base):
    """One movement's goal for one day of a challenge.

    Targets are day TOTALS: 40 squats is met by 2x20 or by 4x10 across the day,
    and a 90 s plank target by 3x30 s. That is how these programs are written
    and how people actually do them. `name` is denormalised as on Exercise.
    """

    __tablename__ = "challenge_targets"

    id: Mapped[int] = mapped_column(primary_key=True)
    challenge_id: Mapped[int] = mapped_column(
        ForeignKey("challenges.id", ondelete="CASCADE"), index=True
    )
    day_number: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0)
    catalog_id: Mapped[int | None] = mapped_column(ForeignKey("exercise_catalog.id"))
    name: Mapped[str] = mapped_column(String(100))
    target_reps: Mapped[int | None] = mapped_column(Integer)
    target_seconds: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(String(255))

    challenge: Mapped["Challenge"] = relationship(back_populates="targets")
    catalog: Mapped["ExerciseCatalog | None"] = relationship("ExerciseCatalog")
