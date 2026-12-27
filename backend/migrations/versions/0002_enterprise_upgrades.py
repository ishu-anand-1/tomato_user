"""Enterprise upgrades: transactional outbox_events, order_reviews, and analytics/retention indexes.

Revision ID: 0002_enterprise_upgrades
Revises: 0001_initial_schema
Create Date: 2026-12-25 16:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_enterprise_upgrades"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Transactional outbox table for durable business/realtime event publishing
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("aggregate_type", sa.String(length=48), nullable=False),
        sa.Column("aggregate_id", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("channel", sa.String(length=200), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"])
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"])
    op.create_index(
        "ix_outbox_pending",
        "outbox_events",
        ["status", "created_at"],
        postgresql_where=sa.text("status = 'PENDING'"),
    )

    # Post-delivery customer reviews (strictly one review per order)
    op.create_table(
        "order_reviews",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("restaurant_id", sa.Uuid(as_uuid=True), sa.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rider_id", sa.Uuid(as_uuid=True), sa.ForeignKey("riders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("restaurant_rating", sa.Integer(), nullable=False),
        sa.Column("rider_rating", sa.Integer(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("order_id", name="uq_order_reviews_order_id"),
        sa.CheckConstraint("restaurant_rating >= 1 AND restaurant_rating <= 5", name="ck_review_rest_rating"),
        sa.CheckConstraint(
            "rider_rating IS NULL OR (rider_rating >= 1 AND rider_rating <= 5)",
            name="ck_review_rider_rating",
        ),
    )
    op.create_index("ix_order_reviews_customer_id", "order_reviews", ["customer_id"])
    op.create_index("ix_order_reviews_restaurant_id", "order_reviews", ["restaurant_id"])

    # Additional indexes for SQL analytics & retention cleanup
    op.create_index("ix_orders_created_payment", "orders", ["created_at", "payment_status"])
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_orders_created_payment", table_name="orders")
    op.drop_table("order_reviews")
    op.drop_table("outbox_events")
