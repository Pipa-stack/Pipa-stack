from __future__ import annotations

from collections.abc import Generator
from typing import Any

from app.spapi.client import SpApiClient


def iter_listings_items(client: SpApiClient, seller_id: str, marketplace_id: str, included_data: str = "summaries,attributes") -> Generator[dict[str, Any], None, None]:
    next_token: str | None = None
    while True:
        params: dict[str, Any] = {
            "marketplaceIds": marketplace_id,
            "includedData": included_data,
            "pageSize": 20,
        }
        path = f"/listings/2021-08-01/items/{seller_id}"
        if next_token:
            params = {"nextToken": next_token}
        data = client.request("GET", path, params=params)
        payload = data.get("payload", {})
        for item in payload.get("items", []):
            yield item
        next_token = payload.get("nextToken")
        if not next_token:
            break
