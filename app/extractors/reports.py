from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.spapi.client import SpApiClient

logger = logging.getLogger(__name__)


def create_report(client: SpApiClient, report_type: str, marketplace_ids: list[str], data_start: str | None = None, data_end: str | None = None) -> str:
    payload: dict[str, Any] = {"reportType": report_type, "marketplaceIds": marketplace_ids}
    if data_start:
        payload["dataStartTime"] = data_start
    if data_end:
        payload["dataEndTime"] = data_end
    response = client.request("POST", "/reports/2021-06-30/reports", payload=payload)
    return response["reportId"]


def wait_report_done(client: SpApiClient, report_id: str, timeout_s: int = 900, poll_s: int = 20) -> dict[str, Any]:
    started = time.time()
    while time.time() - started < timeout_s:
        report = client.request("GET", f"/reports/2021-06-30/reports/{report_id}")
        status = report.get("processingStatus")
        if status == "DONE":
            return report
        if status in {"FATAL", "CANCELLED"}:
            raise RuntimeError(f"Report {report_id} failed with status {status}")
        logger.info("Report pending", extra={"extra": {"report_id": report_id, "status": status}})
        time.sleep(poll_s)
    raise TimeoutError(f"Report {report_id} polling timeout")


def download_report_document(client: SpApiClient, report_document_id: str) -> str:
    document = client.request("GET", f"/reports/2021-06-30/documents/{report_document_id}")
    compression = document.get("compressionAlgorithm")
    import httpx

    with httpx.Client(timeout=120.0) as plain_client:
        response = plain_client.get(document["url"])
        response.raise_for_status()
        content = response.content
    if compression == "GZIP":
        content = gzip.decompress(content)
    return content.decode("utf-8")


def parse_report_content(content: str) -> list[dict[str, Any]]:
    sample = content.lstrip()[:1]
    if sample == "{":
        return [json.loads(line) for line in content.splitlines() if line.strip()]
    reader = csv.DictReader(io.StringIO(content), delimiter='\t')
    return [dict(row) for row in reader]
