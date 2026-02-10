from __future__ import annotations

from collections.abc import Generator
from datetime import datetime
from typing import Any

from app.spapi.client import SpApiClient


def iter_finance_events(client: SpApiClient, posted_after: datetime) -> Generator[dict[str, Any], None, None]:
    next_token: str | None = None
    while True:
        params: dict[str, Any] = {"PostedAfter": posted_after.isoformat()}
        if next_token:
            params = {"NextToken": next_token}
        data = client.request("GET", "/finances/v0/financialEvents", params=params)
        payload = data.get("payload", {})
        groups = payload.get("FinancialEventGroupList", [])
        for group in groups:
            yield group
        next_token = payload.get("NextToken")
        if not next_token:
            break
