"""Build a small demo catalog from Amazon Reviews 2023 product metadata.

Source: McAuley-Lab/Amazon-Reviews-2023 on Hugging Face (raw/meta_categories/*.jsonl).
Only the first few MB of each category file are needed. Example:

    curl -L -r 0-24000000 -o raw/Video_Games.part \
      https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/meta_categories/meta_Video_Games.jsonl

    uv run python scripts/build_catalog.py raw/   # writes data/products.json
"""

import json
import sys
from pathlib import Path

# file stem -> category name shown in the store
CATEGORIES = {
    "Video_Games": "Gaming",
    "Electronics": "Electronics",
    "Cell_Phones_and_Accessories": "Phones & Accessories",
    "Sports_and_Outdoors": "Sports & Outdoors",
    "Home_and_Kitchen": "Home & Kitchen",
    "Amazon_Fashion": "Fashion",
    "Beauty_and_Personal_Care": "Beauty",
    "Toys_and_Games": "Toys",
    "Books": "Books",
    "Office_Products": "Office",
    "Appliances": "Appliances",
    "Arts_Crafts_and_Sewing": "Arts & Crafts",
    "Automotive": "Automotive",
    "Baby_Products": "Baby",
    "Grocery_and_Gourmet_Food": "Grocery",
    "Health_and_Household": "Health & Household",
    "Musical_Instruments": "Musical Instruments",
    "Pet_Supplies": "Pet Supplies",
    "Patio_Lawn_and_Garden": "Garden & Outdoor",
    "Tools_and_Home_Improvement": "Tools & Home Improvement",
}
PER_CATEGORY = 100
MIN_RATINGS = 10


def good(item: dict) -> bool:
    price = item.get("price")
    return (
        isinstance(price, (int, float))
        and 3 <= price <= 500
        and (item.get("rating_number") or 0) >= MIN_RATINGS
        and len(item.get("features") or []) >= 2
        and any(img.get("large") for img in item.get("images") or [])
        and 10 <= len(item.get("title") or "") <= 140
    )


def convert(item: dict, category: str) -> dict:
    image = next(img["large"] for img in item["images"] if img.get("large"))
    return {
        "id": item["parent_asin"],
        "title": item["title"].strip(),
        "category": category,
        "brand": item.get("store") or "",
        "price": round(float(item["price"]), 2),
        "rating": item.get("average_rating"),
        "rating_count": item.get("rating_number"),
        "features": [f.strip()[:200] for f in item["features"][:4]],
        "description": " ".join(item.get("description") or [])[:300].strip(),
        "image": image,
        "stock": 0,  # filled below
    }


def main(raw_dir: str) -> None:
    products, seen = [], set()
    for stem, category in CATEGORIES.items():
        picked, titles = [], set()
        for line in (Path(raw_dir) / f"{stem}.part").read_text(errors="ignore").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue  # last line of a partial download
            key = (item.get("title") or "")[:40].lower()
            if good(item) and key not in titles and item["parent_asin"] not in seen:
                titles.add(key)
                seen.add(item["parent_asin"])
                picked.append(convert(item, category))
            if len(picked) == PER_CATEGORY:
                break
        if len(picked) < PER_CATEGORY:
            print(f"warning: only {len(picked)} products for {category}")
        products.extend(picked)
    for i, p in enumerate(products):
        p["stock"] = 0 if i % 11 == 5 else 3 + (i * 7) % 40  # a few out-of-stock items
    out = Path(__file__).resolve().parent.parent / "data" / "products.json"
    out.write_text(json.dumps(products, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote {len(products)} products to {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "raw")
