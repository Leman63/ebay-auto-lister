"""ebay item, photo and listing tables

Revision ID: 3f9a1c2d4e5b
Revises:
Create Date: 2026-01-01 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "3f9a1c2d4e5b"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ebay_item",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("sku", sa.String(), nullable=False, unique=True),
        sa.Column("condition", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("user_price", sa.Float(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("execution_id", sa.String(), nullable=True),
        sa.Column("ebay_listing_id", sa.String(), nullable=True),
        sa.Column("ebay_listing_url", sa.String(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ebay_item_sku", "ebay_item", ["sku"], unique=True)
    op.create_index("ix_ebay_item_status", "ebay_item", ["status"])
    op.create_index("ix_ebay_item_execution_id", "ebay_item", ["execution_id"])
    op.create_table(
        "ebay_item_photo",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("item_id", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
    )
    op.create_index("ix_ebay_item_photo_item_id", "ebay_item_photo", ["item_id"])
    op.create_table(
        "ebay_listing",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("item_id", sa.String(), nullable=False, unique=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("category_id", sa.String(), nullable=False),
        sa.Column("category_name", sa.String(), nullable=True),
        sa.Column("aspects", sa.String(), nullable=False),
        sa.Column("price_min", sa.Float(), nullable=True),
        sa.Column("price_max", sa.Float(), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("ebay_offer_id", sa.String(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ebay_listing_item_id", "ebay_listing", ["item_id"], unique=True)
    op.create_index("ix_ebay_listing_status", "ebay_listing", ["status"])


def downgrade() -> None:
    op.drop_index("ix_ebay_listing_status", table_name="ebay_listing")
    op.drop_index("ix_ebay_listing_item_id", table_name="ebay_listing")
    op.drop_table("ebay_listing")
    op.drop_index("ix_ebay_item_photo_item_id", table_name="ebay_item_photo")
    op.drop_table("ebay_item_photo")
    op.drop_index("ix_ebay_item_execution_id", table_name="ebay_item")
    op.drop_index("ix_ebay_item_status", table_name="ebay_item")
    op.drop_index("ix_ebay_item_sku", table_name="ebay_item")
    op.drop_table("ebay_item")
