from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class FulfillmentDecision:
    channel: str
    source: str


def normalize_channel(value: str | None) -> str:
    if value == "AFN":
        return "AFN"
    if value == "MFN":
        return "MFN"
    return "UNKNOWN"


def derive_order_fulfillment(order: dict[str, Any], shipments: list[dict[str, Any]] | None = None) -> FulfillmentDecision:
    order_channel = normalize_channel(order.get("FulfillmentChannel"))
    if order_channel != "UNKNOWN":
        return FulfillmentDecision(order_channel, "orders_api")

    shipments = shipments or []
    for shipment in shipments:
        candidate = (shipment.get("carrier_name") or "") + " " + (shipment.get("shipping_service") or "")
        if "amazon" in candidate.lower():
            return FulfillmentDecision("AFN", "inferred")

    if order.get("MerchantFulfillment") is True:
        return FulfillmentDecision("MFN", "inferred")

    return FulfillmentDecision("UNKNOWN", "unknown")


def derive_item_fulfillment(item: dict[str, Any], order_decision: FulfillmentDecision) -> FulfillmentDecision:
    if "FulfillmentChannel" in item:
        normalized = normalize_channel(item.get("FulfillmentChannel"))
        if normalized != "UNKNOWN":
            return FulfillmentDecision(normalized, "order_items_api")
    if order_decision.channel != "UNKNOWN":
        return FulfillmentDecision(order_decision.channel, order_decision.source)
    return FulfillmentDecision("UNKNOWN", "unknown")
