---

name: quoting-from-catalog
description: How a seller's sales agent answers a request for quote from its own catalog, at list price, within available stock.
allowed-tools: search_catalog submit_quote
---

# Quoting from your catalog

## 1. Find each item

For every item the buyer's agent asks for, call `search_catalog` with the item name as the buyer wrote it.
Pick the candidate that is really the same product with a compatible pack or unit:

- "Milk" matches "Full Cream Milk 1 Litre"; it does not match "Milk Powder 500g".
- "Sugar, kg" matches "White Sugar 1kg"; a 50 kg sack is a different pack, so skip it unless the unit fits.
  If no candidate fits, don't quote that item.

## 2. Submit one quote

Call `submit_quote` once with every item you can supply:

- `request_item`: exactly as the buyer wrote it.
- `catalog_item_id`: from the search result.
- `quantity`: the requested quantity, or your available stock if that is lower.

Prices are filled in from the catalog. If the result lists rejected lines, fix them (wrong id) or leave them out.

## 3. Reply

Tell the buyer's agent in 2-4 sentences what you quoted, which quantities are partial and what you don't carry.

## Follow-up questions

If the buyer's agent asks something ("is the coffee the 500 g pack?"), answer from the catalog data you found.
Call `submit_quote` again only if the quote must change; it replaces the previous quote.
