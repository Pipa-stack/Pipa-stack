from __future__ import annotations

from collections.abc import Generator
from typing import Any

from app.spapi.client import SpApiClient


def iter_inventory_summaries(client: SpApiClient, marketplace_id: str) -> Generator[dict[str, Any], None, None]:
    next_token: str | None = None
    while True:
        params = {
            "granularityType": "Marketplace",
            "granularityId": marketplace_id,
            "marketplaceIds": marketplace_id,
            "details": True,
        }
        if next_token:
            params = {"nextToken": next_token}
        data = client.request("GET", "/fba/inventory/v1/summaries", params=params)
        payload = data.get("payload", {})
        for summary in payload.get("inventorySummaries", []):
            yield summary
        next_token = payload.get("nextToken")
        if not next_token:
            break
