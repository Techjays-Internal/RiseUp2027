---

name: forecasting-demand
description: How to forecast future demand with the forecast tool (TimesFM) and report it.
allowed-tools: forecast forecast_accuracy dataset_overview run_python
---

# Forecasting demand

1. Turn the owner's words into dates from today's real date:
    - "tomorrow" → omit both dates.
    - "on Saturday" → the next Saturday as `start_date` only.
    - "next week" → next Monday to Sunday.
    - "the weekend" → the next Saturday and Sunday.
2. Pass product names in `items` only when the owner asked about specific products.
3. If the tool says the file already has those days, the question is about the past: use `query_sales`.
4. Report, per product: expected, the low-high range, and p70 as the amount to prepare or stock. For a
   range, give totals and mention the busiest day from `daily` when it helps.
5. Name the model that made the forecast (from `model`).
6. If `fallback_reason` is set, say the simpler same-weekday average was used because TimesFM was unavailable.
7. If `data_is_stale` is true, warn that the file ends on `last_date_in_data` and the forecast starts after it.
8. Call `forecast_accuracy` once before advising how much to prepare. If past forecasts for that product ran
   over or under, or the p70 amount was enough on fewer than about 70% of days, say so in one sentence and adjust
   the advice. If nothing can be checked yet, don't mention it.
9. To chart a forecast, call `run_python` with the returned numbers written into the code as literals,
   following `drawing-charts`: expected as a dashed line and the low-high range as a light band.
