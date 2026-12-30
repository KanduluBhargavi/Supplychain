from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.auth.dependencies import get_db
from app.auth.security import create_access_token, hash_password
from app.database import get_engine
from app.main import app
from app.models import InventoryMovement, Product, Store, Transaction, TransactionItem, User


@pytest.fixture
def checkout_context() -> Iterator[dict[str, object]]:
    """Create temporary checkout stock in a PostgreSQL transaction and always roll it back."""
    engine = get_engine()
    connection = engine.connect()
    outer_transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)

    try:
        store_a = Store(name="Checkout Test Store A")
        store_b = Store(name="Checkout Test Store B")
        db.add_all([store_a, store_b])
        db.flush()

        owner = User(store_id=store_a.id, full_name="Checkout Owner", email="checkout-owner@test.invalid", password_hash=hash_password("test-password"), role="owner", is_active=True)
        manager = User(store_id=store_a.id, full_name="Checkout Manager", email="checkout-manager@test.invalid", password_hash=hash_password("test-password"), role="manager", is_active=True)
        cashier = User(store_id=store_a.id, full_name="Checkout Cashier", email="checkout-cashier@test.invalid", password_hash=hash_password("test-password"), role="cashier", is_active=True)
        db.add_all([owner, manager, cashier])
        db.flush()

        product_a = Product(
            store_id=store_a.id, name="Checkout Test Rice", sku="CHECKOUT-RICE-A", category="Test", unit="kg",
            selling_price=Decimal("10.25"), cost_price=Decimal("8.00"), current_stock=Decimal("5.000"), reorder_level=Decimal("1.000"), is_active=True,
        )
        inactive_product = Product(
            store_id=store_a.id, name="Inactive Checkout Product", sku="CHECKOUT-INACTIVE-A", category="Test", unit="piece",
            selling_price=Decimal("3.00"), current_stock=Decimal("4.000"), reorder_level=Decimal("1.000"), is_active=False,
        )
        product_b = Product(
            store_id=store_b.id, name="Other Store Product", sku="CHECKOUT-OTHER-B", category="Test", unit="piece",
            selling_price=Decimal("4.00"), current_stock=Decimal("6.000"), reorder_level=Decimal("1.000"), is_active=True,
        )
        db.add_all([product_a, inactive_product, product_b])
        db.flush()
        # Release the fixture savepoint so each request gets its own savepoint;
        # a failed checkout can roll back without removing the seeded test data.
        db.commit()

        def override_get_db() -> Iterator[Session]:
            yield db

        app.dependency_overrides[get_db] = override_get_db
        with TestClient(app) as client:
            yield {
                "client": client,
                "db": db,
                "owner": owner,
                "manager": manager,
                "cashier": cashier,
                "product_a": product_a,
                "inactive_product": inactive_product,
                "product_b": product_b,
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


def checkout_request(client: TestClient, user: User, body: dict[str, object]):
    return client.post("/transactions/checkout", headers=auth_headers(user), json=body)


@pytest.mark.parametrize("role_name", ["owner", "manager", "cashier"])
def test_checkout_creates_sale_and_reduces_stock(checkout_context: dict[str, object], role_name: str) -> None:
    client = checkout_context["client"]
    user = checkout_context[role_name]
    product = checkout_context["product_a"]
    db = checkout_context["db"]

    response = checkout_request(client, user, {
        "items": [{"product_id": product.id, "quantity": "1.500"}],
        "discount_amount": "1.38",
        "payment_method": "Cash",
    })

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "completed"
    assert result["subtotal"] == "15.38"
    assert result["discount_amount"] == "1.38"
    assert result["tax_amount"] == "0.00"
    assert result["total_amount"] == "14.00"
    assert result["payment_method"] == "Cash"
    assert result["items"][0]["unit_price"] == "10.25"
    assert result["items"][0]["line_total"] == "15.38"
    assert product.current_stock == Decimal("3.500")

    transaction = db.query(Transaction).filter_by(id=result["id"], store_id=user.store_id).one()
    item = db.query(TransactionItem).filter_by(transaction_id=transaction.id).one()
    movement = db.query(InventoryMovement).filter_by(transaction_item_id=item.id).one()
    assert transaction.cashier_user_id == user.id
    assert movement.movement_type == "sale"
    assert movement.quantity_change == Decimal("-1.500")
    assert movement.user_id == user.id


def test_checkout_rejects_insufficient_stock_without_changes(checkout_context: dict[str, object]) -> None:
    client = checkout_context["client"]
    owner = checkout_context["owner"]
    product = checkout_context["product_a"]
    db = checkout_context["db"]

    response = checkout_request(client, owner, {"items": [{"product_id": product.id, "quantity": "5.001"}], "payment_method": "UPI"})

    assert response.status_code == 409
    assert product.current_stock == Decimal("5.000")
    assert db.query(Transaction).count() == 0
    assert db.query(InventoryMovement).count() == 0


def test_checkout_rejects_inactive_product(checkout_context: dict[str, object]) -> None:
    client = checkout_context["client"]
    owner = checkout_context["owner"]
    product = checkout_context["inactive_product"]

    response = checkout_request(client, owner, {"items": [{"product_id": product.id, "quantity": "1"}], "payment_method": "Card"})

    assert response.status_code == 409
    assert product.current_stock == Decimal("4.000")
    assert checkout_context["db"].query(Transaction).count() == 0


@pytest.mark.parametrize(
    "body",
    [
        {"items": [{"product_id": 1, "quantity": "0"}], "payment_method": "Cash"},
        {"items": [{"product_id": 1, "quantity": "-1"}], "payment_method": "Cash"},
        {"items": [{"product_id": 1, "quantity": "1"}, {"product_id": 1, "quantity": "2"}], "payment_method": "Cash"},
        {"items": [{"product_id": 1, "quantity": "1"}], "discount_amount": "1000", "payment_method": "Cash"},
        {"items": [{"product_id": 1, "quantity": "1"}], "payment_method": "Cheque"},
    ],
)
def test_checkout_rejects_invalid_quantities_duplicates_discounts_and_payment(
    checkout_context: dict[str, object], body: dict[str, object]
) -> None:
    client = checkout_context["client"]
    owner = checkout_context["owner"]
    product = checkout_context["product_a"]
    body = {**body, "items": [{**item, "product_id": product.id} for item in body["items"]]}

    response = checkout_request(client, owner, body)

    assert response.status_code == 422
    assert product.current_stock == Decimal("5.000")
    assert checkout_context["db"].query(Transaction).count() == 0


def test_checkout_cannot_sell_product_from_another_store(checkout_context: dict[str, object]) -> None:
    client = checkout_context["client"]
    owner = checkout_context["owner"]
    product = checkout_context["product_b"]

    response = checkout_request(client, owner, {"items": [{"product_id": product.id, "quantity": "1"}], "payment_method": "UPI"})

    assert response.status_code == 404
    assert product.current_stock == Decimal("6.000")
    assert checkout_context["db"].query(Transaction).count() == 0


def test_database_failure_rolls_back_transaction_items_movements_and_stock(checkout_context: dict[str, object]) -> None:
    client = checkout_context["client"]
    manager = checkout_context["manager"]
    product = checkout_context["product_a"]
    db = checkout_context["db"]

    def break_sale_movement(session: Session, flush_context: object, instances: object) -> None:
        for movement in session.new:
            if isinstance(movement, InventoryMovement) and movement.movement_type == "sale":
                movement.movement_type = "not-a-valid-movement"

    event.listen(db, "before_flush", break_sale_movement)
    try:
        response = checkout_request(client, manager, {"items": [{"product_id": product.id, "quantity": "1.250"}], "payment_method": "Card"})
    finally:
        event.remove(db, "before_flush", break_sale_movement)

    assert response.status_code == 503
    assert db.query(Product).filter_by(id=product.id).one().current_stock == Decimal("5.000")
    assert db.query(Transaction).count() == 0
    assert db.query(TransactionItem).count() == 0
    assert db.query(InventoryMovement).count() == 0
