from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Product, User
from app.products.schemas import ProductCreate, ProductUpdate


def list_products(
    db: Session,
    store_id: int,
    *,
    search: str | None,
    category: str | None,
    include_inactive: bool,
    limit: int,
    offset: int,
) -> list[Product]:
    statement = select(Product).where(Product.store_id == store_id)
    if not include_inactive:
        statement = statement.where(Product.is_active.is_(True))
    if category:
        statement = statement.where(Product.category.ilike(category))
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(Product.name.ilike(pattern), Product.sku.ilike(pattern), Product.barcode.ilike(pattern))
        )
    statement = statement.order_by(Product.name, Product.id).limit(limit).offset(offset)
    return list(db.scalars(statement).all())


def get_product(db: Session, store_id: int, product_id: int) -> Product | None:
    return db.scalar(select(Product).where(Product.store_id == store_id, Product.id == product_id))


def add_product(db: Session, user: User, payload: ProductCreate) -> Product:
    product = Product(store_id=user.store_id, **payload.model_dump())
    db.add(product)
    return product


def update_product(db: Session, product: Product, payload: ProductUpdate) -> Product:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    return product
