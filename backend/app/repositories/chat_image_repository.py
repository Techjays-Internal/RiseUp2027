"""Data access for chat chart images. Scoped to the owner."""

from __future__ import annotations

import base64

from beanie import PydanticObjectId

from app.models.chat_image import ChatImageDocument as Image
from app.utils.ids import parse_id


async def save_many(user_id: PydanticObjectId, session_id: PydanticObjectId, images_b64: list[str]) -> list[str]:
    ids = []
    for b64 in images_b64:
        doc = await Image(user_id=user_id, session_id=session_id, png=base64.b64decode(b64)).insert()
        ids.append(str(doc.id))
    return ids


async def get(user_id: PydanticObjectId, image_id: str) -> Image | None:
    oid = parse_id(image_id)
    if oid is None:
        return None
    return await Image.find_one(Image.id == oid, Image.user_id == user_id)


async def delete_for_session(session_id: PydanticObjectId) -> None:
    await Image.find(Image.session_id == session_id).delete()
