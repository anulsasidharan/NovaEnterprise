"""
Auth routes — P3-1 (JWT + RBAC) and P3-2 (demo auth routes).

Demo users are hardcoded here so the system works with LLM_PROVIDER=fake and
no database in Phase 3. Phase 12 (Document Management) will replace this with
a real user repository and password hashing.

Endpoints:
  POST /api/v1/auth/token          — standard OAuth2 password flow → JWT
  GET  /api/v1/auth/demo-token/{role} — instant token for any role (dev/demo only)
  GET  /api/v1/auth/me             — inspect the current token (any authenticated role)
  GET  /api/v1/auth/admin-only     — example route that requires admin
  GET  /api/v1/auth/analyst-only   — example route that requires analyst or admin
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from ..core.security import (
    ROLES,
    TokenData,
    create_access_token,
    get_current_user,
    require_role,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Hardcoded demo credentials — viewer / analyst / admin
_DEMO_USERS: dict[str, dict[str, str]] = {
    "viewer@nova.com":  {"password": "viewer123",  "role": "viewer"},
    "analyst@nova.com": {"password": "analyst123", "role": "analyst"},
    "admin@nova.com":   {"password": "admin123",   "role": "admin"},
}


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class UserInfo(BaseModel):
    sub: str
    role: str


@router.post("/token", response_model=Token, summary="Login and get a JWT")
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    user = _DEMO_USERS.get(form.username)
    if not user or user["password"] != form.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(sub=form.username, role=user["role"])
    return Token(access_token=token, role=user["role"])


@router.get(
    "/demo-token/{role}",
    response_model=Token,
    summary="Get a pre-minted demo JWT for any role (dev only)",
)
async def demo_token(role: str):
    if role not in ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown role '{role}'. Valid roles: {', '.join(ROLES)}",
        )
    email = f"{role}@nova.com"
    token = create_access_token(sub=email, role=role)
    return Token(access_token=token, role=role)


@router.get("/me", response_model=UserInfo, summary="Current token identity")
async def me(user: Annotated[TokenData, Depends(get_current_user)]):
    return UserInfo(sub=user.sub, role=user.role)


@router.get("/admin-only", summary="Admin-only example route")
async def admin_only(user: Annotated[TokenData, Depends(require_role("admin"))]):
    return {"message": f"Hello, {user.sub}. Admin access confirmed."}


@router.get("/analyst-only", summary="Analyst-or-admin example route")
async def analyst_only(
    user: Annotated[TokenData, Depends(require_role("analyst", "admin"))],
):
    return {"message": f"Hello, {user.sub}. Analyst/admin access confirmed."}
