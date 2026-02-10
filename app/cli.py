from __future__ import annotations

import argparse
import logging
from datetime import datetime

from app.config import get_settings
from app.logging_utils import configure_logging
from app.pipeline import Pipeline

logger = logging.getLogger(__name__)


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Amazon Seller Central -> PostgreSQL ETL")
    parser.add_argument("--json-logs", action="store_true", help="Enable JSON logs")

    sub = parser.add_subparsers(dest="command", required=True)

    sync = sub.add_parser("sync", help="Incremental sync")
    sync.add_argument("--marketplace", type=str, help="Marketplace code or marketplace id")
    sync.add_argument("--all-marketplaces", action="store_true", help="Sync all marketplaces from .env")
    sync.add_argument("--since", type=str, help="ISO date (YYYY-MM-DD or datetime)")

    backfill = sub.add_parser("backfill", help="Backfill by date range")
    backfill.add_argument("--table", required=True, choices=["orders", "finance", "inventory"])
    backfill.add_argument("--marketplace", required=False)
    backfill.add_argument("--from", dest="from_date", required=True)
    backfill.add_argument("--to", dest="to_date", required=True)

    args = parser.parse_args()
    configure_logging(args.json_logs)

    settings = get_settings()
    pipeline = Pipeline(settings)

    if args.command == "sync":
        since = _parse_date(args.since)
        if args.all_marketplaces:
            for marketplace_id in settings.marketplaces:
                metrics = pipeline.sync_marketplace(marketplace_id, since)
                logger.info("Sync completed", extra={"extra": {"marketplace": marketplace_id, "metrics": metrics}})
            return
        if not args.marketplace:
            raise SystemExit("--marketplace or --all-marketplaces is required")
        metrics = pipeline.sync_marketplace(args.marketplace, since)
        logger.info("Sync completed", extra={"extra": {"marketplace": args.marketplace, "metrics": metrics}})
        return

    if args.command == "backfill":
        from_date = _parse_date(args.from_date)
        if not from_date:
            raise SystemExit("--from is required")
        marketplace = args.marketplace or (settings.marketplaces[0] if settings.marketplaces else None)
        if not marketplace:
            raise SystemExit("No marketplace provided")
        metrics = pipeline.sync_marketplace(marketplace, from_date)
        logger.info(
            "Backfill executed",
            extra={"extra": {"table": args.table, "marketplace": marketplace, "to": args.to_date, "metrics": metrics}},
        )


if __name__ == "__main__":
    main()
