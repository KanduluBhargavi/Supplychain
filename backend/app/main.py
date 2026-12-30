import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from app.auth.router import router as auth_router
from app.inventory.router import router as inventory_router
from app.products.router import router as products_router
from app.transactions.router import router as transactions_router

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def get_allowed_origins() -> list[str]:
    """Read comma-separated browser origins from the environment."""
    configured_origins = os.getenv("CORS_ORIGINS", "http://localhost:5174")
    return [origin.strip() for origin in configured_origins.split(",") if origin.strip()]


app = FastAPI(
    title="SupplyChain AI API",
    description="Foundation API for the SupplyChain AI retail management project.",
    version="0.1.0",
)

app.include_router(auth_router)
app.include_router(products_router)
app.include_router(transactions_router)
app.include_router(inventory_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/")
def read_root() -> dict[str, str]:
    return {"message": "Welcome to the SupplyChain AI API"}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
