"""Add persisted incident investigation records.

Revision ID: 002_incident_records
Revises: 001_initial_platform
"""

from alembic import op
import sqlalchemy as sa

revision = "002_incident_records"
down_revision = "001_initial_platform"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "incident_records",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("scenario", sa.String(256), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("severity", sa.String(16), nullable=True),
        sa.Column("incident_summary", sa.Text(), nullable=True),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("proposed_fix", sa.Text(), nullable=True),
        sa.Column("model", sa.String(128), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("error_type", sa.String(128), nullable=True),
        sa.Column("trace_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incident_records_scenario", "incident_records", ["scenario"])
    op.create_index("ix_incident_records_status", "incident_records", ["status"])
    op.create_index("ix_incident_records_trace_id", "incident_records", ["trace_id"])
    op.create_index("ix_incident_records_created_at", "incident_records", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_incident_records_created_at", table_name="incident_records")
    op.drop_index("ix_incident_records_trace_id", table_name="incident_records")
    op.drop_index("ix_incident_records_status", table_name="incident_records")
    op.drop_index("ix_incident_records_scenario", table_name="incident_records")
    op.drop_table("incident_records")
