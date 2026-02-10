# Amazon Seller Central → Power BI ETL (SP-API + PostgreSQL)

Pipeline productivo para extraer datos de Amazon Selling Partner API, normalizarlos y dejarlos listos para Power BI sin exponer SigV4/LWA al BI.

## Arquitectura implementada

- **Extracción**: Python 3.11 + `httpx` + autenticación **LWA** + firma **AWS SigV4**.
- **Resiliencia**: `tenacity` con reintentos exponenciales para errores transitorios y throttling.
- **Carga**: PostgreSQL (esquemas `amazon_raw` y `amazon_curated`) con UPSERT idempotente.
- **Orquestación**: Docker Compose (Postgres + worker ETL periódico).
- **Consumo Power BI**: conector nativo PostgreSQL (modo Import recomendado, incremental refresh en tablas grandes).

## Estructura

```text
app/
  spapi/
    auth.py
    sigv4.py
    client.py
  extractors/
    orders.py
    finance.py
    inventory.py
    listings.py
    reports.py
  loaders/
    postgres.py
  transforms/
    fulfillment.py
    shipments.py
    raw_to_curated.py
  cli.py
  pipeline.py
migrations/
  001_init.sql
tests/
  test_reports_parser.py
  test_fulfillment.py
  test_upsert_sql.py
```

## Credenciales SP-API necesarias

1. **LWA**:
   - `SPAPI_LWA_CLIENT_ID`
   - `SPAPI_LWA_CLIENT_SECRET`
   - `SPAPI_LWA_REFRESH_TOKEN`
2. **AWS IAM** (usuario/role autorizado para SP-API):
   - `AWS_ACCESS_KEY_ID`
   - `AWS_SECRET_ACCESS_KEY`
   - `AWS_REGION` (ej. `eu-west-1`)
3. Endpoint regional SP-API:
   - `SPAPI_ENDPOINT=EU|NA|FE`
4. Marketplaces:
   - `MARKETPLACE_IDS=A1RKKUPIHCS9HS,...`

> Los secretos no se imprimen en logs y deben vivir en `.env` (nunca en git).

## Variables de entorno

Copiar y editar:

```bash
cp .env.example .env
```

`.env.example` incluye:

```env
SPAPI_LWA_CLIENT_ID=
SPAPI_LWA_CLIENT_SECRET=
SPAPI_LWA_REFRESH_TOKEN=
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_REGION=eu-west-1
SPAPI_ENDPOINT=EU
POSTGRES_DSN=postgresql://user:pass@localhost:5432/amazon_bi
MARKETPLACE_IDS=A1RKKUPIHCS9HS
TIMEZONE=Europe/Madrid
```

## Ejecución local

1. Crear entorno e instalar dependencias:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Levantar Postgres + init schema:

```bash
docker compose up -d postgres
```

3. Ejecutar sync incremental:

```bash
python -m app sync --all-marketplaces
python -m app sync --marketplace A1RKKUPIHCS9HS --since 2026-01-01
```

4. Backfill:

```bash
python -m app backfill --table orders --marketplace A1RKKUPIHCS9HS --from 2026-01-01 --to 2026-01-31
```

## Orquestación programada

Se implementa por defecto en Docker Compose con loop horario:

```yaml
command: ["bash", "-lc", "while true; do python -m app sync --all-marketplaces; sleep 3600; done"]
```

También puedes reemplazar por cron/Kubernetes/Airflow sin cambiar lógica de negocio.

## Datasets cubiertos

- Orders + OrderItems (incremental con watermark por marketplace).
- Finance events (incremental con watermark).
- Inventory snapshots diarios (FBA Inventory API).
- Reports API (flujo `createReport → poll getReport → getReportDocument + parse`).

## Detección robusta FBA vs FBM

Se persiste en `fact_orders` y `fact_order_items`:

- `fulfillment_channel` / `fulfillment_channel_item`: `AFN|MFN|UNKNOWN`
- `fulfillment_source`: `orders_api|order_items_api|reports|inferred|unknown`
- `is_fba_item`, `is_fbm_item`

