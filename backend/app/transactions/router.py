from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import require_billing_user
from app.database import get_db
from app.models import User
from app.transactions.schemas import CheckoutRequest, CheckoutResponse
from app.transactions.service import checkout

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("/checkout", response_model=CheckoutResponse, status_code=status.HTTP_201_CREATED)
def create_checkout(
    payload: CheckoutRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_billing_user),
) -> CheckoutResponse:
    transaction, items = checkout(db, user, payload)
    return CheckoutResponse(
        id=transaction.id,
        status=transaction.status,
        subtotal=transaction.subtotal,
        discount_amount=transaction.discount_amount,
        tax_amount=transaction.tax_amount,
        total_amount=transaction.total_amount,
        payment_method=transaction.payment_method,
        items=[
            {
                "id": item.id,
                "product_id": item.product_id,
                "product_name": item.product_name,
                "unit": item.unit,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "discount_amount": item.discount_amount,
                "line_total": item.line_total,
            }
            for item in items
        ],
    )
