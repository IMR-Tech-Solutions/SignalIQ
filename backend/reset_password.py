"""Reset a member's password from the server and sign out their existing sessions."""

from getpass import getpass

from db import audit, connection, imr
from jobs import cache
from pydantic import SecretStr
from security import hasher, token_hash


def admins():
    with connection() as db:
        imr(db)
        return [
            row["email"]
            for row in db.execute(
                "SELECT email FROM tenant.member WHERE role='Admin' AND active ORDER BY email"
            )
        ]


def reset(email, password: SecretStr):
    if not 12 <= len(password.get_secret_value()) <= 256:
        raise SystemExit("Use 12 to 256 characters. Nothing was changed.")
    with connection() as db:
        imr(db)
        audit(db, "server", "Reset password from server and revoke sessions")
        row = db.execute(
            """UPDATE tenant.member SET password_hash=%s,must_change=false
               WHERE email=%s AND active RETURNING id""",
            (hasher.hash(password.get_secret_value()), email),
        ).fetchone()
        if not row:
            raise SystemExit("No active account has this email. Nothing was changed.")
        db.execute("DELETE FROM tenant.session WHERE member_id=%s", (row["id"],))
    cache.delete("login:" + token_hash(email))


if __name__ == "__main__":
    known = admins()
    print("Active administrators:", ", ".join(known) or "none")
    default = known[0] if len(known) == 1 else ""
    email = (
        input(f"Account email{f' [{default}]' if default else ''}: ").strip().lower()
        or default
    )
    password = getpass("New password (12+ characters, hidden while typing): ")
    if password != getpass("Confirm new password: "):
        raise SystemExit("Passwords differ. Nothing was changed.")
    reset(email, SecretStr(password))
    print("Password changed for", email)
