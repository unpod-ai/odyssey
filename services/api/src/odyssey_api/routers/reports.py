from __future__ import annotations

from typing import Any, List

from fastapi import APIRouter, Depends
from odyssey_schemas import OverviewOut, TokenReportOut, TrainabilityReportOut

from odyssey_api.deps import Principal, get_index_dep, get_principal
from odyssey_api.domain import journeys as journeys_domain
from odyssey_api.domain import reports as domain
from odyssey_api.index.manager import IndexHandle
from odyssey_api.routers.journeys import journey_filter, scoped

router = APIRouter(prefix="/reports", tags=["reports"])


def _rows(
    flt: journeys_domain.JourneyFilter,
    index: IndexHandle,
    principal: Principal,
) -> List[Any]:
    """The journeys a report covers: the same filter as the journey list, so
    clicking through from a number lands on exactly the journeys it counts."""
    effective = scoped(flt, principal)
    if effective is None:
        return []
    return journeys_domain.query_journeys(index, effective)


@router.get("/overview", response_model=OverviewOut)
def overview(
    flt: journeys_domain.JourneyFilter = Depends(journey_filter),
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> OverviewOut:
    """Headline corpus KPIs. Each value carries its own definition from
    `odyssey_schemas.metrics` and a completeness state."""
    return domain.overview(_rows(flt, index, principal))


@router.get("/trainability", response_model=TrainabilityReportOut)
def trainability(
    flt: journeys_domain.JourneyFilter = Depends(journey_filter),
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> TrainabilityReportOut:
    """Where captured turns go: the funnel to an exportable example, and the
    rule that kept each lost turn out."""
    return domain.trainability(_rows(flt, index, principal))


@router.get("/tokens", response_model=TokenReportOut)
def tokens(
    flt: journeys_domain.JourneyFilter = Depends(journey_filter),
    index: IndexHandle = Depends(get_index_dep),
    principal: Principal = Depends(get_principal),
) -> TokenReportOut:
    """Captured vs trainable tokens, by day, model and product."""
    return domain.tokens(_rows(flt, index, principal))
