from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_product_manager
from app.database import get_db
from app.inventory.schemas import (
    InventoryMovementRead,
    LowStockProductRead,
    PurchaseReceiptCreate,
    PurchaseReceiptItemRead,
    PurchaseReceiptRead,
    StockAdjustmentCreate,
    StockAdjustmentRead,
    StockProductRead,
)
from app.inventory.service import adjust_stock, list_low_stock, list_movements, list_stock, receive_purchase
from app.models import User

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.post("/receipts", response_model=PurchaseReceiptRead, status_code=status.HTTP_201_CREATED)
def create_purchase_receipt(
    payload: PurchaseReceiptCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> PurchaseReceiptRead:
    purchase, items = receive_purchase(db, user, payload)
    return PurchaseReceiptRead(
        id=purchase.id,
        supplier_id=purchase.supplier_id,
        supplier_invoice_number=purchase.supplier_invoice_number,
        status=purchase.status,
        subtotal=purchase.subtotal,
        tax_amount=purchase.tax_amount,
        total_amount=purchase.total_amount,
        purchased_at=purchase.purchased_at,
        received_at=purchase.received_at,
        items=[
            PurchaseReceiptItemRead(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product_name,
                unit=item.unit,
                quantity=item.quantity,
                unit_cost=item.unit_cost,
                line_total=item.line_total,
            )
            for item in items
        ],
    )


@router.post("/adjustments", response_model=StockAdjustmentRead, status_code=status.HTTP_201_CREATED)
def create_stock_adjustment(
    payload: StockAdjustmentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> StockAdjustmentRead:
    movement, product = adjust_stock(db, user, payload)
    return StockAdjustmentRead(
        movement_id=movement.id,
        product_id=product.id,
        product_name=product.name,
        quantity_change=movement.quantity_change,
        current_stock=product.current_stock,
        reason=movement.notes or "",
        user_id=movement.user_id,
        occurred_at=movement.occurred_at,
    )


@router.get("/stock", response_model=list[StockProductRead])
def read_stock(
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[StockProductRead]:
    return list_stock(db, user.store_id, search=search, limit=limit, offset=offset)


@router.get("/low-stock", response_model=list[LowStockProductRead])
def read_low_stock(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[LowStockProductRead]:
    return list_low_stock(db, user.store_id, limit=limit, offset=offset)


@router.get("/movements", response_model=list[InventoryMovementRead])
def read_inventory_movements(
    product_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> list[InventoryMovementRead]:
    rows = list_movements(db, user.store_id, product_id=product_id, limit=limit, offset=offset)
    return [
        InventoryMovementRead(
            id=movement.id,
            product_id=movement.product_id,
            product_name=product_name,
            movement_type=movement.movement_type,
            quantity_change=movement.quantity_change,
            occurred_at=movement.occurred_at,
            reason=movement.notes,
            user_id=movement.user_id,
            user_name=user_name,
            purchase_item_id=movement.purchase_item_id,
            transaction_item_id=movement.transaction_item_id,
        )
        for movement, product_name, user_name in rows
    ]
