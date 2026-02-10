from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from typing import Any

from app.spapi.client import SpApiClient


def iter_orders(client: SpApiClient, marketplace_id: str, last_updated_after: datetime) -> Generator[dict[str, Any], None, None]:
    next_token: str | None = None
    while True:
        if next_token:
            params = {"NextToken": next_token}
        else:
            params = {
                "MarketplaceIds": marketplace_id,
                "LastUpdatedAfter": last_updated_after.isoformat(),
                "MaxResultsPerPage": 100,
            }
        data = client.request("GET", "/orders/v0/orders", params=params)
        payload = data.get("payload", {})
        for order in payload.get("Orders", []):
            yield order
        next_token = payload.get("NextToken")
        if not next_token:
            break


def iter_order_items(client: SpApiClient, amazon_order_id: str) -> list[dict[str, Any]]:
    data = client.request("GET", f"/orders/v0/orders/{amazon_order_id}/orderItems")
    return data.get("payload", {}).get("OrderItems", [])
