import base64
import json
import math
from datetime import timedelta

import mistralai.workflows as workflows
from env.ebay import env as ebay_env
from mistralai.workflows.plugins.mistralai import (
    ChatCompletionRequest,
    SystemMessage,
    UserMessage,
    chat_parse_to_model,
)
from pydantic import BaseModel, Field

MODEL = "mistral-large-latest"

EBAY_API_BASE = {
    "production": "https://api.ebay.com",
    "sandbox": "https://api.sandbox.ebay.com",
}

CONDITION_MAP = {
    "new": "NEW",
    "new_other": "NEW_OTHER",
    "manufacturer_refurbished": "MANUFACTURER_REFURBISHED",
    "seller_refurbished": "SELLER_REFURBISHED",
    "like_new": "LIKE_NEW",
    "very_good": "VERY_GOOD",
    "good": "GOOD",
    "acceptable": "ACCEPTABLE",
}


class PhotoData(BaseModel):
    filename: str
    content_type: str
    data_b64: str


class PublishItemInput(BaseModel):
    item_id: str
    sku: str
    condition: str
    quantity: int = Field(ge=1)
    user_price: float | None = Field(default=None, ge=0)
    photos: list[PhotoData] = Field(min_length=1, max_length=12)


class ListingDraft(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1)
    category_id: str
    category_name: str | None = None
    aspects: dict[str, list[str]] = Field(default_factory=dict)
    reasoning: str | None = None


class Approval(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1)
    category_id: str
    price: float = Field(gt=0)
    aspects: dict[str, list[str]] = Field(default_factory=dict)


class PublishItemResult(BaseModel):
    status: str
    ebay_listing_id: str | None = None
    ebay_listing_url: str | None = None
    error: str | None = None


def price_range(prices: list[float]) -> tuple[float | None, float | None]:
    """10th and 90th percentile of comparable prices, rounded to 2 decimals."""
    if not prices:
        return None, None
    ordered = sorted(prices)
    low = ordered[max(0, math.floor(0.1 * (len(ordered) - 1)))]
    high = ordered[min(len(ordered) - 1, math.ceil(0.9 * (len(ordered) - 1)))]
    return round(low, 2), round(high, 2)


SYSTEM_PROMPT = """Tu es un expert des ventes sur eBay France. À partir des photos d'un objet et de son état,
tu dois produire le brouillon d'une annonce eBay.

Règles:
- Le titre doit faire au maximum 80 caractères, en français, avec la marque et le modèle quand ils sont visibles.
- La description est en français, structurée, honnête: état, défauts visibles, ce qui est inclus. N'invente aucun fait (marque, modèle, dimensions, fonctions) que les photos ne permettent pas de confirmer.
- category_id est l'identifiant de catégorie eBay le plus pertinent (exemple: "175672" pour une montre).
- aspects est un dictionnaire d'attributs eBay pertinents pour la catégorie (exemple: {"Marque": ["Nike"]}).
- reasoning explique brièvement en une phrase le choix de la catégorie.
"""


@workflows.activity(start_to_close_timeout=timedelta(seconds=180), retry_policy_max_attempts=2)
async def generate_listing_draft(inp: PublishItemInput) -> ListingDraft:
    content: list[dict] = [
        {
            "type": "text",
            "text": (
                f"État de l'objet: {inp.condition}. Quantité: {inp.quantity}. "
                f"Prix demandé par le vendeur: {inp.user_price} EUR (indication, pas une obligation). "
                "Analyse les photos et produis le brouillon d'annonce."
            ),
        }
    ]
    for photo in inp.photos:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{photo.content_type};base64,{photo.data_b64}"},
            }
        )
    request = ChatCompletionRequest(
        model=MODEL,
        messages=[
            SystemMessage(content=SYSTEM_PROMPT),
            UserMessage(content=content),
        ],
        temperature=0.2,
    )
    return await chat_parse_to_model(ListingDraft, request)


@workflows.activity(start_to_close_timeout=timedelta(seconds=60), retry_policy_max_attempts=2)
async def suggest_price(title: str, user_price: float | None) -> tuple[float | None, float | None]:
    import httpx

    base = EBAY_API_BASE.get(ebay_env.ebay_environment, EBAY_API_BASE["sandbox"])
    token = await _ebay_app_token(base)
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            f"{base}/buy/browse/v1/item_summary/search",
            params={"q": title[:80], "limit": "50"},
            headers={
                "Authorization": f"Bearer {token}",
                "X-EBAY-C-MARKETPLACE-ID": ebay_env.ebay_marketplace_id,
            },
        )
        response.raise_for_status()
        summaries = response.json().get("itemSummaries", [])
    prices = [
        float(s["price"]["value"])
        for s in summaries
        if s.get("price", {}).get("currency") == "EUR"
    ]
    low, high = price_range(prices)
    if user_price is not None:
        low = user_price if low is None else min(low, user_price)
        high = user_price if high is None else max(high, user_price)
    return low, high


async def _ebay_app_token(base: str) -> str:
    import httpx

    credentials = base64.b64encode(
        f"{ebay_env.ebay_client_id}:{ebay_env.ebay_client_secret}".encode()
    ).decode("ascii")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{base}/identity/v1/oauth2/token",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "client_credentials",
                "scope": "https://api.ebay.com/oauth/api_scope",
            },
        )
        response.raise_for_status()
        return response.json()["access_token"]


