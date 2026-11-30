import asyncio
import argparse
import sys
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, engine, Base
from app.core.security import hash_password
from app.models.user import User


async def create_admin(email: str, password: str, full_name: str, role: str):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.email == email))
        existing_user = result.scalar_one_or_none()
        if existing_user:
            print(f"Error: User with email '{email}' already exists.")
            sys.exit(1)

        hashed = hash_password(password)
        user = User(
            email=email,
            password_hash=hashed,
            full_name=full_name,
            role=role,
            is_active=True,
        )
        session.add(user)
        await session.commit()
        print(f"Success: Created {role} user '{email}' (Name: {full_name}).")


def main():
    parser = argparse.ArgumentParser(description="Create an administrator account for Ranjish-e-Hind.")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--password", required=True, help="Administrator plaintext password")
    parser.add_argument("--name", default="Chief Editor", help="Full name of administrator")
    parser.add_argument("--role", default="SUPER_ADMIN", choices=["SUPER_ADMIN", "EDITOR", "READONLY_AUDITOR"])
    args = parser.parse_args()

    asyncio.run(create_admin(args.email, args.password, args.name, args.role))


if __name__ == "__main__":
    main()
