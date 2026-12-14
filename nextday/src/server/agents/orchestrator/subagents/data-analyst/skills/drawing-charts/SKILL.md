---

name: drawing-charts
description: House style for charts drawn with run_python (matplotlib), so every chart reads the same way.
allowed-tools: run_python
---

# Drawing charts

Draw ONE chart when the owner asks for a chart, graph, plot or visual, or when a trend or comparison is
clearly easier to see than to read. The style is preset; follow it.

- Pick the form by the job: a line for change over time; bars to compare products or weekdays (horizontal
  bars ranked largest first when names are long). Never pie or donut, never 3D, never two y-axes.
- One series: `color=BRAND`. Several series: the default colour cycle (max 4; fold the rest into "Other"),
  with the legend via `legend_top(ax)` (one row above the plot, never `ax.legend()` over the data).
- `fig, ax = plt.subplots()`; title via `ax.set_title("Sentence case title")` saying what and when; label the
  value axis with units. Date ticks are already concise: don't rotate or reformat them. Bars: `width=0.4`.
- Label only key values (the latest or the maximum).
- Aggregate first (weekly or monthly) when there are many points, and drop an incomplete first or last
  week or month, which would show a fake dip. Plot only what answers the question.
- Forecasts: actual history as a solid line, the forecast as a dashed line, the low-high range with
  `ax.fill_between(..., alpha=0.15)`.
- Don't call `plt.show()` or `savefig`: leave the figure open and the app shows it.
- In the report, say in 1-3 sentences what the chart shows.
