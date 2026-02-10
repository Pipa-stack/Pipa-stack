from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from app.db import PostgresRepository


class CuratedLoader:
    def __init__(self, repo: PostgresRepository) -> None:
        self.repo = repo

    def upsert_raw(self, source_table: str, records: list[dict[str, Any]]) -> None:
        if not records:
            return
        with self.repo.engine.begin() as conn:
            for record in records:
                conn.execute(
                    text(
                        f"""
                        INSERT INTO amazon_raw.{source_table} (source_id, payload)
                        VALUES (:source_id, CAST(:payload AS jsonb))
                        ON CONFLICT (source_id) DO UPDATE SET payload = EXCLUDED.payload, ingested_at = NOW()
                        """
                    ),
                    {"source_id": record["source_id"], "payload": json.dumps(record["payload"])},
                )

    def upsert_orders(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        with self.repo.engine.begin() as conn:
            for row in rows:
                conn.execute(
                    text(
                        """
                        INSERT INTO amazon_curated.fact_orders (
                            amazon_order_id, marketplace_id, purchase_date, last_update_date, order_status,
                            fulfillment_channel, fulfillment_source, is_prime, sales_channel,
                            ship_service_level, total_amount, currency, number_of_items_shipped,
                            number_of_items_unshipped
                        ) VALUES (
                            :amazon_order_id, :marketplace_id, :purchase_date, :last_update_date, :order_status,
                            :fulfillment_channel, :fulfillment_source, :is_prime, :sales_channel,
                            :ship_service_level, :total_amount, :currency, :number_of_items_shipped,
                            :number_of_items_unshipped
                        )
                        ON CONFLICT (amazon_order_id)
                        DO UPDATE SET
                            last_update_date = EXCLUDED.last_update_date,
                            order_status = EXCLUDED.order_status,
                            fulfillment_channel = EXCLUDED.fulfillment_channel,
                            fulfillment_source = EXCLUDED.fulfillment_source,
                            is_prime = EXCLUDED.is_prime,
                            sales_channel = EXCLUDED.sales_channel,
                            ship_service_level = EXCLUDED.ship_service_level,
                            total_amount = EXCLUDED.total_amount,
                            currency = EXCLUDED.currency,
                            number_of_items_shipped = EXCLUDED.number_of_items_shipped,
                            number_of_items_unshipped = EXCLUDED.number_of_items_unshipped,
                            updated_at = NOW()
                        """
                    ),
                    row,
                )

    def upsert_order_items(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        with self.repo.engine.begin() as conn:
            for row in rows:
                conn.execute(
                    text(
                        """
                        INSERT INTO amazon_curated.fact_order_items (
                            amazon_order_id, order_item_id, sku, asin, quantity_ordered, quantity_shipped,
                            item_price, item_tax, promotions, fulfillment_channel_item,
                            fulfillment_source, is_fba_item, is_fbm_item
                        ) VALUES (
                            :amazon_order_id, :order_item_id, :sku, :asin, :quantity_ordered, :quantity_shipped,
                            :item_price, :item_tax, :promotions, :fulfillment_channel_item,
                            :fulfillment_source, :is_fba_item, :is_fbm_item
                        )
                        ON CONFLICT (amazon_order_id, order_item_id)
                        DO UPDATE SET
                            quantity_shipped = EXCLUDED.quantity_shipped,
                            item_price = EXCLUDED.item_price,
                            item_tax = EXCLUDED.item_tax,
                            promotions = EXCLUDED.promotions,
                            fulfillment_channel_item = EXCLUDED.fulfillment_channel_item,
                            fulfillment_source = EXCLUDED.fulfillment_source,
                            is_fba_item = EXCLUDED.is_fba_item,
                            is_fbm_item = EXCLUDED.is_fbm_item,
                            updated_at = NOW()
                        """
                    ),
                    row,
                )

    def upsert_inventory_snapshots(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        with self.repo.engine.begin() as conn:
            for row in rows:
                conn.execute(
                    text(
                        """
                        INSERT INTO amazon_curated.fact_inventory_snapshots (
                            snapshot_date, marketplace_id, sku, asin, fnsku,
                            quantity_available, quantity_reserved, quantity_inbound
                        ) VALUES (
                            :snapshot_date, :marketplace_id, :sku, :asin, :fnsku,
                            :quantity_available, :quantity_reserved, :quantity_inbound
                        )
                        ON CONFLICT (snapshot_date, marketplace_id, sku)
                        DO UPDATE SET
                            quantity_available = EXCLUDED.quantity_available,
                            quantity_reserved = EXCLUDED.quantity_reserved,
                            quantity_inbound = EXCLUDED.quantity_inbound,
                            updated_at = NOW()
                        """
                    ),
                    row,
                )

    def upsert_shipments(self, shipments: list[dict[str, Any]], shipment_items: list[dict[str, Any]]) -> None:
        with self.repo.engine.begin() as conn:
            for row in shipments:
                conn.execute(
                    text(
                        """
                        INSERT INTO amazon_curated.fact_shipments (
                            shipment_id, amazon_order_id, marketplace_id, fulfillment_channel,
                            carrier_name, carrier_code, tracking_number, ship_date,
                            delivery_date_estimated, delivery_date_actual, shipment_status,
                            shipping_service, last_update_date, shipment_item_mapping_confidence
                        ) VALUES (
                            :shipment_id, :amazon_order_id, :marketplace_id, :fulfillment_channel,
                            :carrier_name, :carrier_code, :tracking_number, :ship_date,
                            :delivery_date_estimated, :delivery_date_actual, :shipment_status,
                            :shipping_service, :last_update_date, :shipment_item_mapping_confidence
                        )
                        ON CONFLICT (shipment_id)
                        DO UPDATE SET
                            tracking_number = EXCLUDED.tracking_number,
                            delivery_date_actual = EXCLUDED.delivery_date_actual,
                            shipment_status = EXCLUDED.shipment_status,
                            last_update_date = EXCLUDED.last_update_date,
                            updated_at = NOW()
                        """
                    ),
                    row,
                )
            for row in shipment_items:
                conn.execute(
                    text(
                        """
                        INSERT INTO amazon_curated.fact_shipment_items (
                            shipment_id, amazon_order_id, order_item_id, sku, asin,
                            quantity_in_shipment, shipment_item_mapping_confidence
                        ) VALUES (
                            :shipment_id, :amazon_order_id, :order_item_id, :sku, :asin,
                            :quantity_in_shipment, :shipment_item_mapping_confidence
                        )
                        ON CONFLICT (shipment_id, amazon_order_id, order_item_id)
                        DO UPDATE SET
                            quantity_in_shipment = EXCLUDED.quantity_in_shipment,
                            shipment_item_mapping_confidence = EXCLUDED.shipment_item_mapping_confidence,
                            updated_at = NOW()
                        """
                    ),
                    row,
                )
