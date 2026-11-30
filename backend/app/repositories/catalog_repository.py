"""Seller catalog data access. Stock reservation is atomic (no overselling under concurrency)."""

from __future__ import annotations

from beanie import PydanticObjectId

from app.models.procurement import CatalogItemDocument as Item
from app.utils.time import utcnow


async def list_for_seller(seller_id: PydanticObjectId) -> list[Item]:
    return await Item.find(Item.seller_id == seller_id).sort(+Item.product).to_list()


async def replace_catalog(seller_id: PydanticObjectId, rows: list[dict]) -> tuple[int, int, int, list[str]]:
    """Upsert by product_key; remove products not in the new upload unless stock is reserved by orders.
    Returns (added, updated, removed, warnings)."""
    existing = {i.product_key: i for i in await list_for_seller(seller_id)}
    added = updated = removed = 0
    warnings: list[str] = []
    now = utcnow()
    for r in rows:
        cur = existing.pop(r["product_key"], None)
        if cur is None:
            await Item(seller_id=seller_id, updated_at=now, **r).insert()
            added += 1
        else:
            if r["stock"] < cur.reserved:
                warnings.append(f"{r['product']}: new stock {r['stock']:g} is below {cur.reserved:g} reserved by orders; kept at {cur.reserved:g}.")
                r = {**r, "stock": cur.reserved}
            await cur.set({**r, "updated_at": now})
            updated += 1
    for leftover in existing.values():
        if leftover.reserved > 0:
            warnings.append(f"{leftover.product}: not in the new file but has reserved orders - kept with no extra stock.")
            await leftover.set({Item.stock: leftover.reserved, Item.updated_at: now})
        else:
            await leftover.delete()
            removed += 1
    return added, updated, removed, warnings


async def seller_ids_with_stock(exclude: PydanticObjectId) -> list[PydanticObjectId]:
    coll = Item.get_pymongo_collection()
    ids = await coll.distinct(
        "seller_id", {"seller_id": {"$ne": exclude}, "$expr": {"$gt": [{"$subtract": ["$stock", "$reserved"]}, 0]}}
    )
    return [PydanticObjectId(i) for i in ids]


async def available_for_seller(seller_id: PydanticObjectId) -> list[Item]:
    items = await list_for_seller(seller_id)
    return [i for i in items if i.stock - i.reserved > 0]


async def get(item_id: str | PydanticObjectId) -> Item | None:
    return await Item.get(PydanticObjectId(item_id))


async def reserve(item_id: PydanticObjectId, qty: float) -> bool:
    """Atomically reserve `qty` if that much is still available."""
    res = await Item.get_pymongo_collection().update_one(
        {"_id": item_id, "$expr": {"$gte": [{"$subtract": ["$stock", "$reserved"]}, qty]}},
        {"$inc": {"reserved": qty}, "$set": {"updated_at": utcnow()}},
    )
    return res.modified_count == 1


async def release(item_id: PydanticObjectId, qty: float) -> None:
    await Item.get_pymongo_collection().update_one(
        {"_id": item_id}, {"$inc": {"reserved": -qty}, "$set": {"updated_at": utcnow()}}
    )


async def ship(item_id: PydanticObjectId, qty: float) -> None:
    """Shipped: the reserved units leave stock."""
    await Item.get_pymongo_collection().update_one(
        {"_id": item_id}, {"$inc": {"reserved": -qty, "stock": -qty}, "$set": {"updated_at": utcnow()}}
    )
