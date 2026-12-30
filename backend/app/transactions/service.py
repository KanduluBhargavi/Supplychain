from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import InventoryMovement, Product, Transaction, TransactionItem, User
from app.transactions.schemas import CheckoutRequest

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def checkout(db: Session, user: User, payload: CheckoutRequest) -> tuple[Transaction, list[TransactionItem]]:
    quantities = {item.product_id: item.quantity for item in payload.items}
    try:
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

        for product_id, quantity in quantities.items():
            product = products_by_id[product_id]
            if not product.is_active:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"{product.name} is inactive and cannot be sold.")
            if product.current_stock < quantity:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Not enough stock available for {product.name}.")

        line_values: list[tuple[Product, Decimal, Decimal]] = []
        subtotal = Decimal("0.00")
        for product_id, quantity in quantities.items():
            product = products_by_id[product_id]
            line_total = money(product.selling_price * quantity)
            line_values.append((product, quantity, line_total))
            subtotal += line_total
        subtotal = money(subtotal)
        discount_amount = money(payload.discount_amount)
        if discount_amount > subtotal:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Discount cannot be greater than the sale subtotal.")
        total_amount = money(subtotal - discount_amount)

        transaction = Transaction(
            store_id=user.store_id,
            cashier_user_id=user.id,
            status="completed",
            subtotal=subtotal,
            discount_amount=discount_amount,
            tax_amount=Decimal("0.00"),
            total_amount=total_amount,
            payment_method=payload.payment_method,
            occurred_at=datetime.now(timezone.utc),
        )
        db.add(transaction)
        db.flush()

        transaction_items: list[tuple[TransactionItem, Product, Decimal]] = []
        for product, quantity, line_total in line_values:
            item = TransactionItem(
                store_id=user.store_id,
                transaction_id=transaction.id,
                product_id=product.id,
                product_name=product.name,
                unit=product.unit,
                quantity=quantity,
                unit_price=product.selling_price,
                discount_amount=Decimal("0.00"),
                line_total=line_total,
            )
            db.add(item)
            product.current_stock -= quantity
            transaction_items.append((item, product, quantity))
        db.flush()

        now = datetime.now(timezone.utc)
        for item, product, quantity in transaction_items:
            db.add(
                InventoryMovement(
                    store_id=user.store_id,
                    product_id=product.id,
                    user_id=user.id,
                    transaction_item_id=item.id,
                    movement_type="sale",
                    quantity_change=-quantity,
                    occurred_at=now,
                    notes=f"POS checkout transaction {transaction.id}",
                )
            )
        db.flush()
        db.commit()
        return transaction, [item for item, _, _ in transaction_items]
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Checkout could not be saved. No stock or transaction changes were kept.",
        ) from exc
    except Exception:
        db.rollback()
        raise
