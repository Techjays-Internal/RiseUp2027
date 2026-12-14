---

name: answering-sales-questions
description: How to answer questions about past sales and waste from the attached files with the fixed query tools.
allowed-tools: dataset_overview query_sales recent_trends waste_report run_python
---

# Answering sales questions

1. If you don't know the product names or the date range, call `dataset_overview` first.
2. Map the question to one `query_sales` call where possible:
    - "best sellers", "top products" → `group_by: "item"`, `metric: "sum"`.
    - "busiest day of the week" → `group_by: "weekday"`, `metric: "mean"`.
    - "how did X do this month vs last month" → `item: "X"`, `group_by: "month"`.
    - "average per day" → `metric: "mean"`.
    - waste, unsold, leftovers, returns → `field: "wasted"`.
3. Resolve relative dates ("last week", "this month") from today's date. If the file ends before today,
   use the latest full period in the file and name the exact dates.
4. For last 7 days vs the 7 before, use `recent_trends`. For waste rates, use `waste_report`.
5. Use `run_python` only for what the fixed tools can't express: comparing files, rolling averages, growth
   rates, share of total, correlations. Keep the code short and vectorised; aggregate first; print a small
   table or set `result`. On an error, fix the code and retry at most twice.
6. Quote every number exactly as a tool returned it, with units.
