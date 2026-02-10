from pathlib import Path


def test_upsert_loader_contains_required_methods() -> None:
    code = Path("app/loaders/postgres.py").read_text(encoding="utf-8")
    assert "def upsert_orders" in code
    assert "def upsert_order_items" in code
    assert "def upsert_shipments" in code
