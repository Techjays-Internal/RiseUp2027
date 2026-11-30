"""Marketplace services: seller catalogs, purchase lists, procurement runs (background), orders."""

from __future__ import annotations

import asyncio
import contextvars
import logging

from beanie import PydanticObjectId

from app.agents.procurement import graph as procurement_graph
from app.core.config import settings
from app.core.exceptions import InvalidInputError, NotFoundError
from app.models.procurement import (
    CatalogItemDocument,
    NegotiationThreadDocument,
    OrderDocument,
    ProcurementRunDocument,
    PurchaseListDocument,
)
from app.repositories import catalog_repository, order_repository
from app.repositories import procurement_repository as repo
from app.schemas.procurement import (
    CatalogItem,
    CatalogSummary,
    CatalogUploadResult,
    NegotiationThread,
    Order,
    ProcurementRun,
    ProcurementRunListItem,
    PurchaseList,
    RunThreadSummary,
)
from app.services import procurement_events as events
from app.utils import marketplace_parse
from app.utils.ids import parse_id
from app.utils.time import utcnow

log = logging.getLogger(__name__)

ALLOWED = (".csv", ".xlsx", ".xlsm", ".xls")
_tasks: set[asyncio.Task] = set()
_run_slots = asyncio.Semaphore(2)


def _check_file(filename: str, content: bytes) -> None:
    if not filename.lower().endswith(ALLOWED):
        raise InvalidInputError("Upload a .csv or .xlsx file.")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise InvalidInputError(f"File is larger than {settings.max_upload_mb} MB.")


# ---- schema mappers -----------------------------------------------------------------------------


def _catalog_item(i: CatalogItemDocument) -> CatalogItem:
    return CatalogItem(
        id=str(i.id), product=i.product, unit=i.unit, price=i.price, stock=i.stock,
        reserved=i.reserved, available=round(i.stock - i.reserved, 3), updated_at=i.updated_at,
    )  # fmt: skip


def _plist(d: PurchaseListDocument) -> PurchaseList:
    return PurchaseList(id=str(d.id), filename=d.filename, lines=d.lines, warnings=d.warnings, created_at=d.created_at)


def _order(o: OrderDocument, viewer: PydanticObjectId) -> Order:
    return Order(
        id=str(o.id), run_id=str(o.run_id) if o.run_id else None, buyer_name=o.buyer_name, seller_name=o.seller_name,
        lines=o.lines, total=o.total, status=o.status, created_at=o.created_at, updated_at=o.updated_at,
        viewer_role="seller" if o.seller_id == viewer else "buyer",
    )  # fmt: skip


def _thread(t: NegotiationThreadDocument, viewer: PydanticObjectId) -> NegotiationThread:
    return NegotiationThread(
        id=str(t.id), run_id=str(t.run_id), buyer_name=t.buyer_name, seller_name=t.seller_name, status=t.status,
        messages=t.messages, quote=t.quote, created_at=t.created_at, updated_at=t.updated_at,
        viewer_role="seller" if t.seller_id == viewer else "buyer",
    )  # fmt: skip


# ---- seller catalog -------------------------------------------------------------------------------


async def get_catalog(user_id: PydanticObjectId) -> CatalogSummary:
    items = await catalog_repository.list_for_seller(user_id)
    return CatalogSummary(
        seller_name=await procurement_graph.display_name(user_id),
        item_count=len(items),
        items=[_catalog_item(i) for i in items],
        updated_at=max((i.updated_at for i in items), default=None),
    )


async def upload_catalog(user_id: PydanticObjectId, filename: str, content: bytes) -> CatalogUploadResult:
    _check_file(filename, content)
    rows, warnings = await asyncio.to_thread(marketplace_parse.parse_catalog, filename, content)
    added, updated, removed, more = await catalog_repository.replace_catalog(user_id, rows)
    return CatalogUploadResult(
        added=added, updated=updated, removed=removed, warnings=warnings + more, catalog=await get_catalog(user_id)
    )


