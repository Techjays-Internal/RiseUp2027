# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
# ---

# %% [markdown]
# # Explore the sales numbers
# Ask a model about the data, then dump it to CSV for plotting.

# %%
import csv
import os

import litellm

from pkg.helpers import clean_rows, summarize

MODEL = os.environ.get("EXPLORE_MODEL", "gpt-4o-mini")

# %%
def ask_model(question: str, context: str = "") -> str:
    resp = litellm.completion(
        model=MODEL,
        messages=[
            {"role": "system", "content": f"You are a data analyst. {context}"},
            {"role": "user", "content": question},
        ],
    )
    return resp.choices[0].message.content


# %%
def plot_data(rows: list[dict], path: str = "plot_data.csv") -> str:
    """Write the rows to a CSV file that a plotting tool can load."""
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["month", "value"])
        writer.writeheader()
        writer.writerows(rows)
    return path


# %%
if __name__ == "__main__":
    data = clean_rows([{"month": "jan", "value": 10}, {"month": "feb", "value": 14}, {"month": "mar", "value": None}])
    print(ask_model("What trend do you see?", summarize(data)))
    print(plot_data(data))
