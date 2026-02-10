from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


@dataclass
class UpsertResult:
    inserted: int
    updated: int


class PostgresRepository:
    def __init__(self, dsn: str) -> None:
        self.engine: Engine = create_engine(dsn, future=True)

    def execute_sql_file(self, sql: str) -> None:
        with self.engine.begin() as conn:
            conn.execute(text(sql))

    def record_run(self, run_type: str, marketplace_id: str | None, status: str, details: dict[str, Any]) -> int:
        with self.engine.begin() as conn:
            run_id = conn.execute(
                text(
                    """
                    INSERT INTO amazon_curated.etl_runs (run_type, marketplace_id, status, details)
                    VALUES (:run_type, :marketplace_id, :status, CAST(:details AS jsonb))
                    RETURNING run_id
                    """
                ),
                {
                    "run_type": run_type,
                    "marketplace_id": marketplace_id,
                    "status": status,
                    "details": json.dumps(details),
                },
            ).scalar_one()
            return int(run_id)

    def finish_run(self, run_id: int, status: str, details: dict[str, Any]) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE amazon_curated.etl_runs
                    SET status=:status,
                        ended_at=NOW(),
                        details=details || CAST(:details AS jsonb)
                    WHERE run_id=:run_id
                    """
                ),
                {"status": status, "run_id": run_id, "details": json.dumps(details)},
            )

    def log_error(self, run_id: int | None, endpoint: str, message: str, payload: dict[str, Any]) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO amazon_curated.etl_errors (run_id, endpoint, message, payload)
                    VALUES (:run_id, :endpoint, :message, CAST(:payload AS jsonb))
                    """
                ),
                {"run_id": run_id, "endpoint": endpoint, "message": message, "payload": json.dumps(payload)},
            )

    def get_watermark(self, key: str, marketplace_id: str, fallback_days: int = 14) -> datetime:
        with self.engine.begin() as conn:
            value = conn.execute(
                text(
                    """
                    SELECT watermark_ts
                    FROM amazon_curated.etl_state
                    WHERE state_key=:state_key AND marketplace_id=:marketplace_id
                    """
                ),
                {"state_key": key, "marketplace_id": marketplace_id},
            ).scalar_one_or_none()
            if value:
                return value
            return datetime.now(timezone.utc) - timedelta(days=fallback_days)

    def set_watermark(self, key: str, marketplace_id: str, watermark: datetime) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO amazon_curated.etl_state (state_key, marketplace_id, watermark_ts)
                    VALUES (:state_key, :marketplace_id, :watermark_ts)
                    ON CONFLICT (state_key, marketplace_id)
                    DO UPDATE SET watermark_ts = EXCLUDED.watermark_ts, updated_at = NOW()
                    """
                ),
                {"state_key": key, "marketplace_id": marketplace_id, "watermark_ts": watermark},
            )

    @staticmethod
    def shipment_id(order_id: str, tracking: str | None, ship_date: str | None, carrier: str | None) -> str:
        raw = f"{order_id}|{tracking or 'none'}|{ship_date or 'none'}|{carrier or 'none'}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
