import os
from contextlib import contextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


app = FastAPI(
    title="Sistem Manajemen Inventori",
    version="1.2.0",
    description="REST API sederhana untuk manajemen inventori dengan PostgreSQL dan fondasi deployment VPS.",
)


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./inventory.db")


def build_engine(database_url: str):
    engine_kwargs = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(database_url, **engine_kwargs)


engine = build_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class InventoryItemModel(Base):
    __tablename__ = "inventory_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sku: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    location: Mapped[str] = mapped_column(String(100), nullable=False, default="warehouse-1")
    minimum_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class InventoryItemBase(BaseModel):
    sku: str = Field(..., min_length=3, max_length=50, examples=["SKU-001"])
    name: str = Field(..., min_length=2, max_length=100, examples=["Keyboard Mechanical"])
    quantity: int = Field(..., ge=0, examples=[25])
    location: str = Field(default="warehouse-1", min_length=2, max_length=100)
    minimum_stock: int = Field(default=0, ge=0, examples=[10])


class InventoryItemCreate(InventoryItemBase):
    pass


class InventoryItemUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=3, max_length=50)
    name: str | None = Field(default=None, min_length=2, max_length=100)
    quantity: int | None = Field(default=None, ge=0)
    location: str | None = Field(default=None, min_length=2, max_length=100)
    minimum_stock: int | None = Field(default=None, ge=0)


class InventoryItem(InventoryItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class InventoryDeleteResponse(BaseModel):
    message: str


@contextmanager
def session_scope():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def ensure_unique_sku(session: Session, sku: str, exclude_item_id: int | None = None) -> None:
    statement = select(InventoryItemModel).where(InventoryItemModel.sku == sku)
    for existing_item in session.scalars(statement):
        if existing_item.id != exclude_item_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="SKU already exists.",
            )


def to_schema(item: InventoryItemModel) -> InventoryItem:
    return InventoryItem.model_validate(item)


@app.on_event("startup")
def startup_event() -> None:
    Base.metadata.create_all(bind=engine)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "timestamp": utc_now().isoformat(),
    }


@app.get("/items", response_model=list[InventoryItem], tags=["inventory"])
def list_items(db: Session = Depends(get_db_session)) -> list[InventoryItem]:
    items = db.scalars(select(InventoryItemModel).order_by(InventoryItemModel.id)).all()
    return [to_schema(item) for item in items]


@app.get("/items/low-stock", response_model=list[InventoryItem], tags=["inventory"])
def list_low_stock_items(db: Session = Depends(get_db_session)) -> list[InventoryItem]:
    statement = select(InventoryItemModel).where(InventoryItemModel.quantity <= InventoryItemModel.minimum_stock)
    items = db.scalars(statement.order_by(InventoryItemModel.id)).all()
    return [to_schema(item) for item in items]


@app.get("/items/{item_id}", response_model=InventoryItem, tags=["inventory"])
def get_item(item_id: int, db: Session = Depends(get_db_session)) -> InventoryItem:
    item = db.get(InventoryItemModel, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    return to_schema(item)


@app.post(
    "/items",
    response_model=InventoryItem,
    status_code=status.HTTP_201_CREATED,
    tags=["inventory"],
)
def create_item(payload: InventoryItemCreate) -> InventoryItem:
    with session_scope() as db:
        ensure_unique_sku(db, payload.sku)

        item = InventoryItemModel(
            sku=payload.sku,
            name=payload.name,
            quantity=payload.quantity,
            location=payload.location,
            minimum_stock=payload.minimum_stock,
            created_at=utc_now(),
            updated_at=utc_now(),
        )
        db.add(item)
        db.flush()
        db.refresh(item)
        return to_schema(item)


@app.put("/items/{item_id}", response_model=InventoryItem, tags=["inventory"])
def update_item(item_id: int, payload: InventoryItemCreate) -> InventoryItem:
    with session_scope() as db:
        existing_item = db.get(InventoryItemModel, item_id)
        if existing_item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")

        ensure_unique_sku(db, payload.sku, exclude_item_id=item_id)

        existing_item.sku = payload.sku
        existing_item.name = payload.name
        existing_item.quantity = payload.quantity
        existing_item.location = payload.location
        existing_item.minimum_stock = payload.minimum_stock
        existing_item.updated_at = utc_now()
        db.add(existing_item)
        db.flush()
        db.refresh(existing_item)
        return to_schema(existing_item)


@app.patch("/items/{item_id}", response_model=InventoryItem, tags=["inventory"])
def patch_item(item_id: int, payload: InventoryItemUpdate) -> InventoryItem:
    with session_scope() as db:
        existing_item = db.get(InventoryItemModel, item_id)
        if existing_item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")

        new_sku = payload.sku if payload.sku is not None else existing_item.sku
        ensure_unique_sku(db, new_sku, exclude_item_id=item_id)

        if payload.sku is not None:
            existing_item.sku = payload.sku
        if payload.name is not None:
            existing_item.name = payload.name
        if payload.quantity is not None:
            existing_item.quantity = payload.quantity
        if payload.location is not None:
            existing_item.location = payload.location
        if payload.minimum_stock is not None:
            existing_item.minimum_stock = payload.minimum_stock

        existing_item.updated_at = utc_now()
        db.add(existing_item)
        db.flush()
        db.refresh(existing_item)
        return to_schema(existing_item)


@app.delete("/items/{item_id}", response_model=InventoryDeleteResponse, tags=["inventory"])
def delete_item(item_id: int) -> InventoryDeleteResponse:
    with session_scope() as db:
        existing_item = db.get(InventoryItemModel, item_id)
        if existing_item is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")

        db.delete(existing_item)
        return InventoryDeleteResponse(message="Item deleted successfully.")
