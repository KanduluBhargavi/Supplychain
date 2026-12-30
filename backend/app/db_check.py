"""Command-line check for PostgreSQL connectivity."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_engine


def main() -> None:
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except (RuntimeError, SQLAlchemyError):
        raise SystemExit(
            "Database connection failed. Check DATABASE_URL, PostgreSQL availability, "
            "and the database credentials in backend/.env."
        ) from None
    print("Database connection successful.")


if __name__ == "__main__":
    main()
