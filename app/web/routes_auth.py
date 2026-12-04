"""Admin authentication routes and security dependencies."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import IS_PRODUCTION
from app.core.database import get_db
from app.core.security import verify_password, create_access_token, decode_access_token
from app.models.user import User
from loguru import logger

router = APIRouter(prefix="/admin", tags=["auth"])
TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
if not TEMPLATES_DIR.exists():
    TEMPLATES_DIR = Path.cwd() / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


async def get_current_admin_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Dependency that verifies admin JWT cookie and returns authenticated User."""
    token = request.cookies.get("access_token")
    if not token:
        # Check Authorization header as fallback
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]

    if not token:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/admin/login"},
        )

    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/admin/login"},
        )

    user_email = payload["sub"]
    result = await db.execute(select(User).where(User.email == user_email))
    user = result.scalar_one_or_none()

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/admin/login"},
        )

    return user


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Render admin login page."""
    return templates.TemplateResponse(request=request, name="admin/login.html")


@router.post("/login", response_class=HTMLResponse)
async def login_action(
    request: Request,
    response: Response,
    email: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """Validate credentials and issue HTTP-only session cookie."""
    email_clean = email.strip().lower()
    result = await db.execute(select(User).where(User.email == email_clean))
    user = result.scalar_one_or_none()

    if not user or not verify_password(password, user.password_hash) or not user.is_active:
        return templates.TemplateResponse(
            request=request,
            name="admin/login.html",
            context={"error": "Invalid email or password", "email": email_clean},
            status_code=400,
        )

    # Update last login timestamp
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()

    # Generate token
    token = create_access_token(subject=user.email, role=user.role)

    # Set secure HTTP-only cookie and redirect to dashboard
    redirect = RedirectResponse(url="/admin", status_code=status.HTTP_303_SEE_OTHER)
    redirect.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="lax",
        max_age=43200,  # 12 hours
    )
    logger.info(f"Admin user logged in: {user.email}")
    return redirect


@router.get("/logout")
async def logout():
    """Clear session cookie and redirect to login."""
    redirect = RedirectResponse(url="/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    redirect.delete_cookie(key="access_token")
    return redirect
