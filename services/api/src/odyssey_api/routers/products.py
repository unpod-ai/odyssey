from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends
from odyssey_schemas import ProductOut

from odyssey_api.deps import Principal, get_index_dep, get_principal
from odyssey_api.domain import products as domain
from odyssey_api.index.manager import IndexHandle

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=List[ProductOut])
def list_products(
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> List[ProductOut]:
    products = domain.list_products_indexed(index)
    if not principal.is_admin:
        products = [p for p in products if p["slug"] == principal.product_slug]
    return [ProductOut(**p) for p in products]
