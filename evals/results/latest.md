# Eval results (2026-12-04 20:24)

**15/15 cases passed** (100%) · 17 turns · avg 12.5 s/turn (p95 14.5 s) · 163,509 tokens · 52 LLM calls

| Case | Result | Turns: intent → tools | Latency | Tokens | Failed checks |
|---|---|---|---|---|---|
| `gift-under-budget` | PASS | discovery → search_products | 12.2 s | 10,022 |  |
| `vague-book` | PASS | discovery → search_products | 11.9 s | 10,020 |  |
| `phone-case-budget` | PASS | discovery → search_products | 13.8 s | 10,181 |  |
| `compare-first-two` | PASS | discovery → search_products<br>discovery → compare_products | 25.3 s | 23,654 |  |
| `add-first-to-cart` | PASS | discovery → search_products<br>orders → add_to_cart | 25.7 s | 20,505 |  |
| `view-cart-no-checkout` | PASS | orders → view_cart | 13.1 s | 8,104 |  |
| `cart-total-no-checkout` | PASS | orders → view_cart | 12.2 s | 8,388 |  |
| `place-order` | PASS | orders → checkout | 11.6 s | 8,292 |  |
| `list-orders` | PASS | orders → list_orders | 12.0 s | 9,765 |  |
| `track-order` | PASS | orders → get_order_status | 12.4 s | 8,324 |  |
| `unknown-order` | PASS | orders → get_order_status, list_orders | 14.3 s | 13,352 |  |
| `return-oldest` | PASS | support → list_orders, check_return_eligibility | 14.5 s | 14,850 |  |
| `return-not-delivered` | PASS | support → check_return_eligibility | 12.5 s | 7,487 |  |
| `shipping-policy` | PASS | support → get_store_policy | 12.4 s | 7,433 |  |
| `greeting` | PASS | general → — | 7.9 s | 3,132 |  |
