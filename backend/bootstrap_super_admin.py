"""Secure one-time CLI bootstrap command to initialize the platform Super Admin account.

Usage:
    python -m backend.bootstrap_super_admin
    # Or non-interactive with env vars (never hardcode secrets in code/compose):
    SUPER_ADMIN_USER_ID=owner SUPER_ADMIN_PASSWORD=... python -m backend.bootstrap_super_admin
    # Explicit password reset by server operator:
    python -m backend.bootstrap_super_admin --reset-password
"""

import argparse
import getpass
import os
import sys

from .auth import hash_password
from .tenancy import (
    SuperAdmin,
    ensure_mssu_bootstrapped,
    get_or_create_platform_settings,
    open_master_session,
    validate_user_id,
    write_audit_log,
)


def bootstrap_super_admin(
    user_id: str,
    password: str,
    full_name: str = "Platform Owner",
    email: str = "",
    reset_password: bool = False,
) -> SuperAdmin:
    safe_uid = validate_user_id(user_id)
    if len(password or "") < 8:
        raise ValueError("Super Admin password must be at least 8 characters long.")

    ensure_mssu_bootstrapped()

    with open_master_session() as mdb:
        get_or_create_platform_settings(mdb)
        existing = mdb.query(SuperAdmin).filter(SuperAdmin.user_id == safe_uid).first()
        any_admin = mdb.query(SuperAdmin).first()

        if existing:
            if not reset_password:
                raise RuntimeError(
                    f"Super Admin '{safe_uid}' already exists. Pass --reset-password only if you intend to rotate credentials."
                )
            existing.password_hash = hash_password(password)
            existing.full_name = full_name.strip() or existing.full_name
            if email.strip():
                existing.email = email.strip()
            existing.is_active = True
            mdb.commit()
            mdb.refresh(existing)
            write_audit_log(
                "super_admin.password_reset_cli",
                actor_type="system",
                actor_label="cli-bootstrap",
                target_type="super_admin",
                target_id=str(existing.id),
                details={"user_id": safe_uid},
                mdb=mdb,
            )
            mdb.refresh(existing)
            mdb.expunge(existing)
            return existing

        if any_admin and not reset_password:
            raise RuntimeError(
                "A Super Admin account already exists. One-time bootstrap is locked to prevent unauthorized account creation."
            )

        admin = SuperAdmin(
            user_id=safe_uid,
            full_name=full_name.strip() or "Platform Owner",
            email=email.strip(),
            password_hash=hash_password(password),
            is_active=True,
        )
        mdb.add(admin)
        mdb.commit()
        mdb.refresh(admin)
        write_audit_log(
            "super_admin.bootstrapped",
            actor_type="system",
            actor_label="cli-bootstrap",
            target_type="super_admin",
            target_id=str(admin.id),
            details={"user_id": safe_uid},
            mdb=mdb,
        )
        mdb.refresh(admin)
        mdb.expunge(admin)
        return admin


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize the one-time Quantum Scheduler Super Admin account.")
    parser.add_argument("--user-id", default=os.environ.get("SUPER_ADMIN_USER_ID", "").strip())
    parser.add_argument("--name", default=os.environ.get("SUPER_ADMIN_NAME", "Platform Owner").strip())
    parser.add_argument("--email", default=os.environ.get("SUPER_ADMIN_EMAIL", "").strip())
    parser.add_argument("--reset-password", action="store_true", help="Rotate password for an existing Super Admin ID.")
    args = parser.parse_args()

    user_id = args.user_id or input("Super Admin User ID: ").strip()
    env_pw = os.environ.get("SUPER_ADMIN_PASSWORD", "")
    if env_pw:
        password = env_pw
    else:
        password = getpass.getpass("Super Admin Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm Super Admin Password: ")
        if password != confirm:
            print("ERROR: Passwords do not match.", file=sys.stderr)
            return 1

    try:
        admin = bootstrap_super_admin(
            user_id=user_id,
            password=password,
            full_name=args.name,
            email=args.email,
            reset_password=args.reset_password,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    action = "rotated" if args.reset_password else "initialized"
    print(f"SUCCESS: Super Admin '{admin.user_id}' {action}. Sign in at /super-admin/login")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
