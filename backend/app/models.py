"""SQLAlchemy models for the approved SupplyChain AI schema."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Kolkata")
    currency_code: Mapped[str] = mapped_column(CHAR(3), nullable=False, server_default="INR")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    users: Mapped[list["User"]] = relationship(back_populates="store")
    products: Mapped[list["Product"]] = relationship(back_populates="store")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="store")
    suppliers: Mapped[list["Supplier"]] = relationship(back_populates="store")
    purchase_records: Mapped[list["PurchaseRecord"]] = relationship(back_populates="store")
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(back_populates="store")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("store_id", "email", name="uq_users_store_email"),
        UniqueConstraint("store_id", "id", name="uq_users_store_id_id"),
        CheckConstraint("role IN ('owner', 'manager', 'cashier')", name="ck_users_role"),
        Index("ix_users_store_id", "store_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    store: Mapped[Store] = relationship(back_populates="users")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="cashier", foreign_keys="Transaction.cashier_user_id", viewonly=True)
    purchase_records: Mapped[list["PurchaseRecord"]] = relationship(back_populates="created_by", foreign_keys="PurchaseRecord.created_by_user_id", viewonly=True)
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(back_populates="user", foreign_keys="InventoryMovement.user_id", viewonly=True)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("store_id", "id", name="uq_products_store_id_id"),
        CheckConstraint("selling_price >= 0", name="ck_products_selling_price_nonnegative"),
        CheckConstraint("cost_price IS NULL OR cost_price >= 0", name="ck_products_cost_price_nonnegative"),
        CheckConstraint("current_stock >= 0", name="ck_products_stock_nonnegative"),
        CheckConstraint("reorder_level IS NULL OR reorder_level >= 0", name="ck_products_reorder_nonnegative"),
        Index("uq_products_store_sku", "store_id", "sku", unique=True, postgresql_where=text("sku IS NOT NULL")),
        Index("uq_products_store_barcode", "store_id", "barcode", unique=True, postgresql_where=text("barcode IS NOT NULL")),
        Index("ix_products_store_category", "store_id", "category"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    sku: Mapped[str | None] = mapped_column(String(80))
    barcode: Mapped[str | None] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    current_stock: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, server_default="0")
    reorder_level: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    store: Mapped[Store] = relationship(back_populates="products")
    transaction_items: Mapped[list["TransactionItem"]] = relationship(back_populates="product", foreign_keys="[TransactionItem.store_id, TransactionItem.product_id]", viewonly=True)
    purchase_items: Mapped[list["PurchaseItem"]] = relationship(back_populates="product", foreign_keys="[PurchaseItem.store_id, PurchaseItem.product_id]", viewonly=True)
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(back_populates="product", foreign_keys="[InventoryMovement.store_id, InventoryMovement.product_id]", viewonly=True)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("store_id", "id", name="uq_transactions_store_id_id"),
        ForeignKeyConstraint(["store_id", "cashier_user_id"], ["users.store_id", "users.id"], name="fk_transactions_store_cashier", ondelete="RESTRICT"),
        CheckConstraint("status IN ('completed', 'cancelled', 'refunded')", name="ck_transactions_status"),
        CheckConstraint("subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0 AND total_amount >= 0", name="ck_transactions_amounts_nonnegative"),
        CheckConstraint("total_amount = subtotal - discount_amount + tax_amount", name="ck_transactions_total_consistent"),
        Index("uq_transactions_store_receipt", "store_id", "receipt_number", unique=True, postgresql_where=text("receipt_number IS NOT NULL")),
        Index("ix_transactions_store_occurred", "store_id", "occurred_at"),
        Index("ix_transactions_store_cashier", "store_id", "cashier_user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    cashier_user_id: Mapped[int | None] = mapped_column(BigInteger)
    receipt_number: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(30))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    store: Mapped[Store] = relationship(back_populates="transactions")
    cashier: Mapped[User | None] = relationship(back_populates="transactions", foreign_keys=[store_id, cashier_user_id], viewonly=True)
    items: Mapped[list["TransactionItem"]] = relationship(back_populates="transaction", foreign_keys="[TransactionItem.store_id, TransactionItem.transaction_id]", viewonly=True)


class TransactionItem(Base):
    __tablename__ = "transaction_items"
    __table_args__ = (
        UniqueConstraint("store_id", "id", name="uq_transaction_items_store_id_id"),
        ForeignKeyConstraint(["store_id", "transaction_id"], ["transactions.store_id", "transactions.id"], name="fk_transaction_items_store_transaction", ondelete="RESTRICT"),
        ForeignKeyConstraint(["store_id", "product_id"], ["products.store_id", "products.id"], name="fk_transaction_items_store_product", ondelete="RESTRICT"),
        CheckConstraint("quantity > 0", name="ck_transaction_items_quantity_positive"),
        CheckConstraint("unit_price >= 0 AND discount_amount >= 0 AND line_total >= 0", name="ck_transaction_items_amounts_nonnegative"),
        CheckConstraint("discount_amount <= round(quantity * unit_price, 2)", name="ck_transaction_items_discount_lte_gross"),
        CheckConstraint("line_total = round(quantity * unit_price - discount_amount, 2)", name="ck_transaction_items_line_consistent"),
        Index("ix_transaction_items_store_product_transaction", "store_id", "product_id", "transaction_id"),
        Index("ix_transaction_items_store_transaction", "store_id", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    transaction_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[int | None] = mapped_column(BigInteger)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    transaction: Mapped[Transaction] = relationship(back_populates="items", foreign_keys=[store_id, transaction_id], viewonly=True)
    product: Mapped[Product | None] = relationship(back_populates="transaction_items", foreign_keys=[store_id, product_id], viewonly=True)
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(back_populates="transaction_item", foreign_keys="[InventoryMovement.store_id, InventoryMovement.transaction_item_id]", viewonly=True)


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("store_id", "id", name="uq_suppliers_store_id_id"), Index("ix_suppliers_store_id", "store_id"))

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    store: Mapped[Store] = relationship(back_populates="suppliers")
    purchase_records: Mapped[list["PurchaseRecord"]] = relationship(back_populates="supplier", foreign_keys="PurchaseRecord.supplier_id", viewonly=True)


class PurchaseRecord(Base):
    __tablename__ = "purchase_records"
    __table_args__ = (
        UniqueConstraint("store_id", "id", name="uq_purchase_records_store_id_id"),
        ForeignKeyConstraint(["store_id", "supplier_id"], ["suppliers.store_id", "suppliers.id"], name="fk_purchase_records_store_supplier", ondelete="RESTRICT"),
        ForeignKeyConstraint(["store_id", "created_by_user_id"], ["users.store_id", "users.id"], name="fk_purchase_records_store_creator", ondelete="RESTRICT"),
        CheckConstraint("status IN ('draft', 'received', 'cancelled')", name="ck_purchase_records_status"),
        CheckConstraint("subtotal >= 0 AND tax_amount >= 0 AND total_amount >= 0", name="ck_purchase_records_amounts_nonnegative"),
        CheckConstraint("total_amount = subtotal + tax_amount", name="ck_purchase_records_total_consistent"),
        Index("uq_purchase_records_store_invoice", "store_id", "supplier_id", "supplier_invoice_number", unique=True, postgresql_where=text("supplier_invoice_number IS NOT NULL")),
        Index("ix_purchase_records_store_purchased", "store_id", "purchased_at"),
        Index("ix_purchase_records_store_supplier", "store_id", "supplier_id"),
        Index("ix_purchase_records_store_creator", "store_id", "created_by_user_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    supplier_id: Mapped[int | None] = mapped_column(BigInteger)
    created_by_user_id: Mapped[int | None] = mapped_column(BigInteger)
    supplier_invoice_number: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, server_default="0")
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    store: Mapped[Store] = relationship(back_populates="purchase_records")
    supplier: Mapped[Supplier | None] = relationship(back_populates="purchase_records", foreign_keys=[store_id, supplier_id], viewonly=True)
    created_by: Mapped[User | None] = relationship(back_populates="purchase_records", foreign_keys=[store_id, created_by_user_id], viewonly=True)
    items: Mapped[list["PurchaseItem"]] = relationship(back_populates="purchase_record", foreign_keys="[PurchaseItem.store_id, PurchaseItem.purchase_record_id]", viewonly=True)


class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    __table_args__ = (
        UniqueConstraint("store_id", "id", name="uq_purchase_items_store_id_id"),
        ForeignKeyConstraint(["store_id", "purchase_record_id"], ["purchase_records.store_id", "purchase_records.id"], name="fk_purchase_items_store_purchase", ondelete="RESTRICT"),
        ForeignKeyConstraint(["store_id", "product_id"], ["products.store_id", "products.id"], name="fk_purchase_items_store_product", ondelete="RESTRICT"),
        CheckConstraint("quantity > 0", name="ck_purchase_items_quantity_positive"),
        CheckConstraint("unit_cost >= 0 AND line_total >= 0", name="ck_purchase_items_amounts_nonnegative"),
        CheckConstraint("line_total = round(quantity * unit_cost, 2)", name="ck_purchase_items_line_consistent"),
        Index("ix_purchase_items_store_product_purchase", "store_id", "product_id", "purchase_record_id"),
        Index("ix_purchase_items_store_purchase", "store_id", "purchase_record_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    purchase_record_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    product_id: Mapped[int | None] = mapped_column(BigInteger)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    purchase_record: Mapped[PurchaseRecord] = relationship(back_populates="items", foreign_keys=[store_id, purchase_record_id], viewonly=True)
    product: Mapped[Product | None] = relationship(back_populates="purchase_items", foreign_keys=[store_id, product_id], viewonly=True)
    inventory_movements: Mapped[list["InventoryMovement"]] = relationship(back_populates="purchase_item", foreign_keys="[InventoryMovement.store_id, InventoryMovement.purchase_item_id]", viewonly=True)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        ForeignKeyConstraint(["store_id", "product_id"], ["products.store_id", "products.id"], name="fk_inventory_movements_store_product", ondelete="RESTRICT"),
        ForeignKeyConstraint(["store_id", "user_id"], ["users.store_id", "users.id"], name="fk_inventory_movements_store_user", ondelete="RESTRICT"),
        ForeignKeyConstraint(["store_id", "transaction_item_id"], ["transaction_items.store_id", "transaction_items.id"], name="fk_inventory_movements_store_transaction_item", ondelete="RESTRICT"),
        ForeignKeyConstraint(["store_id", "purchase_item_id"], ["purchase_items.store_id", "purchase_items.id"], name="fk_inventory_movements_store_purchase_item", ondelete="RESTRICT"),
        CheckConstraint("movement_type IN ('opening_stock', 'sale', 'purchase', 'adjustment', 'return', 'waste', 'sale_reversal')", name="ck_inventory_movements_type"),
        CheckConstraint("quantity_change <> 0", name="ck_inventory_movements_nonzero"),
        CheckConstraint("movement_type NOT IN ('opening_stock', 'purchase', 'return', 'sale_reversal') OR quantity_change > 0", name="ck_inventory_movements_positive_types"),
        CheckConstraint("movement_type NOT IN ('sale', 'waste') OR quantity_change < 0", name="ck_inventory_movements_negative_types"),
        CheckConstraint("NOT (transaction_item_id IS NOT NULL AND purchase_item_id IS NOT NULL)", name="ck_inventory_movements_one_source"),
        CheckConstraint("movement_type NOT IN ('sale', 'sale_reversal') OR transaction_item_id IS NOT NULL", name="ck_inventory_movements_sale_source"),
        CheckConstraint("movement_type <> 'purchase' OR purchase_item_id IS NOT NULL", name="ck_inventory_movements_purchase_source"),
        Index("ix_inventory_movements_store_product_time", "store_id", "product_id", "occurred_at"),
        Index("ix_inventory_movements_store_user", "store_id", "user_id"),
        Index("ix_inventory_movements_store_transaction_item", "store_id", "transaction_item_id"),
        Index("ix_inventory_movements_store_purchase_item", "store_id", "purchase_item_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    store_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("stores.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int | None] = mapped_column(BigInteger)
    transaction_item_id: Mapped[int | None] = mapped_column(BigInteger)
    purchase_item_id: Mapped[int | None] = mapped_column(BigInteger)
    movement_type: Mapped[str] = mapped_column(String(30), nullable=False)
    quantity_change: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))

    store: Mapped[Store] = relationship(back_populates="inventory_movements")
    product: Mapped[Product] = relationship(back_populates="inventory_movements", foreign_keys=[store_id, product_id], viewonly=True)
    user: Mapped[User | None] = relationship(back_populates="inventory_movements", foreign_keys=[store_id, user_id], viewonly=True)
    transaction_item: Mapped[TransactionItem | None] = relationship(back_populates="inventory_movements", foreign_keys=[store_id, transaction_item_id], viewonly=True)
    purchase_item: Mapped[PurchaseItem | None] = relationship(back_populates="inventory_movements", foreign_keys=[store_id, purchase_item_id], viewonly=True)
