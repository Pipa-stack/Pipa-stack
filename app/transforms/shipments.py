from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import hashlib


def _shipment_id(order_id: str, tracking: str | None, ship_date: str | None, carrier: str | None) -> str:
    raw = f"{order_id}|{tracking or 'none'}|{ship_date or 'none'}|{carrier or 'none'}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]



def coalesce_shipment_records(
    order: dict[str, Any],
    order_items: list[dict[str, Any]],
    raw_shipments: list[dict[str, Any]] | None,
    marketplace_id: str,
    fulfillment_channel: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    now_iso = datetime.now(timezone.utc).isoformat()
    raw_shipments = raw_shipments or []
    shipments: list[dict[str, Any]] = []
    shipment_items: list[dict[str, Any]] = []

    if raw_shipments:
        for raw in raw_shipments:
            shipment_id = _shipment_id(order["AmazonOrderId"], raw.get("tracking_number"), raw.get("ship_date"), raw.get("carrier_name") or raw.get("carrier_code"))
            shipments.append(
                {
                    "shipment_id": shipment_id,
                    "amazon_order_id": order["AmazonOrderId"],
                    "marketplace_id": marketplace_id,
                    "fulfillment_channel": fulfillment_channel,
                    "carrier_name": raw.get("carrier_name"),
                    "carrier_code": raw.get("carrier_code"),
                    "tracking_number": raw.get("tracking_number"),
                    "ship_date": raw.get("ship_date"),
                    "delivery_date_estimated": raw.get("delivery_date_estimated"),
                    "delivery_date_actual": raw.get("delivery_date_actual"),
                    "shipment_status": raw.get("shipment_status"),
                    "shipping_service": raw.get("shipping_service"),
                    "last_update_date": raw.get("last_update_date") or now_iso,
                    "shipment_item_mapping_confidence": "HIGH" if raw.get("items") else "LOW",
                }
            )
            if raw.get("items"):
                for it in raw["items"]:
                    shipment_items.append(
                        {
                            "shipment_id": shipment_id,
                            "amazon_order_id": order["AmazonOrderId"],
                            "order_item_id": it.get("order_item_id"),
                            "sku": it.get("sku"),
                            "asin": it.get("asin"),
                            "quantity_in_shipment": it.get("quantity", 0),
                            "shipment_item_mapping_confidence": "HIGH",
                        }
                    )
    else:
        shipment_id = _shipment_id(order["AmazonOrderId"], order.get("EarliestShipDate"), now_iso, None)
        shipments.append(
            {
                "shipment_id": shipment_id,
                "amazon_order_id": order["AmazonOrderId"],
                "marketplace_id": marketplace_id,
                "fulfillment_channel": fulfillment_channel,
                "carrier_name": None,
                "carrier_code": None,
                "tracking_number": None,
                "ship_date": order.get("EarliestShipDate") or order.get("LatestShipDate"),
                "delivery_date_estimated": order.get("LatestDeliveryDate"),
                "delivery_date_actual": None,
                "shipment_status": order.get("OrderStatus"),
                "shipping_service": order.get("ShipServiceLevel"),
                "last_update_date": order.get("LastUpdateDate") or now_iso,
                "shipment_item_mapping_confidence": "LOW",
            }
        )
        for item in order_items:
            shipment_items.append(
                {
                    "shipment_id": shipment_id,
                    "amazon_order_id": order["AmazonOrderId"],
                    "order_item_id": item.get("OrderItemId"),
                    "sku": item.get("SellerSKU"),
                    "asin": item.get("ASIN"),
                    "quantity_in_shipment": item.get("QuantityShipped") or item.get("QuantityOrdered") or 0,
                    "shipment_item_mapping_confidence": "LOW",
                }
            )

    return shipments, shipment_items