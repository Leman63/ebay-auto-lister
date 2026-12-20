from datetime import datetime, timezone

from sqlalchemy import Column, LargeBinary
from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EbayItem(SQLModel, table=True):
    __tablename__ = "ebay_item"

    id: str = Field(primary_key=True)
    sku: str = Field(unique=True, index=True)
    condition: str
    quantity: int = Field(default=1, ge=1)
    user_price: float | None = Field(default=None, ge=0)
    # received -> generating -> pending_review -> approved -> published | rejected | error
    status: str = Field(default="received", index=True)
    execution_id: str | None = Field(default=None, index=True)
    ebay_listing_id: str | None = None
    ebay_listing_url: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class EbayItemPhoto(SQLModel, table=True):
    __tablename__ = "ebay_item_photo"

    id: int | None = Field(default=None, primary_key=True)
    item_id: str = Field(index=True)
    filename: str
    content_type: str
    data: bytes = Field(sa_column=Column(LargeBinary))


class EbayListing(SQLModel, table=True):
    __tablename__ = "ebay_listing"

    id: int | None = Field(default=None, primary_key=True)
    item_id: str = Field(unique=True, index=True)
    title: str
    description: str
    category_id: str
    category_name: str | None = None
    aspects: str = Field(default="{}")
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    # Final price chosen by the human (falls back to the AI suggestion).
    price: float | None = Field(default=None, ge=0)
    # pending_review -> approved -> published | rejected | error
    status: str = Field(default="pending_review", index=True)
    ebay_offer_id: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
