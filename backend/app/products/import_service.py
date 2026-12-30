"""Parse and import CSV/XLSX catalogue files without changing stock history."""

import csv
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from openpyxl import load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Product, Store
from app.products.import_schemas import ImportRowError, ProductImportSummary
from app.products.schemas import ProductCreate

SUPPORTED_COLUMNS = {
    "product_name": "name",
    "sku": "sku",
    "barcode": "barcode",
    "category": "category",
    "unit": "unit",
    "selling_price": "selling_price",
    "cost_price": "cost_price",
    "reorder_level": "reorder_level",
}
REQUIRED_COLUMNS = {"product_name", "unit", "selling_price"}


class ImportFileError(ValueError):
    """The uploaded file cannot be read as a supported product file."""


class ImportStorageError(RuntimeError):
    """The database could not safely finish the import transaction."""


def _cell_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    value = str(value).strip()
    return value or None


def _read_csv(data: bytes) -> tuple[list[str], list[tuple[int, dict[str, Any]]]]:
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportFileError("CSV must be encoded as UTF-8.") from exc

    reader = csv.DictReader(StringIO(content, newline=""))
    if not reader.fieldnames:
        raise ImportFileError("CSV file is empty or does not contain a header row.")
    headers = [str(header or "").strip().casefold() for header in reader.fieldnames]
    reader.fieldnames = headers
    rows = [(line_number, row) for line_number, row in enumerate(reader, start=2) if any(_cell_text(value) for value in row.values())]
    return headers, rows


def _read_xlsx(data: bytes) -> tuple[list[str], list[tuple[int, dict[str, Any]]]]:
    try:
        workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
        sheet = workbook.active
        values = sheet.iter_rows(values_only=True)
        header_row = next(values, None)
        if not header_row:
            raise ImportFileError("Excel file is empty or does not contain a header row.")
        headers = [str(header or "").strip().casefold() for header in header_row]
        rows = []
        for row_number, values_row in enumerate(values, start=2):
            row = {headers[index]: value for index, value in enumerate(values_row) if index < len(headers)}
            if any(_cell_text(value) for value in row.values()):
                rows.append((row_number, row))
        return headers, rows
    except ImportFileError:
        raise
    except (BadZipFile, OSError, ValueError, KeyError) as exc:
        raise ImportFileError("Excel file could not be read. Upload a valid .xlsx workbook.") from exc
    finally:
        if "workbook" in locals():
            workbook.close()


def read_product_file(filename: str | None, data: bytes) -> list[tuple[int, dict[str, Any]]]:
    extension = Path(filename or "").suffix.casefold()
    if extension == ".csv":
        headers, rows = _read_csv(data)
    elif extension == ".xlsx":
        headers, rows = _read_xlsx(data)
    else:
        raise ImportFileError("Upload a CSV (.csv) or Excel (.xlsx) file.")

    if len(headers) != len(set(headers)):
        raise ImportFileError("The file contains duplicate column headers.")
    missing_headers = REQUIRED_COLUMNS - set(headers)
    if missing_headers:
        missing = ", ".join(sorted(missing_headers))
        raise ImportFileError(f"Missing required column(s): {missing}.")
    return rows


def _row_payload(row: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for source_name, model_name in SUPPORTED_COLUMNS.items():
        if source_name in row:
            value = row[source_name]
            payload[model_name] = _cell_text(value) if model_name in {"name", "sku", "barcode", "category", "unit"} else value
    return payload


def _record_validation_errors(row_number: int, exc: ValidationError) -> list[ImportRowError]:
    return [
        ImportRowError(
            row=row_number,
            field=str(error["loc"][0]) if error.get("loc") else "row",
            message=str(error["msg"]),
        )
        for error in exc.errors()
    ]


def _identifier(value: str | None) -> str | None:
    return value.strip().casefold() if value else None


def import_products(
    db: Session,
    *,
    store_id: int,
    filename: str | None,
    data: bytes,
) -> ProductImportSummary:
    rows = read_product_file(filename, data)
    errors: list[ImportRowError] = []
    valid_rows: list[tuple[int, ProductCreate]] = []

    for row_number, row in rows:
        try:
            payload = ProductCreate(**_row_payload(row))
            if payload.selling_price <= Decimal("0"):
                errors.append(ImportRowError(row=row_number, field="selling_price", message="Selling price must be greater than zero."))
                continue
            valid_rows.append((row_number, payload))
        except ValidationError as exc:
            errors.extend(_record_validation_errors(row_number, exc))

    # Locking the store row serializes imports for this store. The unique
    # indexes remain the final guard if another product write races this import.
    try:
        store_exists = db.scalar(select(Store.id).where(Store.id == store_id).with_for_update())
        if store_exists is None:
            raise ImportStorageError("The authenticated store is no longer available.")

        existing_identifiers = db.execute(
            select(Product.sku, Product.barcode).where(Product.store_id == store_id)
        ).all()
        seen_skus = {_identifier(sku) for sku, _ in existing_identifiers if _identifier(sku)}
        seen_barcodes = {_identifier(barcode) for _, barcode in existing_identifiers if _identifier(barcode)}

        inserted_rows = 0
        for row_number, payload in valid_rows:
            row_errors: list[ImportRowError] = []
            sku_key = _identifier(payload.sku)
            barcode_key = _identifier(payload.barcode)
            if sku_key and sku_key in seen_skus:
                row_errors.append(ImportRowError(row=row_number, field="sku", message="SKU is duplicated in this file or already exists in this store."))
            if barcode_key and barcode_key in seen_barcodes:
                row_errors.append(ImportRowError(row=row_number, field="barcode", message="Barcode is duplicated in this file or already exists in this store."))
            if row_errors:
                errors.extend(row_errors)
                continue

            try:
                with db.begin_nested():
                    db.add(Product(store_id=store_id, current_stock=Decimal("0"), **payload.model_dump()))
                    db.flush()
            except IntegrityError:
                errors.append(
                    ImportRowError(
                        row=row_number,
                        field="row",
                        message="Product conflicts with an existing record or database constraint; row was skipped.",
                    )
                )
                continue

            inserted_rows += 1
            if sku_key:
                seen_skus.add(sku_key)
            if barcode_key:
                seen_barcodes.add(barcode_key)

        skipped_rows = len(rows) - inserted_rows
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise ImportStorageError("The product import could not be committed; no rows from this batch were saved.") from exc
    except ImportStorageError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ImportStorageError("The product import could not be safely completed; no rows from this batch were saved.") from exc

    return ProductImportSummary(
        total_rows=len(rows),
        successful_rows=inserted_rows,
        skipped_rows=skipped_rows,
        errors=errors,
    )
