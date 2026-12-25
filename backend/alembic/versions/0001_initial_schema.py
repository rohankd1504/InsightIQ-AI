"""Initial InsightIQ AI PostgreSQL-compatible schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-23
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False, server_default=""),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "datasets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("file_format", sa.String(20), nullable=False, server_default="csv"),
        sa.Column("row_count", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("column_count", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True, server_default="0"),
        sa.Column("is_sample", sa.Boolean(), nullable=True, server_default=sa.text("false")),
        sa.Column("is_cleaned", sa.Boolean(), nullable=True, server_default=sa.text("false")),
        sa.Column("parent_dataset_id", sa.String(36), nullable=True),
        sa.Column("columns_meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_datasets_owner_id", "datasets", ["owner_id"])

    op.create_table(
        "preprocessing_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("output_dataset_id", sa.String(36), nullable=True),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_preprocessing_runs_dataset_id", "preprocessing_runs", ["dataset_id"])

    op.create_table(
        "ml_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("task_type", sa.String(32), nullable=False),
        sa.Column("target_column", sa.String(255), nullable=True),
        sa.Column("feature_columns", sa.JSON(), nullable=True),
        sa.Column("best_model_name", sa.String(128), nullable=False),
        sa.Column("model_path", sa.Text(), nullable=True),
        sa.Column("metrics_comparison", sa.JSON(), nullable=True),
        sa.Column("best_metrics", sa.JSON(), nullable=True),
        sa.Column("confusion_matrix", sa.JSON(), nullable=True),
        sa.Column("roc_curve", sa.JSON(), nullable=True),
        sa.Column("residuals", sa.JSON(), nullable=True),
        sa.Column("cluster_summary", sa.JSON(), nullable=True),
        sa.Column("feature_importance", sa.JSON(), nullable=True),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_ml_runs_dataset_id", "ml_runs", ["dataset_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dataset_id", sa.String(36), sa.ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("provider_used", sa.String(64), nullable=True, server_default="built-in"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chat_messages_dataset_id", "chat_messages", ["dataset_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_messages_dataset_id", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_ml_runs_dataset_id", table_name="ml_runs")
    op.drop_table("ml_runs")
    op.drop_index("ix_preprocessing_runs_dataset_id", table_name="preprocessing_runs")
    op.drop_table("preprocessing_runs")
    op.drop_index("ix_datasets_owner_id", table_name="datasets")
    op.drop_table("datasets")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
