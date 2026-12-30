from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_product_manager
from app.database import get_db
from app.models import User
from app.products.import_schemas import ProductImportSummary
from app.products.import_service import ImportFileError, ImportStorageError, import_products
from app.products.schemas import ProductCreate, ProductRead, ProductUpdate
from app.products.service import add_product, get_product, list_products, update_product

router = APIRouter(prefix="/products", tags=["products"])


@router.post("/import", response_model=ProductImportSummary)
async def import_product_catalogue(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> ProductImportSummary:
    try:
        data = await file.read()
        return import_products(db, store_id=user.store_id, filename=file.filename, data=data)
    except ImportFileError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ImportStorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    finally:
        await file.close()


def commit_or_conflict(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The product conflicts with an existing store record or database constraint.",
        ) from exc


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> ProductRead:
    product = add_product(db, user, payload)
    commit_or_conflict(db)
    db.refresh(product)
    return product


@router.get("", response_model=list[ProductRead])
def read_products(
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=100),
    include_inactive: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ProductRead]:
    return list_products(
        db,
        user.store_id,
        search=search,
        category=category,
        include_inactive=include_inactive,
        limit=limit,
        offset=offset,
    )


@router.get("/{product_id}", response_model=ProductRead)
def read_product(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ProductRead:
    product = get_product(db, user.store_id, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    return product


@router.patch("/{product_id}", response_model=ProductRead)
def edit_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> ProductRead:
    product = get_product(db, user.store_id, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    if not payload.model_fields_set:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide at least one product field to update.")
    product = update_product(db, product, payload)
    commit_or_conflict(db)
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_product(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_product_manager),
) -> Response:
    product = get_product(db, user.store_id, product_id)
    if product is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    product.is_active = False
    commit_or_conflict(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
