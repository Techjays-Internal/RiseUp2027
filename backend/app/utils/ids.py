from beanie import PydanticObjectId
from bson import ObjectId


def parse_id(value: str) -> PydanticObjectId | None:
    """Parse a string id; None if it isn't a valid ObjectId."""
    return PydanticObjectId(value) if ObjectId.is_valid(value) else None
