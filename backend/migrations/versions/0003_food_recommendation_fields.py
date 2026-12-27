"""Add optional semantic food metadata on menu_items and conversation memory JSON on support_conversations.

Revision ID: 0003_food_recommendation_fields
Revises: 0002_enterprise_upgrades
Create Date: 2026-12-27 09:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_food_recommendation_fields"
down_revision: Union[str, None] = "0002_enterprise_upgrades"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("menu_items", sa.Column("ingredients", sa.Text(), nullable=True))
    op.add_column("menu_items", sa.Column("flavor_tags", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("menu_items", sa.Column("cuisine_tag", sa.String(length=80), nullable=True))
    op.add_column("menu_items", sa.Column("food_category", sa.String(length=80), nullable=True))
    op.add_column("menu_items", sa.Column("preparation_style", sa.String(length=80), nullable=True))
    op.add_column("menu_items", sa.Column("spice_level", sa.String(length=32), nullable=True))
    op.add_column("menu_items", sa.Column("dietary_tags", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_index("ix_menu_items_food_category", "menu_items", ["food_category"])
    op.create_index("ix_menu_items_spice_level", "menu_items", ["spice_level"])

    op.add_column(
        "support_conversations",
        sa.Column("context_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("support_conversations", "context_metadata")
    op.drop_index("ix_menu_items_spice_level", table_name="menu_items")
    op.drop_index("ix_menu_items_food_category", table_name="menu_items")
    op.drop_column("menu_items", "dietary_tags")
    op.drop_column("menu_items", "spice_level")
    op.drop_column("menu_items", "preparation_style")
    op.drop_column("menu_items", "food_category")
    op.drop_column("menu_items", "cuisine_tag")
    op.drop_column("menu_items", "flavor_tags")
    op.drop_column("menu_items", "ingredients")
