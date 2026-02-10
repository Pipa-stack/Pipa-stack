from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.spapi.auth import LwaAuth
from app.spapi.sigv4 import SigV4Signer, amz_dates

logger = logging.getLogger(__name__)

ENDPOINTS = {
    "EU": "https://sellingpartnerapi-eu.amazon.com",
    "NA": "https://sellingpartnerapi-na.amazon.com",
    "FE": "https://sellingpartnerapi-fe.amazon.com",
}


class SpApiClient:
    def __init__(self, endpoint_code: str, auth: LwaAuth, signer: SigV4Signer) -> None:
        self.base_url = ENDPOINTS[endpoint_code]
        self.auth = auth
        self.signer = signer
        self.client = httpx.Client(timeout=60.0)

    @retry(
        retry=retry_if_exception_type(httpx.HTTPError),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def request(self, method: str, path: str, params: dict[str, Any] | None = None, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        params = params or {}
        payload = payload or {}
        body = json.dumps(payload) if method.upper() in {"POST", "PUT", "PATCH"} else ""
        token = self.auth.get_access_token()
        query = urlencode(sorted(params.items()), doseq=True)
        parsed = urlparse(self.base_url)
        amz_date, date_stamp = amz_dates()
        headers = {
            "host": parsed.netloc,
            "x-amz-access-token": token,
            "x-amz-date": amz_date,
            "content-type": "application/json",
        }
        authorization = self.signer.sign(method, parsed.netloc, path, query, body, amz_date, date_stamp, headers)
        req_headers = {
            "x-amz-access-token": token,
            "x-amz-date": amz_date,
            "Authorization": authorization,
            "Content-Type": "application/json",
        }
        response = self.client.request(method, f"{self.base_url}{path}", params=params, content=body, headers=req_headers)
        if response.status_code in {429, 500, 502, 503, 504}:
            logger.warning("SP-API transient error", extra={"extra": {"status_code": response.status_code, "path": path}})
            response.raise_for_status()
        response.raise_for_status()
        if response.content:
            return response.json()
        return {}
