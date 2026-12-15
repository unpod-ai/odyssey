"""FastAPI dependency wiring — the one place `Settings` becomes request-
scoped. Kept separate from `settings.py` itself so `domain/`/`repositories/`
never import fastapi (STRUCTURE.md's "domain: zero fastapi imports" rule)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from typing import Literal, Optional, Tuple

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from odyssey_api.index.manager import IndexHandle, get_index
from odyssey_api.repositories import read_keys
from odyssey_api.settings import Settings, get_settings

__all__ = [
    "Principal",
    "get_settings_dep",
    "get_index_dep",
    "get_principal",
    "require_admin",
    "require_api_key",
]

_bearer = HTTPBearer(auto_error=False)


def get_settings_dep() -> Settings:
    return get_settings()


def get_index_dep(settings: Settings = Depends(get_settings_dep)) -> IndexHandle:
    return get_index(settings)


@dataclass(frozen=True)
class Principal:
    """Who is asking, as the bearer token says.

    ``admin`` (the ``ODYSSEY_API_AUTH_KEY`` key) and ``open`` (nothing is
    configured: a local dev setup) see every product. ``product`` -- a read key
    from ``odyssey api read-key create`` -- sees one product's journeys and
    nothing that is not tagged with a product.
    """

    mode: Literal["open", "admin", "product"]
    product_slug: Optional[str] = None
    name: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return self.mode in ("open", "admin")

    def scope(self, requested: Optional[str]) -> Tuple[bool, Optional[str]]:
        """``(visible, product_filter)`` for a request naming ``requested``.

        A product key that asks for another product sees nothing rather than
        an error, so a listing never confirms that another tenant exists.
        """
        if self.is_admin:
            return True, requested
        if requested is not None and requested != self.product_slug:
            return False, None
        return True, self.product_slug


_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="missing or invalid Authorization",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_principal(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    settings: Settings = Depends(get_settings_dep),
) -> Principal:
    """Bearer-token auth. Uses HTTPBearer rather than a raw Header() so the
    OpenAPI schema gets a proper securitySchemes entry instead of a spurious
    per-operation `authorization` parameter and 422 response on every route.

    Open only while nothing is configured -- no admin key *and* no active read
    key. Creating a read key therefore closes an open API, which is the point:
    content must never be served by a deployment that meant to scope it.
    """
    token = credentials.credentials if credentials is not None else None
    if token and settings.api_key and secrets.compare_digest(token, settings.api_key):
        return Principal(mode="admin")
    if token:
        key = read_keys.lookup(settings.db_uri, token)
        if key is not None:
            return Principal(
                mode="product", product_slug=key.product_slug, name=key.name
            )
    if not settings.api_key and not read_keys.any_active(settings.db_uri):
        return Principal(mode="open")
    raise _UNAUTHORIZED


def require_admin(principal: Principal = Depends(get_principal)) -> Principal:
    """Routes over data that carries no product tag (registries, exports on
    disk): a product key must not see another tenant's corpora or models."""
    if not principal.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="this resource needs the admin key",
        )
    return principal


def require_api_key(principal: Principal = Depends(get_principal)) -> None:
    """Any authenticated caller. Kept for routers that scope by principal
    themselves; see `get_principal`."""
    return None
