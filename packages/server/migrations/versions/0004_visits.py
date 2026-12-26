"""Private visit tasks and simulated points."""

import sqlalchemy as sa
from alembic import op

revision = "0004_visits"
down_revision = "0003_engagement"


def upgrade():
    op.create_table(
        "visit_demo_accounts",
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("available", sa.Integer(), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("available>=0 AND reserved>=0"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_table(
        "visit_tasks",
        sa.Column("requester_id", sa.String(), nullable=False),
        sa.Column("helper_id", sa.String(), nullable=True),
        sa.Column("place_id", sa.String(), nullable=False),
        sa.Column("place_name", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_visit_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("private_rule", sa.String(), nullable=False),
        sa.Column("decision", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("next_action_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("reward_state", sa.String(), nullable=False),
        sa.Column("revision", sa.JSON(), nullable=False),
        sa.Column("rules_version", sa.Integer(), nullable=False),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("amount BETWEEN 1 AND 20"),
        sa.ForeignKeyConstraint(
            ["helper_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["place_id"],
            ["places.id"],
        ),
        sa.ForeignKeyConstraint(
            ["requester_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_visit_due", "visit_tasks", ["status", "next_action_at"], unique=False
    )
    op.create_index(
        op.f("ix_visit_tasks_helper_id"), "visit_tasks", ["helper_id"], unique=False
    )
    op.create_index(
        op.f("ix_visit_tasks_place_id"), "visit_tasks", ["place_id"], unique=False
    )
    op.create_index(
        op.f("ix_visit_tasks_requester_id"),
        "visit_tasks",
        ["requester_id"],
        unique=False,
    )
    op.create_table(
        "visit_claims",
        sa.Column("task_id", sa.String(), nullable=False),
        sa.Column("helper_id", sa.String(), nullable=False),
        sa.Column("active_helper", sa.String(), nullable=True),
        sa.Column("active_task", sa.String(), nullable=True),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proximity", sa.String(), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["helper_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["visit_tasks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("active_helper"),
        sa.UniqueConstraint("active_task"),
        sa.UniqueConstraint("task_id", "helper_id"),
    )
    op.create_index(
        op.f("ix_visit_claims_task_id"), "visit_claims", ["task_id"], unique=False
    )
    op.create_table(
        "visit_disputes",
        sa.Column("task_id", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("assigned_to", sa.String(), nullable=True),
        sa.Column("verdict", sa.String(), nullable=True),
        sa.Column("explanation", sa.String(), nullable=True),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assigned_to"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["visit_tasks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id"),
    )
    op.create_table(
        "visit_events",
        sa.Column("task_id", sa.String(), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["visit_tasks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_visit_events_task_id"), "visit_events", ["task_id"], unique=False
    )
    op.create_table(
        "visit_ledger",
        sa.Column("business_key", sa.String(), nullable=False),
        sa.Column("task_id", sa.String(), nullable=True),
        sa.Column("owner_id", sa.String(), nullable=False),
        sa.Column("recipient_id", sa.String(), nullable=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["visit_tasks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_key"),
    )
    op.create_index(
        op.f("ix_visit_ledger_owner_id"), "visit_ledger", ["owner_id"], unique=False
    )
    op.create_index(
        op.f("ix_visit_ledger_recipient_id"),
        "visit_ledger",
        ["recipient_id"],
        unique=False,
    )
    op.create_table(
        "visit_reports",
        sa.Column("claim_id", sa.String(), nullable=False),
        sa.Column("task_id", sa.String(), nullable=False),
        sa.Column("edition", sa.Integer(), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("media_ids", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["claim_id"],
            ["visit_claims.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["visit_tasks.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("claim_id", "edition"),
    )
    op.create_index(
        op.f("ix_visit_reports_task_id"), "visit_reports", ["task_id"], unique=False
    )


def downgrade():
    op.drop_index(op.f("ix_visit_reports_task_id"), table_name="visit_reports")
    op.drop_table("visit_reports")
    op.drop_index(op.f("ix_visit_ledger_recipient_id"), table_name="visit_ledger")
    op.drop_index(op.f("ix_visit_ledger_owner_id"), table_name="visit_ledger")
    op.drop_table("visit_ledger")
    op.drop_index(op.f("ix_visit_events_task_id"), table_name="visit_events")
    op.drop_table("visit_events")
    op.drop_table("visit_disputes")
    op.drop_index(op.f("ix_visit_claims_task_id"), table_name="visit_claims")
    op.drop_table("visit_claims")
    op.drop_index(op.f("ix_visit_tasks_requester_id"), table_name="visit_tasks")
    op.drop_index(op.f("ix_visit_tasks_place_id"), table_name="visit_tasks")
    op.drop_index(op.f("ix_visit_tasks_helper_id"), table_name="visit_tasks")
    op.drop_index("ix_visit_due", table_name="visit_tasks")
    op.drop_table("visit_tasks")
    op.drop_table("visit_demo_accounts")
