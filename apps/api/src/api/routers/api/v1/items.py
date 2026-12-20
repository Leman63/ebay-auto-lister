import base64
import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

from db import get_session_maker
from db.accessors import ebay as ebay_db
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from mistralai_capabilities.workflows.client import get_client, start_workflow
from pydantic import BaseModel, Field
from sqlmodel.ext.asyncio.session import AsyncSession
from worker.workflows.publish_item import PhotoData, PublishItemInput, PublishItemWorkflow

router = APIRouter()


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]

CONDITIONS = ("new", "new_other", "manufacturer_refurbished", "seller_refurbished", "like_new", "very_good", "good", "acceptable")


class ItemOut(BaseModel):
    id: str
    sku: str
    condition: str
    quantity: int
    user_price: float | None
    status: str
    ebay_listing_id: str | None
    ebay_listing_url: str | None
    error: str | None


class ListingOut(BaseModel):
    title: str
    description: str
    category_id: str
    category_name: str | None
    aspects: dict
    price_min: float | None
    price_max: float | None
    price: float | None
    status: str
    error: str | None


class ItemDetailOut(BaseModel):
    item: ItemOut
    photos: list[str]
    listing: ListingOut | None


class ApproveIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1)
    category_id: str = Field(min_length=1)
    price: float = Field(gt=0)


def _to_out(item) -> ItemOut:
    return ItemOut(
        id=item.id,
        sku=item.sku,
        condition=item.condition,
        quantity=item.quantity,
        user_price=item.user_price,
        status=item.status,
        ebay_listing_id=item.ebay_listing_id,
        ebay_listing_url=item.ebay_listing_url,
        error=item.error,
    )


@router.post("/items", operation_id="create_item", summary="Upload an item and start the listing workflow")
async def create_item(
    session: SessionDep,
    photos: Annotated[list[UploadFile], File()],
    condition: Annotated[str, Form()],
    quantity: Annotated[int, Form(ge=1)] = 1,
    price: Annotated[float | None, Form(ge=0)] = None,
) -> ItemOut:
    if condition not in CONDITIONS:
        raise HTTPException(status_code=422, detail=f"condition must be one of {CONDITIONS}")
    if not photos:
        raise HTTPException(status_code=422, detail="at least one photo is required")
    if len(photos) > 12:
        raise HTTPException(status_code=422, detail="at most 12 photos per item")

    item_id = uuid.uuid4().hex
    sku = f"ITEM-{item_id[:12].upper()}"
    stored = []
    for photo in photos:
        data = await photo.read()
        if len(data) > 10 * 1024 * 1024:
            raise HTTPException(status_code=422, detail=f"{photo.filename}: photo larger than 10 MB")
        stored.append((photo.filename or "photo.jpg", photo.content_type or "image/jpeg", data))

    item = await ebay_db.create_item(
        session,
        item_id=item_id,
        sku=sku,
        condition=condition,
        quantity=quantity,
        user_price=price,
        photos=stored,
    )

    photo_models = [
        PhotoData(
            filename=filename,
            content_type=content_type,
            data_b64=base64.b64encode(data).decode("ascii"),
        )
        for filename, content_type, data in stored
    ]
    workflow_input = PublishItemInput(
        item_id=item.id,
        sku=item.sku,
        condition=item.condition,
        quantity=item.quantity,
        user_price=item.user_price,
        photos=photo_models,
    )
    try:
        run = await start_workflow(
            PublishItemWorkflow,
            workflow_input,
            wait_for_result=False,
            execution_id=f"item-{item.id}",
        )
        await ebay_db.set_item_status(session, item.id, status="generating", execution_id=run.execution_id)
        item = await ebay_db.get_item(session, item.id)
    except Exception as exc:
        await ebay_db.set_item_status(session, item.id, status="error", error=str(exc))
        item = await ebay_db.get_item(session, item.id)
    return _to_out(item)


@router.get("/items", operation_id="list_items", summary="List all items, newest first")
async def list_items(session: SessionDep) -> list[ItemOut]:
    items = await ebay_db.list_items(session)
    return [_to_out(item) for item in items]


@router.get("/items/{item_id}", operation_id="get_item", summary="One item with its photos and AI draft")
async def get_item(session: SessionDep, item_id: str) -> ItemDetailOut:
    item = await ebay_db.get_item(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    photos = await ebay_db.get_photos(session, item_id)
    listing = await ebay_db.get_listing_by_item(session, item_id)
    listing_out = None
    if listing is not None:
        import json

        listing_out = ListingOut(
            title=listing.title,
            description=listing.description,
            category_id=listing.category_id,
            category_name=listing.category_name,
            aspects=json.loads(listing.aspects),
            price_min=listing.price_min,
            price_max=listing.price_max,
            price=listing.price,
            status=listing.status,
            error=listing.error,
        )
    return ItemDetailOut(
        item=_to_out(item),
        photos=[
            f"data:{photo.content_type};base64,{base64.b64encode(photo.data).decode('ascii')}"
            for photo in photos
        ],
        listing=listing_out,
    )


@router.post("/items/{item_id}/approve", operation_id="approve_item", summary="Approve the draft and publish to eBay")
async def approve_item(session: SessionDep, item_id: str, body: ApproveIn) -> ItemOut:
    item = await ebay_db.get_item(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    listing = await ebay_db.get_listing_by_item(session, item_id)
    if listing is None:
        raise HTTPException(status_code=409, detail="no draft to approve yet")
    listing = await ebay_db.approve_listing(
        session,
        item_id=item_id,
        title=body.title,
        description=body.description,
        category_id=body.category_id,
        price=body.price,
    )
    await ebay_db.set_item_status(session, item_id, status="approved")
    if item.execution_id:
        client = await get_client()
        await client.workflows.executions.signal_workflow_execution_async(
            execution_id=item.execution_id,
            name="approve",
            input={
                "title": body.title,
                "description": body.description,
                "category_id": body.category_id,
                "price": body.price,
                "aspects": __import__("json").loads(listing.aspects),
            },
        )
    item = await ebay_db.get_item(session, item_id)
    return _to_out(item)


@router.post("/items/{item_id}/reject", operation_id="reject_item", summary="Reject the draft")
async def reject_item(session: SessionDep, item_id: str) -> ItemOut:
    item = await ebay_db.get_item(session, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    await ebay_db.set_listing_status(session, item_id, status="rejected")
    await ebay_db.set_item_status(session, item_id, status="rejected")
    if item.execution_id:
        client = await get_client()
        await client.workflows.executions.signal_workflow_execution_async(
            execution_id=item.execution_id,
            name="reject",
            input={},
        )
    item = await ebay_db.get_item(session, item_id)
    return _to_out(item)
