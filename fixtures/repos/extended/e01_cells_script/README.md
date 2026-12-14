# cells-script

A notebook exported to a plain Python script in jupytext percent format
(`# %%` cell markers): `notebooks/explore.py`. It defines `ask_model`, which calls
`litellm.completion`, and `plot_data`, which writes a CSV file for plotting.
All top-level execution is guarded by `if __name__ == "__main__":`.
`pkg/helpers.py` holds small pure helpers with no endpoints.

Synthetic repo drafted by Claude for Telltale's agent evals (E01); licence: same as Telltale.
