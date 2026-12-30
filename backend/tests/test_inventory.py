from collections.abc import Iterator
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.auth.dependencies import get_db
from app.auth.security import create_access_token, hash_password
from app.database import get_engine
from app.main import app
from app.models import InventoryMovement, Product, PurchaseItem, PurchaseRecord, Store, Supplier, User


@pytest.fixture
def inventory_context() -> Iterator[dict[str, object]]:
    """Create temporary inventory data in an outer transaction rolled back after each test."""
    engine = get_engine()
    connection = engine.connect()
    outer_transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)

    try:
        store_a = Store(name="Inventory Test Store A")
        store_b = Store(name="Inventory Test Store B")
        db.add_all([store_a, store_b])
        db.flush()

        owner = User(store_id=store_a.id, full_name="Inventory Owner", email="inventory-owner@test.invalid", password_hash=hash_password("test-password"), role="owner", is_active=True)
        manager = User(store_id=store_a.id, full_name="Inventory Manager", email="inventory-manager@test.invalid", password_hash=hash_password("test-password"), role="manager", is_active=True)
        cashier = User(store_id=store_a.id, full_name="Inventory Cashier", email="inventory-cashier@test.invalid", password_hash=hash_password("test-password"), role="cashier", is_active=True)
        other_user = User(store_id=store_b.id, full_name="Other Store Manager", email="inventory-other@test.invalid", password_hash=hash_password("test-password"), role="manager", is_active=True)
        db.add_all([owner, manager, cashier, other_user])
        db.flush()

        supplier_a = Supplier(store_id=store_a.id, name="Store A Supplier", is_active=True)
        supplier_b = Supplier(store_id=store_b.id, name="Store B Supplier", is_active=True)
        product_a = Product(
            store_id=store_a.id, name="Inventory Test Rice", sku="INV-RICE-A", category="Test", unit="kg",
            selling_price=Decimal("10.00"), cost_price=Decimal("7.00"), current_stock=Decimal("2.000"), reorder_level=Decimal("3.000"), is_active=True,
        )
        product_normal = Product(
            store_id=store_a.id, name="Inventory Normal Product", sku="INV-NORMAL-A", category="Test", unit="piece",
            selling_price=Decimal("5.00"), cost_price=Decimal("2.00"), current_stock=Decimal("5.000"), reorder_level=Decimal("2.000"), is_active=True,
        )
        product_b = Product(
            store_id=store_b.id, name="Other Store Inventory Product", sku="INV-OTHER-B", category="Test", unit="piece",
            selling_price=Decimal("8.00"), cost_price=Decimal("4.00"), current_stock=Decimal("6.000"), reorder_level=Decimal("1.000"), is_active=True,
        )
        db.add_all([supplier_a, supplier_b, product_a, product_normal, product_b])
        db.flush()

        other_movement = InventoryMovement(
            store_id=store_b.id,
            product_id=product_b.id,
            user_id=other_user.id,
            movement_type="adjustment",
            quantity_change=Decimal("1.000"),
            occurred_at=datetime.now(timezone.utc),
            notes="Other store test movement",
        )
        db.add(other_movement)
        db.flush()
        db.commit()

        def override_get_db() -> Iterator[Session]:
            yield db

        app.dependency_overrides[get_db] = override_get_db
        with TestClient(app) as client:
            yield {
                "client": client,
                "db": db,
                "store_a": store_a,
                "store_b": store_b,
                "owner": owner,
                "manager": manager,
                "cashier": cashier,
                "supplier_a": supplier_a,
                "supplier_b": supplier_b,
                "product_a": product_a,
                "product_normal": product_normal,
                "product_b": product_b,
                "other_movement": other_movement,
            }
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.rollback()
        outer_transaction.rollback()
        db.close()
        connection.close()
        engine.dispose()


