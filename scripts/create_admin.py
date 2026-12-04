import asyncio
import argparse
import getpass
import sys
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine, Base
from app.core.security import hash_password
from app.models.user import User


async def create_admin(email: str, password: str, full_name: str, role: str, reset: bool):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.email == email))
        existing_user = result.scalar_one_or_none()
        if existing_user and not reset:
            print(f"Error: User with email '{email}' already exists. Use --reset-password to change it.")
            sys.exit(1)
        if not existing_user and reset:
            print(f"Error: No user with email '{email}' to reset.")
            sys.exit(1)

        if existing_user:
            existing_user.password_hash = hash_password(password)
            await session.commit()
            print(f"Success: Password reset for '{email}'.")
            return

        session.add(User(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            role=role,
            is_active=True,
        ))
        await session.commit()
        print(f"Success: Created {role} user '{email}' (Name: {full_name}).")


def main():
    parser = argparse.ArgumentParser(description="Create an administrator account for Ranjish-e-Hind.")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--password", help="Plaintext password (omit to be prompted, which keeps it out of shell history)")
    parser.add_argument("--name", default="Chief Editor", help="Full name of administrator")
    parser.add_argument("--role", default="SUPER_ADMIN", choices=["SUPER_ADMIN", "EDITOR", "READONLY_AUDITOR"])
    parser.add_argument("--reset-password", action="store_true", help="Change the password of an existing user")
    args = parser.parse_args()

    password = args.password
    if not password:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            print("Error: Passwords do not match.")
            sys.exit(1)
    if len(password) < 12:
        print("Error: Password must be at least 12 characters.")
        sys.exit(1)

    asyncio.run(create_admin(args.email.strip().lower(), password, args.name, args.role, args.reset_password))


if __name__ == "__main__":
    main()
