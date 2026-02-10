CREATE SCHEMA IF NOT EXISTS amazon_raw;
CREATE SCHEMA IF NOT EXISTS amazon_curated;

CREATE TABLE IF NOT EXISTS amazon_raw.orders_raw (
    source_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_raw.order_items_raw (
    source_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_raw.finance_raw (
    source_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_curated.dim_marketplace (
    marketplace_id TEXT PRIMARY KEY,
    country_code TEXT,
    name TEXT,
    timezone TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_curated.dim_sku (
    sku TEXT PRIMARY KEY,
    asin TEXT,
    fnsku TEXT,
    brand TEXT,
    listing_status TEXT,
    fulfillment_program TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_curated.fact_orders (
    amazon_order_id TEXT PRIMARY KEY,
    marketplace_id TEXT NOT NULL REFERENCES amazon_curated.dim_marketplace (marketplace_id) ON DELETE RESTRICT,
    purchase_date TIMESTAMPTZ,
    last_update_date TIMESTAMPTZ,
    order_status TEXT,
    fulfillment_channel TEXT NOT NULL DEFAULT 'UNKNOWN',
    fulfillment_source TEXT NOT NULL DEFAULT 'unknown',
    is_prime BOOLEAN,
    sales_channel TEXT,
    ship_service_level TEXT,
    total_amount NUMERIC(18, 4),
    currency TEXT,
    number_of_items_shipped INT,
    number_of_items_unshipped INT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_curated.fact_order_items (
    amazon_order_id TEXT NOT NULL REFERENCES amazon_curated.fact_orders (amazon_order_id) ON DELETE CASCADE,
    order_item_id TEXT NOT NULL,
    sku TEXT,
    asin TEXT,
    quantity_ordered INT,
    quantity_shipped INT,
    item_price NUMERIC(18, 4),
    item_tax NUMERIC(18, 4),
    promotions NUMERIC(18, 4),
    fulfillment_channel_item TEXT NOT NULL DEFAULT 'UNKNOWN',
    fulfillment_source TEXT NOT NULL DEFAULT 'unknown',
    is_fba_item BOOLEAN NOT NULL DEFAULT FALSE,
    is_fbm_item BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (amazon_order_id, order_item_id)
);

CREATE TABLE IF NOT EXISTS amazon_curated.fact_finance_events (
    event_group_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    marketplace_id TEXT,
    posted_date TEXT,
    amount NUMERIC(18, 4),
    currency TEXT,
    payload JSONB,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (event_group_id, event_type)
);

CREATE TABLE IF NOT EXISTS amazon_curated.fact_inventory_snapshots (
    snapshot_date DATE NOT NULL,
    marketplace_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    asin TEXT,
    fnsku TEXT,
    quantity_available INT NOT NULL DEFAULT 0,
    quantity_reserved INT NOT NULL DEFAULT 0,
    quantity_inbound INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (snapshot_date, marketplace_id, sku)
);

CREATE TABLE IF NOT EXISTS amazon_curated.fact_shipments (
    shipment_id TEXT PRIMARY KEY,
    amazon_order_id TEXT NOT NULL REFERENCES amazon_curated.fact_orders (amazon_order_id) ON DELETE CASCADE,
    marketplace_id TEXT NOT NULL,
    fulfillment_channel TEXT NOT NULL DEFAULT 'UNKNOWN',
    carrier_name TEXT,
    carrier_code TEXT,
    tracking_number TEXT,
    ship_date TIMESTAMPTZ,
    delivery_date_estimated TIMESTAMPTZ,
    delivery_date_actual TIMESTAMPTZ,
    shipment_status TEXT,
    shipping_service TEXT,
    last_update_date TIMESTAMPTZ,
    shipment_item_mapping_confidence TEXT NOT NULL DEFAULT 'LOW',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS amazon_curated.fact_shipment_items (
    shipment_id TEXT NOT NULL REFERENCES amazon_curated.fact_shipments (shipment_id) ON DELETE CASCADE,
    amazon_order_id TEXT NOT NULL,
    order_item_id TEXT NOT NULL,
    sku TEXT,
    asin TEXT,
    quantity_in_shipment INT NOT NULL DEFAULT 0,
    shipment_item_mapping_confidence TEXT NOT NULL DEFAULT 'LOW',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (shipment_id, amazon_order_id, order_item_id)
);

CREATE TABLE IF NOT EXISTS amazon_curated.etl_state (
    state_key TEXT NOT NULL,
    marketplace_id TEXT NOT NULL,
    watermark_ts TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (state_key, marketplace_id)
);

CREATE TABLE IF NOT EXISTS amazon_curated.etl_runs (
    run_id BIGSERIAL PRIMARY KEY,
    run_type TEXT NOT NULL,
    marketplace_id TEXT,
    status TEXT NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS amazon_curated.etl_errors (
    error_id BIGSERIAL PRIMARY KEY,
    run_id BIGINT REFERENCES amazon_curated.etl_runs (run_id),
    endpoint TEXT NOT NULL,
    message TEXT NOT NULL,
    payload JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fact_orders_marketplace_purchase_date
    ON amazon_curated.fact_orders (marketplace_id, purchase_date);
CREATE INDEX IF NOT EXISTS idx_fact_orders_marketplace_last_update
    ON amazon_curated.fact_orders (marketplace_id, last_update_date);
CREATE INDEX IF NOT EXISTS idx_fact_order_items_sku
    ON amazon_curated.fact_order_items (sku);
CREATE INDEX IF NOT EXISTS idx_fact_order_items_asin
    ON amazon_curated.fact_order_items (asin);
CREATE INDEX IF NOT EXISTS idx_fact_shipments_order
    ON amazon_curated.fact_shipments (amazon_order_id);
