"""Create the first store and owner account once, without storing a plain password."""

from getpass import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.database import get_engine
from app.models import Store, User

# Transaction-scoped PostgreSQL lock key reserved for the initial-owner bootstrap.
BOOTSTRAP_LOCK_NAMESPACE = 184522
BOOTSTRAP_LOCK_ID = 1
email_adapter = TypeAdapter(EmailStr)


def ask_required(prompt: str) -> str:
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("This value is required.")


def ask_email() -> str:
    while True:
        value = input("Owner's email: ").strip()
        try:
            return str(email_adapter.validate_python(value)).casefold()
        except ValidationError:
            print("Enter a valid email address.")


def ask_password() -> str:
    while True:
        password = getpass("Owner's password (hidden): ")
        confirmation = getpass("Confirm password (hidden): ")
        if not password:
            print("Password cannot be blank.")
        elif password != confirmation:
            print("The passwords did not match. Try again.")
        else:
            return password


def owner_exists(db: Session) -> bool:
    return db.scalar(select(User.id).where(User.role == "owner").limit(1)) is not None


def main() -> int:
    engine = None
    try:
        engine = get_engine()
        with Session(engine) as db:
            if owner_exists(db):
                print("An owner account already exists. Bootstrap stopped without creating records.")
                return 1

        print("Create the initial SupplyChain AI store and owner account.")
        store_name = ask_required("Store name: ")
        owner_name = ask_required("Owner's full name: ")
        owner_email = ask_email()
        owner_password = ask_password()
        owner_password_hash = hash_password(owner_password)
        del owner_password

        with Session(engine) as db:
            with db.begin():
                # Serialize bootstrap attempts without adding a schema object.
                db.execute(
                    text("SELECT pg_advisory_xact_lock(:namespace, :lock_id)"),
                    {"namespace": BOOTSTRAP_LOCK_NAMESPACE, "lock_id": BOOTSTRAP_LOCK_ID},
                )
                if owner_exists(db):
                    print("An owner account was created by another process. Bootstrap stopped without creating records.")
                    return 1

                store = Store(name=store_name)
                db.add(store)
                db.flush()
                owner = User(
                    store_id=store.id,
                    full_name=owner_name,
                    email=owner_email,
                    password_hash=owner_password_hash,
                    role="owner",
                    is_active=True,
                )
                db.add(owner)

        print(f"Created store '{store_name}' and its owner account for {owner_email}.")
        return 0
    except KeyboardInterrupt:
        print("Bootstrap cancelled. No account was created.", file=sys.stderr)
        return 130
    except (RuntimeError, SQLAlchemyError) as exc:
        # Do not print SQL parameters or user input in case a driver includes them.
        print(f"Bootstrap failed: {type(exc).__name__}. Check PostgreSQL availability and backend/.env.", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