async def _ebay_user_token(base: str) -> str:
    import httpx

    credentials = base64.b64encode(
        f"{ebay_env.ebay_client_id}:{ebay_env.ebay_client_secret}".encode()
    ).decode("ascii")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{base}/identity/v1/oauth2/token",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": ebay_env.ebay_user_refresh_token,
            },
        )
        response.raise_for_status()
        return response.json()["access_token"]


@workflows.activity(start_to_close_timeout=timedelta(seconds=60), retry_policy_max_attempts=1)
async def report_draft(
    item_id: str, draft: ListingDraft, price_min: float | None, price_max: float | None
) -> None:
    import httpx

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{ebay_env.api_internal_url}/api/ebay_callback/draft",
            headers={"X-Internal-Token": ebay_env.internal_api_token or ""},
            json={
                "item_id": item_id,
                "title": draft.title,
                "description": draft.description,
                "category_id": draft.category_id,
                "category_name": draft.category_name,
                "aspects": draft.aspects,
                "price_min": price_min,
                "price_max": price_max,
            },
        )
        response.raise_for_status()


@workflows.activity(start_to_close_timeout=timedelta(seconds=300), retry_policy_max_attempts=2)
async def publish_to_ebay(inp: PublishItemInput, approval: Approval) -> PublishItemResult:
    import httpx

    base = EBAY_API_BASE.get(ebay_env.ebay_environment, EBAY_API_BASE["sandbox"])
    token = await _ebay_user_token(base)
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-EBAY-C-MARKETPLACE-ID": ebay_env.ebay_marketplace_id,
    }
    async with httpx.AsyncClient(timeout=60) as client:
        existing = await client.get(
            f"{base}/sell/inventory/v0/inventory_item/{inp.sku}", headers=headers
        )
        if existing.status_code == 200:
            pass
        else:
            create_response = await client.put(
                f"{base}/sell/inventory/v0/inventory_item/{inp.sku}",
                headers=headers,
                json={
                    "availability": {"shipToLocationAvailability": {"quantity": inp.quantity}},
                    "condition": CONDITION_MAP.get(inp.condition, "VERY_GOOD"),
                    "product": {
                        "title": approval.title,
                        "description": approval.description,
                        "aspects": approval.aspects,
                    },
                },
            )
            create_response.raise_for_status()

        offer_response = await client.post(
            f"{base}/sell/inventory/v0/offer",
            headers=headers,
            json={
                "sku": inp.sku,
                "marketplaceId": ebay_env.ebay_marketplace_id,
                "format": "FIXED_PRICE",
                "availableQuantity": inp.quantity,
                "categoryId": approval.category_id,
                "pricingSummary": {"price": {"value": f"{approval.price:.2f}", "currency": "EUR"}},
                "listingPolicies": {
                    "fulfillmentPolicyId": ebay_env.ebay_fulfillment_policy_id,
                    "paymentPolicyId": ebay_env.ebay_payment_policy_id,
                    "returnPolicyId": ebay_env.ebay_return_policy_id,
                },
                "listingDuration": "GTC",
            },
        )
        offer_response.raise_for_status()
        offer_id = offer_response.json()["offerId"]

        publish_response = await client.post(
            f"{base}/sell/inventory/v0/offer/{offer_id}/publish", headers=headers, json={}
        )
        publish_response.raise_for_status()
        listing_id = publish_response.json().get("listingId")
    return PublishItemResult(
        status="published",
        ebay_listing_id=listing_id,
        ebay_listing_url=(
            f"https://www.ebay.fr/itm/{listing_id}" if listing_id else None
        ),
    )


@workflows.activity(start_to_close_timeout=timedelta(seconds=60), retry_policy_max_attempts=1)
async def report_result(item_id: str, result: PublishItemResult) -> None:
    import httpx

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{ebay_env.api_internal_url}/api/ebay_callback/result",
            headers={"X-Internal-Token": ebay_env.internal_api_token or ""},
            json={
                "item_id": item_id,
                "status": result.status,
                "ebay_listing_id": result.ebay_listing_id,
                "ebay_listing_url": result.ebay_listing_url,
                "error": result.error,
            },
        )
        response.raise_for_status()


@workflows.workflow.define(name="publish_item")
class PublishItemWorkflow:
    def __init__(self) -> None:
        self._approval: Approval | None = None
        self._rejected: bool = False

    @workflows.workflow.entrypoint
    async def run(self, inp: PublishItemInput) -> PublishItemResult:
        draft = await generate_listing_draft(inp)
        price_min, price_max = await suggest_price(draft.title, inp.user_price)
        await report_draft(inp.item_id, draft, price_min, price_max)

        await workflows.workflow.wait_condition(
            lambda: self._approval is not None or self._rejected,
            timeout=timedelta(days=7),
            timeout_summary="waiting for human approval of the draft",
        )

        if self._rejected or self._approval is None:
            result = PublishItemResult(status="rejected")
        else:
            try:
                result = await publish_to_ebay(inp, self._approval)
            except Exception as exc:
                result = PublishItemResult(status="error", error=str(exc))
        await report_result(inp.item_id, result)
        return result

    @workflows.workflow.signal(name="approve")
    async def on_approve(self, approval: Approval) -> None:
        self._approval = approval

    @workflows.workflow.signal(name="reject")
    async def on_reject(self) -> None:
        self._rejected = True
