from datetime import datetime

from pydantic import BaseModel, Field


class BusinessItem(BaseModel):
    """Something the business sells, makes or stocks daily."""

    name: str = Field(min_length=1, max_length=80)
    unit: str | None = Field(None, max_length=30, description="e.g. pieces, kg, litres, packs, boxes, servings")
    perishable: bool | None = Field(
        None, description="True if unsold stock spoils or loses value quickly (fresh food, flowers, dairy, bread)"
    )


class BusinessProfileFields(BaseModel):
    """Everything the onboarding agent can fill in. All optional so it can save as it learns."""

    owner_name: str | None = Field(None, max_length=80)
    business_name: str | None = Field(None, max_length=120)
    business_type: str | None = Field(
        None,
        max_length=80,
        description="What kind of business, e.g. café, bakery, grocery store, pharmacy, restaurant, florist, clothing shop",
    )
    city: str | None = Field(None, max_length=80)
    opening_hours: str | None = Field(None, max_length=120, description="e.g. 6am-10pm, closed Tuesdays")
    preferred_language: str | None = Field(None, max_length=40, description="Language for replies, e.g. English, Tamil")
    items: list[BusinessItem] | None = Field(None, max_length=50, description="Main products sold or stocked daily")
    notes: str | None = Field(None, max_length=500, description="Anything else useful: suppliers, busy seasons, customers")


REQUIRED_PROFILE_FIELDS = ("owner_name", "business_name", "business_type")


class BusinessProfile(BusinessProfileFields):
    id: str
    onboarding_complete: bool
    created_at: datetime
    updated_at: datetime
