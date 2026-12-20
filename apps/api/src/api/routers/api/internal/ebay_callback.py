from typing import Annotated

from db import get_session_maker
from db.accessors import ebay as ebay_db
from env.ebay import env as ebay_env
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlmodel.ext.asyncio.session import AsyncSession

router = APIRouter()


async def get_session():
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


async def check_internal_token(x_internal_token: Annotated[str | None, Header()] = None) -> None:
    expected = ebay_env.internal_api_token
    if not expected or x_internal_token != expected:
        raise HTTPException(status_code=401, detail="invalid internal token")


class DraftIn(BaseModel):
    item_id: str
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1)
    category_id: str
    category_name: str | None = None
    aspects: dict = Field(default_factory=dict)
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)


class ResultIn(BaseModel):
    item_id: str
    status: str
    ebay_listing_id: str | None = None
    ebay_listing_url: str | None = None
    error: str | None = None


@router.post(
    "/ebay_callback/draft",
    operation_id="ebay_callback_draft",
    summary="Worker reports the AI-generated draft",
    dependencies=[Depends(check_internal_token)],
)
async def callback_draft(session: SessionDep, body: DraftIn) -> dict:
    item = await ebay_db.get_item(session, body.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    await ebay_db.save_listing_draft(
        session,
        item_id=body.item_id,
        title=body.title,
        description=body.description,
        category_id=body.category_id,
        category_name=body.category_name,
        aspects=body.aspects,
        price_min=body.price_min,
        price_max=body.price_max,
    )
    await ebay_db.set_item_status(session, body.item_id, status="pending_review")
    return {"ok": True}


@router.post(
    "/ebay_callback/result",
    operation_id="ebay_callback_result",
    summary="Worker reports the eBay publication result",
    dependencies=[Depends(check_internal_token)],
)
async def callback_result(session: SessionDep, body: ResultIn) -> dict:
    item = await ebay_db.get_item(session, body.item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="item not found")
    await ebay_db.set_item_status(
        session,
        body.item_id,
        status=body.status,
        ebay_listing_id=body.ebay_listing_id,
        ebay_listing_url=body.ebay_listing_url,
        error=body.error,
    )
    if body.status == "published":
        await ebay_db.set_listing_status(session, body.item_id, status="published")
    elif body.status == "rejected":
        await ebay_db.set_listing_status(session, body.item_id, status="rejected")
    else:
        await ebay_db.set_listing_status(session, body.item_id, status="error", error=body.error)
    return {"ok": True}
