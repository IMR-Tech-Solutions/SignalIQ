from getpass import getpass

from db import audit, connection, imr
from pydantic import ValidationError
from security import NewUser, hasher


def bootstrap(user):
    with connection() as db:
        imr(db)
        db.execute("SELECT pg_advisory_xact_lock(121010)")
        if db.execute("SELECT 1 FROM tenant.member").fetchone():
            raise SystemExit(
                "Already initialized. Use the workspace to manage accounts."
            )
        audit(db, "setup", "Create first IMR administrator")
        db.execute(
            """INSERT INTO tenant.member(name,email,password_hash,role,must_change,platform_admin)
                      VALUES (%s,%s,%s,'Admin',false,true)""",
            (
                user.name.strip(),
                user.email.lower(),
                hasher.hash(user.password.get_secret_value()),
            ),
        )


if __name__ == "__main__":
    try:
        user = NewUser(
            name=input("Administrator name: "),
            email=input("Work email: "),
            password=getpass("Password (12+ characters): "),
            role="Admin",
        )
    except ValidationError:
        raise SystemExit("Check name, email and password length (12–256).") from None
    if user.password.get_secret_value() != getpass("Confirm password: "):
        raise SystemExit("Passwords differ.")
    bootstrap(user)
    print("IMR administrator created.")
