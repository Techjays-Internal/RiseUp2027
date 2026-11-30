"""Order data access (buyers see orders they placed; sellers see orders placed with them)."""

from __future__ import annotations

from beanie import PydanticObjectId
from beanie.operators import Set

from app.models.procurement import OrderDocument as Order
from app.utils.ids import parse_id
from app.utils.time import utcnow


async def create(doc: Order) -> Order:
    return await doc.insert()


async def get_for_user(user_id: PydanticObjectId, order_id: str) -> Order | None:
    oid = parse_id(order_id)
    if oid is None:
        return None
    return await Order.find_one(Order.id == oid, {"$or": [{"buyer_id": user_id}, {"seller_id": user_id}]})


async def for_buyer(buyer_id: PydanticObjectId, limit: int = 50) -> list[Order]:
    return await Order.find(Order.buyer_id == buyer_id).sort(-Order.created_at).limit(limit).to_list()


async def for_seller(seller_id: PydanticObjectId, limit: int = 50) -> list[Order]:
    return await Order.find(Order.seller_id == seller_id).sort(-Order.created_at).limit(limit).to_list()


async def by_ids(ids: list[PydanticObjectId]) -> list[Order]:
    return await Order.find({"_id": {"$in": ids}}).to_list() if ids else []


async def set_status(order: Order, status: str) -> None:
    await order.update(Set({Order.status: status, Order.updated_at: utcnow()}))