### Prioridad aplicada

1. **Orders API** (`FulfillmentChannel`).
2. **OrderItems API** (indicador por línea).
3. **Inferencia** (carrier/servicio Amazon o merchant fulfillment).
4. **UNKNOWN** + registro en `etl_errors` para inspección.

## Shipments: “de qué es cada envío”

Tablas:

- `amazon_curated.fact_shipments`
- `amazon_curated.fact_shipment_items`

Campos principales:

- `tracking_number`, `carrier_name`, `carrier_code`
- `ship_date`, `delivery_date_estimated`, `delivery_date_actual`
- `shipment_status`, `shipping_service`
- `shipment_item_mapping_confidence` (`HIGH|MEDIUM|LOW`)

Regla fallback implementada:

- Si no existe mapping shipment→items en la fuente, se crea 1 envío por pedido y se asignan todas las líneas con confianza `LOW`.

## Modelo de datos (Power BI friendly)

- `dim_marketplace`
- `dim_sku`
- `fact_orders`
- `fact_order_items`
- `fact_finance_events`
- `fact_inventory_snapshots`
- `fact_shipments`
- `fact_shipment_items`
- `etl_state`, `etl_runs`, `etl_errors`

Con índices por marketplace/fechas, order id, sku y asin para refresh eficiente.

## Conectar Power BI a PostgreSQL

1. Get Data → PostgreSQL.
2. Host/database según `POSTGRES_DSN`.
3. Seleccionar modo **Import**.
4. Definir incremental refresh para tablas de alto volumen:
   - `fact_orders.last_update_date`
   - `fact_inventory_snapshots.snapshot_date`
   - `fact_shipments.last_update_date`

## Reports API (bulk)

Helpers en `app/extractors/reports.py`:

1. `create_report(...)`
2. `wait_report_done(...)` (maneja `DONE/IN_QUEUE/IN_PROGRESS/FATAL/CANCELLED`)
3. `download_report_document(...)`
4. `parse_report_content(...)` (TSV o JSON lines)

## Observabilidad

- Logging configurable (texto/JSON).
- `etl_runs`: estado por ejecución, timestamps, métricas por tabla.
- `etl_errors`: endpoint, mensaje, payload, run_id.

## Validaciones SQL recomendadas

### 1) % pedidos FBA vs FBM

```sql
SELECT fulfillment_channel,
       COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
FROM amazon_curated.fact_orders
GROUP BY fulfillment_channel
ORDER BY orders DESC;
```

### 2) Órdenes con fulfillment UNKNOWN

```sql
SELECT amazon_order_id, marketplace_id, last_update_date, fulfillment_source
FROM amazon_curated.fact_orders
WHERE fulfillment_channel = 'UNKNOWN'
ORDER BY last_update_date DESC;
```

### 3) KPIs de shipments

```sql
SELECT
  COUNT(*) AS total_shipments,
  COUNT(*) FILTER (WHERE tracking_number IS NOT NULL) AS shipments_with_tracking,
  ROUND(
    100.0 * COUNT(*) FILTER (WHERE tracking_number IS NOT NULL) / NULLIF(COUNT(*), 0),
    2
  ) AS pct_with_tracking,
  AVG(EXTRACT(EPOCH FROM (delivery_date_actual - ship_date))/3600.0) AS avg_delivery_hours
FROM amazon_curated.fact_shipments;
```

### 4) Pedidos multi-shipment

```sql
SELECT amazon_order_id, COUNT(*) AS shipment_count
FROM amazon_curated.fact_shipments
GROUP BY amazon_order_id
HAVING COUNT(*) > 1
ORDER BY shipment_count DESC;
```

## Fase 2 opcional (documentada)

Si prefieres REST para Power BI, puedes exponer un API interno simple (FastAPI) leyendo de `amazon_curated`, pero **la arquitectura por defecto sigue siendo ETL→PostgreSQL**.
