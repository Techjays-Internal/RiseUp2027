from fastapi import Request, UploadFile
from fastapi.responses import StreamingResponse

from app.models.user import UserDocument
from app.schemas.procurement import (
    CatalogSummary,
    CatalogUploadResult,
    NegotiationThread,
    Order,
    ProcurementRun,
    ProcurementRunListItem,
    PurchaseList,
    StartRun,
)
from app.services import marketplace_service as svc

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}


def _after(request: Request, after: int) -> int:
    """Resume point: the browser's Last-Event-ID on reconnect, else ?after=."""
    header = request.headers.get("last-event-id")
    return int(header) if header and header.isdigit() else after


async def catalog(user: UserDocument) -> CatalogSummary:
    return await svc.get_catalog(user.id)


async def upload_catalog(user: UserDocument, file: UploadFile) -> CatalogUploadResult:
    return await svc.upload_catalog(user.id, file.filename or "catalog", await file.read())


async def upload_list(user: UserDocument, file: UploadFile) -> PurchaseList:
    return await svc.upload_purchase_list(user.id, file.filename or "list", await file.read())


async def lists(user: UserDocument) -> list[PurchaseList]:
    return await svc.list_purchase_lists(user.id)


async def start_run(user: UserDocument, payload: StartRun) -> ProcurementRun:
    return await svc.start_run(user.id, payload.list_id, payload.chat_session_id)


async def runs(user: UserDocument) -> list[ProcurementRunListItem]:
    return await svc.list_runs(user.id)


async def run(user: UserDocument, run_id: str) -> ProcurementRun:
    return await svc.get_run(user.id, run_id)


async def run_events(user: UserDocument, run_id: str, request: Request, after: int) -> StreamingResponse:
    gen = await svc.run_events(user.id, run_id, _after(request, after))
    return StreamingResponse(gen, media_type="text/event-stream", headers=SSE_HEADERS)


async def thread(user: UserDocument, thread_id: str) -> NegotiationThread:
    return await svc.get_thread(user.id, thread_id)


async def thread_events(user: UserDocument, thread_id: str, request: Request, after: int) -> StreamingResponse:
    gen = await svc.thread_events(user.id, thread_id, _after(request, after))
    return StreamingResponse(gen, media_type="text/event-stream", headers=SSE_HEADERS)


async def seller_threads(user: UserDocument) -> list[NegotiationThread]:
    return await svc.seller_threads(user.id)


async def buyer_orders(user: UserDocument) -> list[Order]:
    return await svc.buyer_orders(user.id)


async def seller_orders(user: UserDocument) -> list[Order]:
    return await svc.seller_orders(user.id)


async def order_action(user: UserDocument, order_id: str, action: str) -> Order:
    return await svc.order_action(user.id, order_id, action)
