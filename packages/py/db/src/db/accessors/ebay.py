import json
from datetime import datetime, timezone

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from db.models.ebay import EbayItem, EbayItemPhoto, EbayListing


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def create_item(
    session: AsyncSession,
    *,
    item_id: str,
    sku: str,
    condition: str,
    quantity: int,
    user_price: float | None,
    photos: list[tuple[str, str, bytes]],
) -> EbayItem:
    item = EbayItem(
        id=item_id,
        sku=sku,
        condition=condition,
        quantity=quantity,
        user_price=user_price,
    )
    session.add(item)
    for filename, content_type, data in photos:
        session.add(
            EbayItemPhoto(item_id=item_id, filename=filename, content_type=content_type, data=data)
        )
    await session.commit()
    await session.refresh(item)
    return item


async def get_item(session: AsyncSession, item_id: str) -> EbayItem | None:
    return await session.get(EbayItem, item_id)


async def list_items(session: AsyncSession) -> list[EbayItem]:
    result = await session.exec(select(EbayItem).order_by(EbayItem.created_at.desc()))
    return list(result.all())


async def get_photos(session: AsyncSession, item_id: str) -> list[EbayItemPhoto]:
    result = await session.exec(
        select(EbayItemPhoto).where(EbayItemPhoto.item_id == item_id).order_by(EbayItemPhoto.id)
    )
    return list(result.all())


async def set_item_status(
    session: AsyncSession,
    item_id: str,
    *,
    status: str,
    execution_id: str | None = None,
    ebay_listing_id: str | None = None,
    ebay_listing_url: str | None = None,
    error: str | None = None,
) -> EbayItem | None:
    item = await session.get(EbayItem, item_id)
    if item is None:
        return None
    item.status = status
    item.updated_at = _utcnow()
    if execution_id is not None:
        item.execution_id = execution_id
    if ebay_listing_id is not None:
        item.ebay_listing_id = ebay_listing_id
    if ebay_listing_url is not None:
        item.ebay_listing_url = ebay_listing_url
    if error is not None:
        item.error = error
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return item


async def get_listing_by_item(session: AsyncSession, item_id: str) -> EbayListing | None:
    result = await session.exec(select(EbayListing).where(EbayListing.item_id == item_id))
    return result.first()


async def save_listing_draft(
    session: AsyncSession,
    *,
    item_id: str,
    title: str,
    description: str,
    category_id: str,
    category_name: str | None,
    aspects: dict,
    price_min: float | None,
    price_max: float | None,
) -> EbayListing:
    listing = await get_listing_by_item(session, item_id)
    if listing is None:
        listing = EbayListing(
            item_id=item_id,
            title=title,
            description=description,
            category_id=category_id,
            category_name=category_name,
            aspects=json.dumps(aspects, ensure_ascii=False),
            price_min=price_min,
            price_max=price_max,
        )
    else:
        listing.title = title
        listing.description = description
        listing.category_id = category_id
        listing.category_name = category_name
        listing.aspects = json.dumps(aspects, ensure_ascii=False)
        listing.price_min = price_min
        listing.price_max = price_max
        listing.status = "pending_review"
        listing.updated_at = _utcnow()
    session.add(listing)
    await session.commit()
    await session.refresh(listing)
    return listing


async def approve_listing(
    session: AsyncSession,
    *,
    item_id: str,
    title: str,
    description: str,
    category_id: str,
    price: float,
) -> EbayListing | None:
    listing = await get_listing_by_item(session, item_id)
    if listing is None:
        return None
    listing.title = title
    listing.description = description
    listing.category_id = category_id
    listing.price = price
    listing.status = "approved"
    listing.updated_at = _utcnow()
    session.add(listing)
    await session.commit()
    await session.refresh(listing)
    return listing


async def set_listing_status(
    session: AsyncSession,
    item_id: str,
    *,
    status: str,
    ebay_offer_id: str | None = None,
    error: str | None = None,
) -> EbayListing | None:
    listing = await get_listing_by_item(session, item_id)
    if listing is None:
        return None
    listing.status = status
    listing.updated_at = _utcnow()
    if ebay_offer_id is not None:
        listing.ebay_offer_id = ebay_offer_id
    if error is not None:
        listing.error = error
    session.add(listing)
    await session.commit()
    await session.refresh(listing)
    return listing
