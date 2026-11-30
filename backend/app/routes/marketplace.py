"""Marketplace routes.

Buyer:  /procurement/lists, /procurement/runs (+ live SSE), /procurement/orders
Seller: /seller/catalog, /seller/orders (+ actions), /seller/threads
Both:   /threads/{id} (+ live SSE) - a negotiation is visible to its buyer and its seller
"""

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status

from app.controllers import marketplace_controller as ctl
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.procurement import (
    CatalogSummary,
    CatalogUploadResult,
    NegotiationThread,
    Order,
    OrderAction,
    ProcurementRun,
    ProcurementRunListItem,
    PurchaseList,
    StartRun,
)

router = APIRouter(tags=["marketplace"])

# ---- seller -------------------------------------------------------------------------------------


@router.get("/seller/catalog", response_model=CatalogSummary)
async def get_catalog(user: UserDocument = Depends(current_user)) -> CatalogSummary:
    return await ctl.catalog(user)


@router.post("/seller/catalog", response_model=CatalogUploadResult)
async def upload_catalog(
    file: UploadFile = File(..., description="CSV/XLSX: product, unit, price, stock"),
    user: UserDocument = Depends(current_user),
) -> CatalogUploadResult:
    """Replace your catalog (products not in the file are removed unless orders reserve them)."""
    return await ctl.upload_catalog(user, file)


@router.get("/seller/orders", response_model=list[Order])
async def seller_orders(user: UserDocument = Depends(current_user)) -> list[Order]:
    return await ctl.seller_orders(user)


@router.post("/seller/orders/{order_id}/action", response_model=Order)
async def order_action(order_id: str, payload: OrderAction, user: UserDocument = Depends(current_user)) -> Order:
    """confirm (placed -> confirmed), ship (confirmed -> shipped, stock leaves), reject (releases stock)."""
    return await ctl.order_action(user, order_id, payload.action)


@router.get("/seller/threads", response_model=list[NegotiationThread])
async def seller_threads(user: UserDocument = Depends(current_user)) -> list[NegotiationThread]:
    """Conversations where buyers' agents asked your agent for quotes."""
    return await ctl.seller_threads(user)


# ---- buyer ---------------------------------------------------------------------------------------


@router.post("/procurement/lists", response_model=PurchaseList, status_code=status.HTTP_201_CREATED)
async def upload_list(
    file: UploadFile = File(..., description="CSV/XLSX: item, quantity, unit"),
    user: UserDocument = Depends(current_user),
) -> PurchaseList:
    return await ctl.upload_list(user, file)


@router.get("/procurement/lists", response_model=list[PurchaseList])
async def lists(user: UserDocument = Depends(current_user)) -> list[PurchaseList]:
    return await ctl.lists(user)


@router.post("/procurement/runs", response_model=ProcurementRun, status_code=status.HTTP_202_ACCEPTED)
async def start_run(payload: StartRun, user: UserDocument = Depends(current_user)) -> ProcurementRun:
    """Start the procurement agent swarm for a purchase list. Watch it on /procurement/runs/{id}/events."""
    return await ctl.start_run(user, payload)


@router.get("/procurement/runs", response_model=list[ProcurementRunListItem])
async def runs(user: UserDocument = Depends(current_user)) -> list[ProcurementRunListItem]:
    return await ctl.runs(user)


@router.get("/procurement/runs/{run_id}", response_model=ProcurementRun)
async def run(run_id: str, user: UserDocument = Depends(current_user)) -> ProcurementRun:
    return await ctl.run(user, run_id)


@router.get("/procurement/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, after: int = Query(0, ge=0), user: UserDocument = Depends(current_user)):
    """Server-Sent Events: every step of the run, live (replays earlier events first)."""
    return await ctl.run_events(user, run_id, request, after)


@router.get("/procurement/orders", response_model=list[Order])
async def buyer_orders(user: UserDocument = Depends(current_user)) -> list[Order]:
    return await ctl.buyer_orders(user)


# ---- shared: negotiation threads -------------------------------------------------------------------


@router.get("/threads/{thread_id}", response_model=NegotiationThread)
async def get_thread(thread_id: str, user: UserDocument = Depends(current_user)) -> NegotiationThread:
    return await ctl.thread(user, thread_id)


@router.get("/threads/{thread_id}/events")
async def thread_events(thread_id: str, request: Request, after: int = Query(0, ge=0), user: UserDocument = Depends(current_user)):
    """Live events for one negotiation (a seller only receives their own thread's events)."""
    return await ctl.thread_events(user, thread_id, request, after)