# ---- purchase lists ---------------------------------------------------------------------------------


async def upload_purchase_list(user_id: PydanticObjectId, filename: str, content: bytes) -> PurchaseList:
    _check_file(filename, content)
    lines, warnings = await asyncio.to_thread(marketplace_parse.parse_purchase_list, filename, content)
    doc = await repo.create_list(PurchaseListDocument(user_id=user_id, filename=filename, lines=lines, warnings=warnings))
    return _plist(doc)


async def list_purchase_lists(user_id: PydanticObjectId) -> list[PurchaseList]:
    return [_plist(d) for d in await repo.lists_for_user(user_id)]


async def get_purchase_lists(user_id: PydanticObjectId, ids: list[PydanticObjectId]) -> list[PurchaseList]:
    out = []
    for i in ids:
        d = await repo.get_list(user_id, str(i))
        if d:
            out.append(_plist(d))
    return out


# ---- runs -------------------------------------------------------------------------------------------


async def start_run(user_id: PydanticObjectId, list_id: str, chat_session_id: str | None = None) -> ProcurementRun:
    plist = await repo.get_list(user_id, list_id)
    if plist is None:
        raise NotFoundError("Purchase list not found.")
    run = await repo.create_run(
        ProcurementRunDocument(
            buyer_id=user_id,
            list_id=plist.id,
            list_filename=plist.filename,
            lines=plist.lines,
            chat_session_id=parse_id(chat_session_id) if chat_session_id else None,
        )
    )
    await events.publish(run.id, "run_started", {"items": len(plist.lines), "list": plist.filename})
    # Fresh context: when started from a chat agent's tool, the run must NOT inherit that agent's
    # LangGraph config (checkpointer, thread) through contextvars - it's an independent graph.
    task = asyncio.create_task(_execute(run.id), name=f"procurement-{run.id}", context=contextvars.Context())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return await get_run(user_id, str(run.id))


async def _execute(run_id: PydanticObjectId) -> None:
    async with _run_slots:
        run = await repo.get_run(run_id)
        try:
            buyer_name = await procurement_graph.display_name(run.buyer_id)
            state = await procurement_graph.GRAPH.ainvoke(
                {
                    "run_id": run.id, "buyer_id": run.buyer_id, "buyer_name": buyer_name, "lines": run.lines,
                    "sellers": [], "quotes": [], "decision": None, "order_ids": [],
                },
                config={"recursion_limit": 50},
            )  # fmt: skip
            decision = state["decision"]
            await repo.update_run(
                run.id,
                {
                    "status": "completed",
                    "decision": decision.model_dump(mode="json") if decision else None,
                    "order_ids": state["order_ids"],
                    "finished_at": utcnow(),
                },
            )
            await events.publish(
                run.id, "run_completed",
                {"total": decision.total if decision else 0, "savings": decision.savings if decision else None, "orders": len(state["order_ids"])},
            )  # fmt: skip
        except Exception as exc:
            log.exception("Procurement run %s failed", run_id)
            await repo.update_run(run_id, {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:500], "finished_at": utcnow()})
            await events.publish(run_id, "run_failed", {"error": str(exc)[:300]})


async def recover_interrupted() -> None:
    n = await repo.fail_running("Interrupted: the server restarted during this run.")
    if n:
        log.warning("Marked %d interrupted procurement run(s) as failed", n)


