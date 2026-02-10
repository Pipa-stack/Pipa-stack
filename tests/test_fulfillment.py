from app.transforms.fulfillment import derive_item_fulfillment, derive_order_fulfillment
from app.transforms.shipments import coalesce_shipment_records


def test_order_fulfillment_priority_orders_api() -> None:
    decision = derive_order_fulfillment({"FulfillmentChannel": "AFN"})
    assert decision.channel == "AFN"
    assert decision.source == "orders_api"


def test_item_fulfillment_uses_item_then_order() -> None:
    order_decision = derive_order_fulfillment({"FulfillmentChannel": "MFN"})
    item_decision = derive_item_fulfillment({"FulfillmentChannel": "AFN"}, order_decision)
    assert item_decision.channel == "AFN"
    assert item_decision.source == "order_items_api"


def test_shipment_fallback_low_confidence() -> None:
    order = {
        "AmazonOrderId": "O1",
        "OrderStatus": "Shipped",
        "LastUpdateDate": "2026-01-01T10:00:00Z",
    }
    order_items = [{"OrderItemId": "I1", "SellerSKU": "SKU1", "ASIN": "AS1", "QuantityOrdered": 2}]
    shipments, items = coalesce_shipment_records(order, order_items, [], "MKT", "UNKNOWN")
    assert len(shipments) == 1
    assert shipments[0]["shipment_item_mapping_confidence"] == "LOW"
    assert items[0]["quantity_in_shipment"] == 2
