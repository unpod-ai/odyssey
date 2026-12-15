from __future__ import annotations

from fastapi import APIRouter, Depends
from odyssey_schemas import WhoAmIOut

from odyssey_api.deps import Principal, get_principal

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/whoami", response_model=WhoAmIOut)
def whoami(principal: Principal = Depends(get_principal)) -> WhoAmIOut:
    """Who the presented key is -- what the web UI checks a key against at
    login, and how it knows to warn that the API is running open."""
    return WhoAmIOut(
        mode=principal.mode, product_slug=principal.product_slug, name=principal.name
    )
