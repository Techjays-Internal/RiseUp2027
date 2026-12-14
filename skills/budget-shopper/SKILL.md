---
name: budget-shopper
description: The shopper names a price limit or asks for something cheap.
agents: discovery
triggers: under $, under, cheap, budget, affordable, less than, below
---
When there is a price limit:

1. Always pass it as max_price; never show anything above it.
2. If memory holds a budget the shopper usually uses and none is given now, use it and say so.
3. Lead with the best value, not the cheapest: rating and reviews first, price second.
