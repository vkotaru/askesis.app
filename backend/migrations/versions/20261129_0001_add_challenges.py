"""Add day-by-day challenges (e.g. a 30-day calisthenics challenge)

Revision ID: add_challenges
Revises: add_meal_macros
Create Date: 2026-11-29 00:00:00.000000

Two new tables and nothing else touched. A challenge is a plan: completion is
derived from logged sessions, never stored, so there is no history here to
lose on a downgrade.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "add_challenges"
down_revision: str | None = "add_meal_macros"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("length_days", sa.Integer(), nullable=False),
        sa.Column("rest_days", sa.String(255), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_challenges_user_id", "challenges", ["user_id"])
    op.create_table(
        "challenge_targets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "challenge_id",
            sa.Integer(),
            sa.ForeignKey(
                "challenges.id",
                ondelete="CASCADE",
                name="fk_challenge_targets_challenge_id",
            ),
            nullable=False,
        ),
        sa.Column("day_number", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=True),
        sa.Column(
            "catalog_id",
            sa.Integer(),
            sa.ForeignKey(
                "exercise_catalog.id", name="fk_challenge_targets_catalog_id"
            ),
            nullable=True,
        ),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("target_reps", sa.Integer(), nullable=True),
        sa.Column("target_seconds", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(255), nullable=True),
    )
    op.create_index(
        "ix_challenge_targets_challenge_id", "challenge_targets", ["challenge_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_challenge_targets_challenge_id", table_name="challenge_targets")
    op.drop_table("challenge_targets")
    op.drop_index("ix_challenges_user_id", table_name="challenges")
    op.drop_table("challenges")
