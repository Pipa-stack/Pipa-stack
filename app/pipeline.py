from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text

from app.config import Settings
from app.db import PostgresRepository
from app.extractors.finance import iter_finance_events
from app.extractors.inventory import iter_inventory_summaries
from app.extractors.orders import iter_order_items, iter_orders
from app.loaders.postgres import CuratedLoader
from app.spapi.auth import LwaAuth
from app.spapi.client import SpApiClient
from app.spapi.sigv4 import SigV4Signer
from app.transforms.fulfillment import derive_item_fulfillment, derive_order_fulfillment
from app.transforms.shipments import coalesce_shipment_records

logger = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, settings: Settings) -> None:
        auth = LwaAuth(settings.spapi_lwa_client_id, settings.spapi_lwa_client_secret, settings.spapi_lwa_refresh_token)
        signer = SigV4Signer(settings.aws_access_key_id, settings.aws_secret_access_key, settings.aws_region)
        self.client = SpApiClient(settings.spapi_endpoint, auth, signer)
        self.repo = PostgresRepository(settings.postgres_dsn)
        self.loader = CuratedLoader(self.repo)

    def sync_marketplace(self, marketplace_id: str, since: datetime | None = None) -> dict[str, Any]:
        run_id = self.repo.record_run("sync", marketplace_id, "running", {})
        counters: dict[str, int] = {"orders": 0, "items": 0, "shipments": 0, "shipment_items": 0, "inventory": 0, "finance": 0}
        try:
            watermark = since or self.repo.get_watermark("orders", marketplace_id)
            watermark = min(watermark, datetime.now(timezone.utc) - timedelta(days=7))

            orders_batch: list[dict[str, Any]] = []
            items_batch: list[dict[str, Any]] = []
            shipments_batch: list[dict[str, Any]] = []
            shipment_items_batch: list[dict[str, Any]] = []

            latest_seen = watermark
            for order in iter_orders(self.client, marketplace_id, watermark):
                latest_seen = max(latest_seen, datetime.fromisoformat(order["LastUpdateDate"].replace("Z", "+00:00")))
                order_items = iter_order_items(self.client, order["AmazonOrderId"])
                order_decision = derive_order_fulfillment(order)
                if order_decision.channel == "UNKNOWN":
                    self.repo.log_error(run_id, "fulfillment", "Unable to infer fulfillment channel", {"amazonOrderId": order["AmazonOrderId"]})

                orders_batch.append(
                    {
                        "amazon_order_id": order["AmazonOrderId"],
                        "marketplace_id": order["MarketplaceId"],
                        "purchase_date": order.get("PurchaseDate"),
                        "last_update_date": order.get("LastUpdateDate"),
                        "order_status": order.get("OrderStatus"),
                        "fulfillment_channel": order_decision.channel,
                        "fulfillment_source": order_decision.source,
                        "is_prime": order.get("IsPrime"),
                        "sales_channel": order.get("SalesChannel"),
                        "ship_service_level": order.get("ShipServiceLevel"),
                        "total_amount": (order.get("OrderTotal") or {}).get("Amount"),
                        "currency": (order.get("OrderTotal") or {}).get("CurrencyCode"),
                        "number_of_items_shipped": order.get("NumberOfItemsShipped"),
                        "number_of_items_unshipped": order.get("NumberOfItemsUnshipped"),
                    }
                )
                counters["orders"] += 1

                for item in order_items:
                    item_decision = derive_item_fulfillment(item, order_decision)
                    items_batch.append(
                        {
                            "amazon_order_id": order["AmazonOrderId"],
                            "order_item_id": item.get("OrderItemId"),
                            "sku": item.get("SellerSKU"),
                            "asin": item.get("ASIN"),
                            "quantity_ordered": item.get("QuantityOrdered"),
                            "quantity_shipped": item.get("QuantityShipped"),
                            "item_price": (item.get("ItemPrice") or {}).get("Amount"),
                            "item_tax": (item.get("ItemTax") or {}).get("Amount"),
                            "promotions": (item.get("PromotionDiscount") or {}).get("Amount"),
                            "fulfillment_channel_item": item_decision.channel,
                            "fulfillment_source": item_decision.source,
                            "is_fba_item": item_decision.channel == "AFN",
                            "is_fbm_item": item_decision.channel == "MFN",
                        }
                    )
                    counters["items"] += 1

                shipments, shipment_items = coalesce_shipment_records(
                    order=order,
                    order_items=order_items,
                    raw_shipments=[],
                    marketplace_id=marketplace_id,
                    fulfillment_channel=order_decision.channel,
                )
                shipments_batch.extend(shipments)
                shipment_items_batch.extend(shipment_items)
                counters["shipments"] += len(shipments)
                counters["shipment_items"] += len(shipment_items)

            self.loader.upsert_orders(orders_batch)
            self.loader.upsert_order_items(items_batch)
            self.loader.upsert_shipments(shipments_batch, shipment_items_batch)
            self.repo.set_watermark("orders", marketplace_id, latest_seen)

            inventory_rows: list[dict[str, Any]] = []
            for inv in iter_inventory_summaries(self.client, marketplace_id):
                inventory_rows.append(
                    {
                        "snapshot_date": datetime.now(timezone.utc).date().isoformat(),
                        "marketplace_id": marketplace_id,
                        "sku": inv.get("sellerSku"),
                        "asin": inv.get("asin"),
                        "fnsku": inv.get("fnSku"),
                        "quantity_available": (inv.get("inventoryDetails") or {}).get("fulfillableQuantity", 0),
                        "quantity_reserved": (inv.get("inventoryDetails") or {}).get("reservedQuantity", {}).get("totalReservedQuantity", 0),
                        "quantity_inbound": (inv.get("inventoryDetails") or {}).get("inboundWorkingQuantity", 0),
                    }
                )
            self.loader.upsert_inventory_snapshots(inventory_rows)
            counters["inventory"] = len(inventory_rows)

            fin_watermark = since or self.repo.get_watermark("finance", marketplace_id)
            finance_rows = list(iter_finance_events(self.client, fin_watermark))
            with self.repo.engine.begin() as conn:
                for event in finance_rows:
                    conn.execute(
                        text(
                            """
                            INSERT INTO amazon_curated.fact_finance_events (
                                event_group_id, marketplace_id, posted_date, event_type, amount, currency, payload
                            ) VALUES (
                                :event_group_id, :marketplace_id, :posted_date, :event_type, :amount, :currency, CAST(:payload AS jsonb)
                            )
                            ON CONFLICT (event_group_id, event_type)
                            DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW()
                            """
                        ),
                        {
                            "event_group_id": event.get("FinancialEventGroupId"),
                            "marketplace_id": marketplace_id,
                            "posted_date": event.get("FundTransferStatus"),
                            "event_type": "group",
                            "amount": None,
                            "currency": None,
                            "payload": json.dumps(event),
                        },
                    )
            counters["finance"] = len(finance_rows)
            self.repo.set_watermark("finance", marketplace_id, datetime.now(timezone.utc))

            self.repo.finish_run(run_id, "success", counters)
            return counters
        except Exception as exc:  # noqa: BLE001
            self.repo.log_error(run_id, "sync", str(exc), {"marketplace": marketplace_id})
            self.repo.finish_run(run_id, "error", counters)
            raise
