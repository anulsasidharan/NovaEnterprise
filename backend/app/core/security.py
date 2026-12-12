"""
JWT authentication and role-based access control.

Three roles in ascending privilege order: viewer → analyst → admin.
`require_role(*roles)` is a FastAPI dependency factory that accepts a request only if
the caller's token carries one of the named roles (or any role above it via rank).
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel

from .config import get_settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token")

# Ordered from least to most privileged
ROLES: tuple[str, ...] = ("viewer", "analyst", "admin")
_ROLE_RANK: dict[str, int] = {r: i for i, r in enumerate(ROLES)}


class TokenData(BaseModel):
    sub: str
    role: str


def create_access_token(sub: str, role: str, expires_delta: timedelta | None = None) -> str:
    s = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=s.jwt_expire_minutes)
    )
    payload = {"sub": sub, "role": role, "exp": expire}
    return jwt.encode(payload, s.jwt_secret_key, algorithm=s.jwt_algorithm)


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> TokenData:
    s = get_settings()
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, s.jwt_secret_key, algorithms=[s.jwt_algorithm])
        sub: str = payload.get("sub", "")
        role: str = payload.get("role", "viewer")
        if not sub:
            raise credentials_exc
        return TokenData(sub=sub, role=role)
    except JWTError:
        raise credentials_exc


def require_role(*roles: str):
    """
    Dependency factory.  Usage::

        @router.get("/admin-only")
        async def handler(user: Annotated[TokenData, Depends(require_role("admin"))]):
            ...

    Accepts any role in `roles` or any role ranked above the minimum in `roles`.
    Raises 403 if the caller's role does not qualify.
    """
    if not roles:
        raise ValueError("require_role() needs at least one role argument")
    min_rank = min(_ROLE_RANK[r] for r in roles if r in _ROLE_RANK)

    async def _dependency(
        user: Annotated[TokenData, Depends(get_current_user)],
    ) -> TokenData:
        if _ROLE_RANK.get(user.role, -1) < min_rank:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Role '{user.role}' cannot access this resource. "
                    f"Required: {', '.join(roles)}."
                ),
            )
        return user

    return _dependency
