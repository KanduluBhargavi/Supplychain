from collections.abc import Iterator
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.orm import Session

from app.auth.dependencies import get_db
from app.auth.security import create_access_token, hash_password
from app.database import get_engine
from app.main import app
from app.models import Product, Store, User


@pytest.fixture
def import_context() -> Iterator[dict[str, object]]:
    """Create isolated PostgreSQL data and roll the entire test transaction back."""
    engine = get_engine()
    connection = engine.connect()
    outer_transaction = connection.begin()
    db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)

    try:
        store_a = Store(name="Import Test Store A")
        store_b = Store(name="Import Test Store B")
        db.add_all([store_a, store_b])
        db.flush()

        owner = User(
            store_id=store_a.id,
            full_name="Import Test Owner",
            email="import-owner-a@test.invalid",
            password_hash=hash_password("import-test-password"),
            role="owner",
            is_active=True,
        )
        manager = User(
            store_id=store_a.id,
            full_name="Import Test Manager",
            email="import-manager-a@test.invalid",
            password_hash=hash_password("import-test-password"),
            role="manager",
            is_active=True,
        )
        cashier = User(
            store_id=store_a.id,
            full_name="Import Test Cashier",
            email="import-cashier-a@test.invalid",
            password_hash=hash_password("import-test-password"),
            role="cashier",
            is_active=True,
        )
        db.add_all([owner, manager, cashier])
        db.flush()

        product_a = Product(
            store_id=store_a.id,
            name="Existing Store A Product",
            sku="IMPORT-EXISTING-A",
            barcode="IMPORT-BARCODE-A",
            category="Test",
            unit="piece",
            selling_price="10.00",
            cost_price="5.00",
            current_stock="7.000",
            reorder_level="2.000",
            is_active=True,
        )
        product_b = Product(
            store_id=store_b.id,
            name="Existing Store B Product",
            sku="IMPORT-EXISTING-B",
            barcode="IMPORT-BARCODE-B",
            category="Test",
            unit="piece",
            selling_price="12.00",
            cost_price="6.00",
            current_stock="9.000",
            reorder_level="2.000",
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
                "db": db,
                "store_a": store_a,
                "store_b": store_b,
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


def headers_for(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


def csv_upload(client: TestClient, user: User, content: str, filename: str = "products.csv"):
    return client.post(
        "/products/import",
        headers=headers_for(user),
        files={"file": (filename, content.encode("utf-8"), "text/csv")},
    )


def test_csv_import_reports_validation_errors_and_inserts_only_valid_rows(import_context: dict[str, object]) -> None:
    client = import_context["client"]
    owner = import_context["owner"]
    db = import_context["db"]
    contents = (
        "product_name,SKU,barcode,category,unit,selling_price,cost_price,reorder_level\n"
        "Basmati Rice,IMPORT-NEW-1,IMPORT-NEW-B1,Groceries,kg,125.00,95.00,10.000\n"
        "Broken Price,IMPORT-NEW-2,IMPORT-NEW-B2,Groceries,kg,not-a-number,0,1\n"
        "Zero Price,IMPORT-NEW-3,IMPORT-NEW-B3,Groceries,kg,0,0,1\n"
        "Negative Reorder,IMPORT-NEW-4,IMPORT-NEW-B4,Groceries,kg,2.00,1.00,-1\n"
    )

    response = csv_upload(client, owner, contents)

    assert response.status_code == 200
    summary = response.json()
    assert summary["total_rows"] == 4
    assert summary["successful_rows"] == 1
    assert summary["skipped_rows"] == 3
    assert {error["row"] for error in summary["errors"]} == {3, 4, 5}
    created = db.query(Product).filter_by(store_id=import_context["store_a"].id, sku="IMPORT-NEW-1").one()
    assert created.current_stock == 0
    assert created.name == "Basmati Rice"


def test_duplicates_in_file_and_existing_store_are_skipped(import_context: dict[str, object]) -> None:
    client = import_context["client"]
    owner = import_context["owner"]
    contents = (
        "product_name,SKU,barcode,unit,selling_price\n"
        "First New Item,IMPORT-FILE-DUP,IMPORT-FILE-BAR,pack,3.00\n"
        "Repeated SKU,IMPORT-FILE-DUP,IMPORT-FILE-BAR-2,pack,4.00\n"
        "Existing SKU,IMPORT-EXISTING-A,IMPORT-OTHER-BAR,pack,5.00\n"
        "Existing barcode,IMPORT-OTHER-SKU,IMPORT-BARCODE-A,pack,5.00\n"
    )

    response = csv_upload(client, owner, contents)

    assert response.status_code == 200
    summary = response.json()
    assert summary["total_rows"] == 4
    assert summary["successful_rows"] == 1
    assert summary["skipped_rows"] == 3
    assert {error["row"] for error in summary["errors"]} == {3, 4, 5}
    assert any(error["field"] == "sku" for error in summary["errors"])
    assert any(error["field"] == "barcode" for error in summary["errors"])


def test_xlsx_import_ignores_uploaded_store_id_and_uses_authenticated_store(import_context: dict[str, object]) -> None:
    client = import_context["client"]
    manager = import_context["manager"]
    store_a = import_context["store_a"]
    store_b = import_context["store_b"]
    db = import_context["db"]

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["product_name", "SKU", "barcode", "unit", "selling_price", "store_id"])
    sheet.append(["Excel Product", "IMPORT-XLSX-1", "IMPORT-XLSX-B1", "kg", 8.25, store_b.id])
    output = BytesIO()
    workbook.save(output)
    workbook.close()

    response = client.post(
        "/products/import",
        headers=headers_for(manager),
        files={"file": ("products.xlsx", output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )

    assert response.status_code == 200
    assert response.json()["successful_rows"] == 1
    imported = db.query(Product).filter_by(store_id=store_a.id, sku="IMPORT-XLSX-1").one()
    assert imported.store_id == store_a.id
    assert imported.current_stock == 0
    assert db.query(Product).filter_by(store_id=store_b.id, sku="IMPORT-XLSX-1").count() == 0


def test_store_b_duplicate_does_not_block_store_a_import(import_context: dict[str, object]) -> None:
    client = import_context["client"]
    owner = import_context["owner"]
    store_a = import_context["store_a"]
    contents = (
        "product_name,SKU,barcode,unit,selling_price\n"
        "Store A Copy,IMPORT-EXISTING-B,IMPORT-BARCODE-B,pack,7.00\n"
    )

    response = csv_upload(client, owner, contents)

    assert response.status_code == 200
    assert response.json()["successful_rows"] == 1
    assert response.json()["skipped_rows"] == 0
    assert import_context["db"].query(Product).filter_by(store_id=store_a.id, sku="IMPORT-EXISTING-B").count() == 1


def test_cashier_cannot_import_products(import_context: dict[str, object]) -> None:
    client = import_context["client"]
    cashier = import_context["cashier"]
    contents = "product_name,unit,selling_price\nCashier Item,pack,2.00\n"

    response = csv_upload(client, cashier, contents)

    assert response.status_code == 403
    assert import_context["db"].query(Product).filter_by(name="Cashier Item").count() == 0


def test_import_rejects_unsupported_extension_and_missing_headers(import_context: dict[str, object]) -> None:
    client = import_context["client"]
    owner = import_context["owner"]

    unsupported = csv_upload(client, owner, "not a catalogue", filename="products.xls")
    missing_header = csv_upload(client, owner, "product_name,unit\nRice,kg\n")

    assert unsupported.status_code == 400
    assert missing_header.status_code == 400
    assert "selling_price" in missing_header.json()["detail"]