async def get_run(user_id: PydanticObjectId, run_id: str) -> ProcurementRun:
    run = await repo.get_run_for_buyer(user_id, run_id)
    if run is None:
        raise NotFoundError("Procurement run not found.")
    threads = await repo.threads_for_run(run.id)
    orders = await order_repository.by_ids(run.order_ids)
    return ProcurementRun(
        id=str(run.id), status=run.status, list_id=str(run.list_id), list_filename=run.list_filename, lines=run.lines,
        seller_count=len(run.seller_ids),
        threads=[
            RunThreadSummary(id=str(t.id), seller_name=t.seller_name, status=t.status, quoted_items=len(t.quote), message_count=len(t.messages))
            for t in threads
        ],
        decision=run.decision, orders=[_order(o, user_id) for o in orders], error=run.error,
        created_at=run.created_at, finished_at=run.finished_at,
    )  # fmt: skip


async def list_runs(user_id: PydanticObjectId) -> list[ProcurementRunListItem]:
    return [
        ProcurementRunListItem(
            id=str(r.id), status=r.status, list_filename=r.list_filename, item_count=len(r.lines),
            total=r.decision.total if r.decision else None, savings=r.decision.savings if r.decision else None,
            created_at=r.created_at,
        )  # fmt: skip
        for r in await repo.runs_for_buyer(user_id)
    ]


async def run_events(user_id: PydanticObjectId, run_id: str, after: int):
    run = await repo.get_run_for_buyer(user_id, run_id)
    if run is None:
        raise NotFoundError("Procurement run not found.")
    return events.stream(run.id, after=after, is_finished=run.status != "running")


# ---- threads (buyer or seller view) --------------------------------------------------------------------


async def _thread_for(user_id: PydanticObjectId, thread_id: str) -> NegotiationThreadDocument:
    t = await repo.get_thread(thread_id)
    if t is None or user_id not in (t.buyer_id, t.seller_id):
        raise NotFoundError("Conversation not found.")
    return t


async def get_thread(user_id: PydanticObjectId, thread_id: str) -> NegotiationThread:
    return _thread(await _thread_for(user_id, thread_id), user_id)


async def seller_threads(user_id: PydanticObjectId) -> list[NegotiationThread]:
    return [_thread(t, user_id) for t in await repo.threads_for_seller(user_id)]


async def thread_events(user_id: PydanticObjectId, thread_id: str, after: int):
    t = await _thread_for(user_id, thread_id)
    run = await repo.get_run(t.run_id)
    is_seller = t.seller_id == user_id
    return events.stream(
        t.run_id, after=after, thread_ids=[t.id] if is_seller else None, is_finished=run.status != "running"
    )


# ---- orders ---------------------------------------------------------------------------------------------

TRANSITIONS = {"confirm": ("placed", "confirmed"), "ship": ("confirmed", "shipped"), "reject": (None, "rejected")}


async def buyer_orders(user_id: PydanticObjectId) -> list[Order]:
    return [_order(o, user_id) for o in await order_repository.for_buyer(user_id)]


async def seller_orders(user_id: PydanticObjectId) -> list[Order]:
    return [_order(o, user_id) for o in await order_repository.for_seller(user_id)]


async def order_action(user_id: PydanticObjectId, order_id: str, action: str) -> Order:
    order = await order_repository.get_for_user(user_id, order_id)
    if order is None or order.seller_id != user_id:
        raise NotFoundError("Order not found.")
    required, new_status = TRANSITIONS[action]
    if action == "reject":
        if order.status not in ("placed", "confirmed"):
            raise InvalidInputError(f"An order that is {order.status} can't be rejected.")
        for line in order.lines:  # give the reserved stock back
            await catalog_repository.release(PydanticObjectId(line.catalog_item_id), line.quantity)
    elif order.status != required:
        raise InvalidInputError(f"Only {required} orders can be marked {new_status}.")
    elif action == "ship":
        for line in order.lines:
            await catalog_repository.ship(PydanticObjectId(line.catalog_item_id), line.quantity)
    await order_repository.set_status(order, new_status)
    if order.run_id:
        await events.publish(order.run_id, "order_status", {"order_id": str(order.id), "seller": order.seller_name, "status": new_status})
    order.status = new_status
    order.updated_at = utcnow()
    return _order(order, user_id)
