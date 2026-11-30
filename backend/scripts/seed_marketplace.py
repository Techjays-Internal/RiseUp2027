"""Seed demo seller accounts with catalogs (synthetic data) so procurement has shops to ask.

Creates (or updates) three sellers, each with a finished business profile and the catalog
from sample_data/marketplace/seller_*.csv. Password for all: demo1234

    uv run python scripts/seed_marketplace.py
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.core.security import hash_password
from app.db import mongo
from app.repositories import business_profile_repository, catalog_repository, user_repository
from app.utils import marketplace_parse

DATA = Path(__file__).resolve().parents[2] / "sample_data" / "marketplace"
PASSWORD = "demo1234"

SELLERS = [
    ("freshmart@example.com", "Fresh Mart", "Grocery store", "seller_fresh_mart.csv"),
    ("citywholesale@example.com", "City Wholesale", "Wholesale distributor", "seller_city_wholesale.csv"),
    ("dailyneeds@example.com", "Daily Needs Store", "Convenience store", "seller_daily_needs.csv"),
]


async def main() -> None:
    if not await mongo.init_db():
        raise SystemExit("MongoDB is not reachable - start it with: docker compose up -d mongodb")
    for email, name, kind, filename in SELLERS:
        user = await user_repository.get_by_email(email) or await user_repository.create(email, hash_password(PASSWORD))
        await business_profile_repository.upsert_fields(
            user.id,
            {"owner_name": name.split()[0], "business_name": name, "business_type": kind, "city": "Chennai", "onboarding_complete": True},
        )
        path = DATA / filename
        rows, warnings = marketplace_parse.parse_catalog(path.name, path.read_bytes())
        added, updated, removed, more = await catalog_repository.replace_catalog(user.id, rows)
        print(f"{name:<20} {email:<28} catalog: +{added} ~{updated} -{removed}" + (f"  warnings: {warnings + more}" if warnings or more else ""))
    print(f"\nSeller logins use password '{PASSWORD}'. Buyer test list: sample_data/marketplace/purchase_list_cafe.csv")
    await mongo.close_db()


if __name__ == "__main__":
    asyncio.run(main())