def auth_headers(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def receipt_body(product_id: int, supplier_id: int | None = None, invoice: str | None = None) -> dict[str, object]:
    return {
        "supplier_id": supplier_id,
        "supplier_invoice_number": invoice,
        "tax_amount": "1.20",
        "notes": "Weekly delivery",
        "items": [{"product_id": product_id, "quantity": "3.500", "unit_cost": "7.25"}],
    }


def test_receiving_purchase_increases_stock_and_records_purchase_movement(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    product = inventory_context["product_a"]
    supplier = inventory_context["supplier_a"]
    db = inventory_context["db"]

    response = client.post("/inventory/receipts", headers=auth_headers(manager), json=receipt_body(product.id, supplier.id, "INV-1001"))

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "received"
    assert result["subtotal"] == "25.38"
    assert result["tax_amount"] == "1.20"
    assert result["total_amount"] == "26.58"
    assert result["items"][0]["line_total"] == "25.38"
    assert product.current_stock == Decimal("5.500")
    purchase = db.query(PurchaseRecord).filter_by(id=result["id"]).one()
    item = db.query(PurchaseItem).filter_by(purchase_record_id=purchase.id).one()
    movement = db.query(InventoryMovement).filter_by(purchase_item_id=item.id).one()
    assert purchase.created_by_user_id == manager.id
    assert movement.quantity_change == Decimal("3.500")
    assert movement.movement_type == "purchase"
    assert movement.user_id == manager.id


def test_duplicate_purchase_invoice_is_rejected_without_receiving_twice(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    product = inventory_context["product_a"]
    supplier = inventory_context["supplier_a"]
    db = inventory_context["db"]
    body = receipt_body(product.id, supplier.id, "INV-REPEAT")

    first = client.post("/inventory/receipts", headers=auth_headers(manager), json=body)
    second = client.post("/inventory/receipts", headers=auth_headers(manager), json=body)

    assert first.status_code == 201
    assert second.status_code == 409
    assert product.current_stock == Decimal("5.500")
    assert db.query(PurchaseRecord).count() == 1
    assert db.query(InventoryMovement).filter_by(store_id=product.store_id, movement_type="purchase").count() == 1


def test_receipt_rejects_duplicate_product_lines(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    product = inventory_context["product_a"]
    body = receipt_body(product.id)
    body["items"] = [
        {"product_id": product.id, "quantity": "1", "unit_cost": "1.00"},
        {"product_id": product.id, "quantity": "2", "unit_cost": "1.00"},
    ]

    response = client.post("/inventory/receipts", headers=auth_headers(manager), json=body)

    assert response.status_code == 422
    assert product.current_stock == Decimal("2.000")
    assert inventory_context["db"].query(PurchaseRecord).count() == 0


def test_adjustment_records_signed_change_reason_user_and_time(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    product = inventory_context["product_a"]
    db = inventory_context["db"]

    response = client.post(
        "/inventory/adjustments",
        headers=auth_headers(manager),
        json={"product_id": product.id, "quantity_change": "-0.500", "reason": "Damaged package"},
    )

    assert response.status_code == 201
    result = response.json()
    assert result["quantity_change"] == "-0.500"
    assert result["current_stock"] == "1.500"
    assert result["reason"] == "Damaged package"
    assert result["user_id"] == manager.id
    assert result["occurred_at"]
    movement = db.query(InventoryMovement).filter_by(id=result["movement_id"]).one()
    assert movement.movement_type == "adjustment"
    assert movement.notes == "Damaged package"


def test_adjustment_rejects_missing_reason_zero_and_negative_result(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    product = inventory_context["product_a"]
    headers = auth_headers(manager)

    missing_reason = client.post("/inventory/adjustments", headers=headers, json={"product_id": product.id, "quantity_change": "1"})
    zero = client.post("/inventory/adjustments", headers=headers, json={"product_id": product.id, "quantity_change": "0", "reason": "Count"})
    negative_stock = client.post("/inventory/adjustments", headers=headers, json={"product_id": product.id, "quantity_change": "-2.001", "reason": "Correction"})

    assert missing_reason.status_code == 422
    assert zero.status_code == 422
    assert negative_stock.status_code == 409
    assert product.current_stock == Decimal("2.000")
    assert inventory_context["db"].query(InventoryMovement).filter_by(store_id=product.store_id, movement_type="adjustment").count() == 0


def test_stock_and_low_stock_views_are_store_scoped_and_cashier_accessible(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    cashier = inventory_context["cashier"]

    stock_response = client.get("/inventory/stock", headers=auth_headers(cashier))
    low_response = client.get("/inventory/low-stock", headers=auth_headers(cashier))

    assert stock_response.status_code == 200
    assert low_response.status_code == 200
    stock_ids = {product["id"] for product in stock_response.json()}
    low_ids = {product["id"] for product in low_response.json()}
    assert inventory_context["product_a"].id in stock_ids
    assert inventory_context["product_b"].id not in stock_ids
    assert low_ids == {inventory_context["product_a"].id}


def test_cashier_cannot_receive_or_adjust_stock(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    cashier = inventory_context["cashier"]
    product = inventory_context["product_a"]

    receipt = client.post("/inventory/receipts", headers=auth_headers(cashier), json=receipt_body(product.id))
    adjustment = client.post(
        "/inventory/adjustments",
        headers=auth_headers(cashier),
        json={"product_id": product.id, "quantity_change": "1", "reason": "Count correction"},
    )

    assert receipt.status_code == 403
    assert adjustment.status_code == 403
    assert product.current_stock == Decimal("2.000")
    assert inventory_context["db"].query(PurchaseRecord).count() == 0


def test_receiving_validates_supplier_and_product_store_ownership(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    foreign_supplier = inventory_context["supplier_b"]
    foreign_product = inventory_context["product_b"]
    product = inventory_context["product_a"]

    supplier_response = client.post("/inventory/receipts", headers=auth_headers(manager), json=receipt_body(product.id, foreign_supplier.id))
    product_response = client.post("/inventory/receipts", headers=auth_headers(manager), json=receipt_body(foreign_product.id))

    assert supplier_response.status_code == 404
    assert product_response.status_code == 404
    assert product.current_stock == Decimal("2.000")
    assert inventory_context["db"].query(PurchaseRecord).count() == 0


def test_adjustments_and_movement_history_cannot_access_another_store(inventory_context: dict[str, object]) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    foreign_product = inventory_context["product_b"]

    adjustment = client.post(
        "/inventory/adjustments",
        headers=auth_headers(manager),
        json={"product_id": foreign_product.id, "quantity_change": "1", "reason": "Should not cross stores"},
    )
    movements = client.get("/inventory/movements", headers=auth_headers(manager))

    assert adjustment.status_code == 404
    assert movements.status_code == 200
    assert all(row["product_id"] != foreign_product.id for row in movements.json())


@pytest.mark.parametrize("operation", ["receipt", "adjustment"])
def test_database_failure_rolls_back_stock_and_all_related_records(inventory_context: dict[str, object], operation: str) -> None:
    client = inventory_context["client"]
    manager = inventory_context["manager"]
    product = inventory_context["product_a"]
    db = inventory_context["db"]

    def break_movement(session: Session, flush_context: object, instances: object) -> None:
        for movement in session.new:
            if isinstance(movement, InventoryMovement) and movement.movement_type in {"purchase", "adjustment"}:
                movement.quantity_change = Decimal("0")

    event.listen(db, "before_flush", break_movement)
    try:
        if operation == "receipt":
            response = client.post("/inventory/receipts", headers=auth_headers(manager), json=receipt_body(product.id))
        else:
            response = client.post(
                "/inventory/adjustments",
                headers=auth_headers(manager),
                json={"product_id": product.id, "quantity_change": "1.000", "reason": "Test rollback"},
            )
    finally:
        event.remove(db, "before_flush", break_movement)

    assert response.status_code == 503
    assert db.query(Product).filter_by(id=product.id).one().current_stock == Decimal("2.000")
    assert db.query(PurchaseRecord).filter_by(store_id=product.store_id).count() == 0
    assert db.query(PurchaseItem).filter_by(store_id=product.store_id).count() == 0
    assert db.query(InventoryMovement).filter_by(store_id=product.store_id).count() == 0
