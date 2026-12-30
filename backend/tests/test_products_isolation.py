from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth.dependencies import get_db
from app.auth.security import create_access_token, hash_password
from app.main import app
from app.models import Product, Store, User
from app.database import get_engine


@pytest.fixture
def api_context() -> Iterator[dict[str, object]]:
    """Use real PostgreSQL inside an outer transaction that is always rolled back."""
    engine = get_engine()
    connection = engine.connect()
    outer_transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)

    try:
        store_a = Store(name="Test Store A")
        store_b = Store(name="Test Store B")
        db.add_all([store_a, store_b])
        db.flush()

        owner = User(
            store_id=store_a.id,
            full_name="Test Owner",
            email="owner-a@test.invalid",
            password_hash=hash_password("test-password-only"),
            role="owner",
            is_active=True,
        )
        manager = User(
            store_id=store_a.id,
            full_name="Test Manager",
            email="manager-a@test.invalid",
            password_hash=hash_password("test-password-only"),
            role="manager",
            is_active=True,
        )
        cashier = User(
            store_id=store_a.id,
            full_name="Test Cashier",
            email="cashier-a@test.invalid",
            password_hash=hash_password("test-password-only"),
            role="cashier",
            is_active=True,
        )
        db.add_all([owner, manager, cashier])
        db.flush()

        product_a = Product(
            store_id=store_a.id,
            name="Store A Rice",
            sku="TEST-A-RICE",
            barcode="TEST-A-001",
            category="Test",
            unit="kg",
            selling_price="100.00",
            cost_price="80.00",
            current_stock="4.000",
            reorder_level="1.000",
            is_active=True,
        )
        product_b = Product(
            store_id=store_b.id,
            name="Store B Rice",
            sku="TEST-B-RICE",
            barcode="TEST-B-001",
            category="Test",
            unit="kg",
            selling_price="110.00",
            cost_price="85.00",
            current_stock="6.000",
            reorder_level="1.000",
            is_active=True,
        )
        db.add_all([product_a, product_b])
        db.flush()

        def override_get_db() -> Iterator[Session]:
            yield db

        app.dependency_overrides[get_db] = override_get_db
        with TestClient(app) as client:
            yield {
                "client": client,
                "owner": owner,
                "manager": manager,
                "cashier": cashier,
                "product_a": product_a,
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


def test_store_a_cannot_view_store_b_product(api_context: dict[str, object]) -> None:
    client = api_context["client"]
    user = api_context["owner"]
    product_b = api_context["product_b"]
    response = client.get(f"/products/{product_b.id}", headers=auth_headers(user))
    assert response.status_code == 404


def test_store_a_cannot_update_store_b_product(api_context: dict[str, object]) -> None:
    client = api_context["client"]
    user = api_context["owner"]
    product_b = api_context["product_b"]
    original_name = product_b.name
    response = client.patch(
        f"/products/{product_b.id}",
        headers=auth_headers(user),
        json={"name": "Changed from Store A"},
    )
    assert response.status_code == 404
    assert product_b.name == original_name


def test_store_a_cannot_deactivate_store_b_product(api_context: dict[str, object]) -> None:
    client = api_context["client"]
    user = api_context["owner"]
    product_b = api_context["product_b"]
    response = client.delete(f"/products/{product_b.id}", headers=auth_headers(user))
    assert response.status_code == 404
    assert product_b.is_active is True


def test_store_a_listing_excludes_store_b_products(api_context: dict[str, object]) -> None:
    client = api_context["client"]
    user = api_context["owner"]
    response = client.get("/products?include_inactive=true", headers=auth_headers(user))
    assert response.status_code == 200
    product_ids = {product["id"] for product in response.json()}
    assert api_context["product_a"].id in product_ids
    assert api_context["product_b"].id not in product_ids


def test_patch_preserves_fields_that_were_omitted(api_context: dict[str, object]) -> None:
    client = api_context["client"]
    user = api_context["owner"]
    product_a = api_context["product_a"]
    before = (product_a.name, product_a.sku, Decimal(product_a.current_stock), product_a.is_active)
    response = client.patch(
        f"/products/{product_a.id}",
        headers=auth_headers(user),
        json={"selling_price": "121.50"},
    )
    assert response.status_code == 200
    assert response.json()["selling_price"] == "121.50"
    assert (product_a.name, product_a.sku, Decimal(product_a.current_stock), product_a.is_active) == before


@pytest.mark.parametrize("role_name", ["owner", "manager"])
def test_owner_and_manager_can_write_products(api_context: dict[str, object], role_name: str) -> None:
    client = api_context["client"]
    user = api_context[role_name]
    headers = auth_headers(user)
    created = client.post(
        "/products",
        headers=headers,
        json={"name": f"Created by {role_name}", "unit": "piece", "selling_price": "2.00"},
    )
    assert created.status_code == 201
    product_id = created.json()["id"]
    updated = client.patch(f"/products/{product_id}", headers=headers, json={"selling_price": "3.00"})
    assert updated.status_code == 200
    deactivated = client.delete(f"/products/{product_id}", headers=headers)
    assert deactivated.status_code == 204


def test_cashier_cannot_write_products(api_context: dict[str, object]) -> None:
    client = api_context["client"]
    user = api_context["cashier"]
    product_a = api_context["product_a"]
    headers = auth_headers(user)
    created = client.post(
        "/products",
        headers=headers,
        json={"name": "Cashier product", "unit": "piece", "selling_price": "1.00"},
    )
    updated = client.patch(f"/products/{product_a.id}", headers=headers, json={"name": "Cashier change"})
    deactivated = client.delete(f"/products/{product_a.id}", headers=headers)
    assert created.status_code == 403
    assert updated.status_code == 403
    assert deactivated.status_code == 403
    assert product_a.name == "Store A Rice"
    assert product_a.is_active is True
