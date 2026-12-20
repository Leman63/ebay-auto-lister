from typing import Annotated

from env._base import BaseEnv
from env._mistral_secrets import WorkspaceSecret


class Env(BaseEnv):
    # "production" hits api.ebay.com, "sandbox" hits api.sandbox.ebay.com.
    ebay_environment: str = "sandbox"
    # eBay Developers Program application keys (App ID / Cert ID).
    ebay_client_id: Annotated[str | None, WorkspaceSecret()] = None
    ebay_client_secret: Annotated[str | None, WorkspaceSecret()] = None
    # The RuName eBay assigns to the application (the OAuth redirect_uri value).
    ebay_runame: Annotated[str | None, WorkspaceSecret()] = None
    # OAuth user (seller) refresh token, valid about 18 months.
    ebay_user_refresh_token: Annotated[str | None, WorkspaceSecret()] = None
    # Marketplace the listings are published on, e.g. EBAY_FR for eBay France.
    ebay_marketplace_id: str = "EBAY_FR"
    # Business policy IDs from the seller's eBay Seller Hub, required to publish an offer.
    ebay_fulfillment_policy_id: str | None = None
    ebay_payment_policy_id: str | None = None
    ebay_return_policy_id: str | None = None
    # Where the worker reaches this app's API to report drafts and results, and the shared token.
    api_internal_url: str = "http://localhost:3000"
    internal_api_token: Annotated[str | None, WorkspaceSecret()] = None


env = Env()
