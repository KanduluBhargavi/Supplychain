from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import InventoryMovement, Product, PurchaseItem, PurchaseRecord, Supplier, User
from app.inventory.schemas import PurchaseReceiptCreate, StockAdjustmentCreate

CENT = Decimal("0.01")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _commit_or_rollback(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This inventory change conflicts with an existing record. No changes were saved.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="The inventory change could not be saved. No changes were kept.") from exc


def receive_purchase(db: Session, user: User, payload: PurchaseReceiptCreate) -> tuple[PurchaseRecord, list[PurchaseItem]]:
    quantities = {item.product_id: item.quantity for item in payload.items}
    try:
        if payload.supplier_id is not None:
            supplier = db.scalar(
                select(Supplier).where(
                    Supplier.id == payload.supplier_id,
                    Supplier.store_id == user.store_id,
                    Supplier.is_active.is_(True),
                )
            )
            if supplier is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier not found in your store or inactive.")

        if payload.supplier_id is not None and payload.supplier_invoice_number:
            existing_invoice = db.scalar(
                select(PurchaseRecord.id).where(
                    PurchaseRecord.store_id == user.store_id,
                    PurchaseRecord.supplier_id == payload.supplier_id,
                    PurchaseRecord.supplier_invoice_number == payload.supplier_invoice_number,
                )
            )
            if existing_invoice is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This supplier invoice has already been recorded.")

        products = list(
            db.scalars(
                select(Product)
                .where(Product.store_id == user.store_id, Product.id.in_(quantities))
                .order_by(Product.id)
                .with_for_update()
            ).all()
        )
        products_by_id = {product.id: product for product in products}
        if len(products_by_id) != len(quantities):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more products could not be found in your store.")
        inactive = [product.name for product in products if not product.is_active]
        if inactive:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Inactive products cannot be received: {', '.join(inactive)}.")

        purchased_at = payload.purchased_at or datetime.now(timezone.utc)
        subtotal = sum((_money(line.unit_cost * line.quantity) for line in payload.items), Decimal("0.00"))
        subtotal = _money(subtotal)
        tax_amount = _money(payload.tax_amount)
        total_amount = _money(subtotal + tax_amount)
        now = datetime.now(timezone.utc)

        purchase = PurchaseRecord(
            store_id=user.store_id,
            supplier_id=payload.supplier_id,
            created_by_user_id=user.id,
            supplier_invoice_number=payload.supplier_invoice_number,
            status="received",
            subtotal=subtotal,
            tax_amount=tax_amount,
            total_amount=total_amount,
            purchased_at=purchased_at,
            received_at=now,
            notes=payload.notes,
        )
        db.add(purchase)
        db.flush()

        receipt_items: list[tuple[PurchaseItem, Product, Decimal]] = []
        for line in payload.items:
            product = products_by_id[line.product_id]
            line_total = _money(line.unit_cost * line.quantity)
            item = PurchaseItem(
                store_id=user.store_id,
                purchase_record_id=purchase.id,
                product_id=product.id,
                product_name=product.name,
                unit=product.unit,
                quantity=line.quantity,
                unit_cost=line.unit_cost,
                line_total=line_total,
            )
            db.add(item)
            product.current_stock += line.quantity
            receipt_items.append((item, product, line.quantity))
        db.flush()

        movements = [
            InventoryMovement(
                store_id=user.store_id,
                product_id=product.id,
                user_id=user.id,
                purchase_item_id=item.id,
                movement_type="purchase",
                quantity_change=quantity,
                occurred_at=now,
                notes=f"Purchase receipt {purchase.id}",
            )
            for item, product, quantity in receipt_items
        ]
        db.add_all(movements)
        db.flush()
        _commit_or_rollback(db)
        return purchase, [item for item, _, _ in receipt_items]
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="The purchase receipt could not be saved. No stock or purchase changes were kept.") from exc
    except Exception:
        db.rollback()
        raise


def adjust_stock(db: Session, user: User, payload: StockAdjustmentCreate) -> tuple[InventoryMovement, Product]:
    try:
        product = db.scalar(
            select(Product)
            .where(Product.id == payload.product_id, Product.store_id == user.store_id)
            .with_for_update()
        )
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found in your store.")
        if product.current_stock + payload.quantity_change < 0:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This adjustment would make stock negative.")

        now = datetime.now(timezone.utc)
        product.current_stock += payload.quantity_change
        movement = InventoryMovement(
            store_id=user.store_id,
            product_id=product.id,
            user_id=user.id,
            movement_type="adjustment",
            quantity_change=payload.quantity_change,
            occurred_at=now,
            notes=payload.reason,
        )
        db.add(movement)
        db.flush()
        _commit_or_rollback(db)
        return movement, product
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="The stock adjustment could not be saved. No changes were kept.") from exc
    except Exception:
        db.rollback()
        raise


def list_stock(db: Session, store_id: int, *, search: str | None, limit: int, offset: int) -> list[Product]:
    statement = select(Product).where(Product.store_id == store_id)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        statement = statement.where(or_(Product.name.ilike(pattern), Product.sku.ilike(pattern), Product.barcode.ilike(pattern)))
    return list(db.scalars(statement.order_by(Product.name, Product.id).limit(limit).offset(offset)).all())


def list_low_stock(db: Session, store_id: int, *, limit: int, offset: int) -> list[Product]:
    statement = (
        select(Product)
        .where(
            Product.store_id == store_id,
            Product.is_active.is_(True),
            Product.reorder_level.is_not(None),
            Product.current_stock <= Product.reorder_level,
        )
        .order_by(Product.current_stock, Product.name, Product.id)
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(statement).all())


def list_movements(
    db: Session,
    store_id: int,
    *,
    product_id: int | None,
    limit: int,
    offset: int,
) -> list[tuple[InventoryMovement, str, str | None]]:
    statement = (
        select(InventoryMovement, Product.name, User.full_name)
        .join(Product, (Product.id == InventoryMovement.product_id) & (Product.store_id == InventoryMovement.store_id))
        .outerjoin(User, (User.id == InventoryMovement.user_id) & (User.store_id == InventoryMovement.store_id))
        .where(InventoryMovement.store_id == store_id)
    )
    if product_id is not None:
        statement = statement.where(InventoryMovement.product_id == product_id)
    statement = statement.order_by(InventoryMovement.occurred_at.desc(), InventoryMovement.id.desc()).limit(limit).offset(offset)
    return list(db.execute(statement).all())
