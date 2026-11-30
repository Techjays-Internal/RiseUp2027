"""Runs one piece of analysis code against a dataset, inside a throwaway container.

stdin  (JSON): {"code": "...", "files": {"<file name>": "date,item,quantity,...", ...}}
               The code sees `dfs` (name -> DataFrame) and `df` (the first file).
stdout       : anything the code prints is captured; the final line after
               MARKER is the JSON result {"ok", "stdout", "result", "error", "images", "frame_csv"}.
               Any matplotlib figures left open are returned as base64 PNGs in "images".

Isolation comes from the container (no network, read-only FS, non-root, resource
limits) - this script only shapes input and output.
"""

import base64
import contextlib
import io
import json
import sys
import traceback

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from cycler import cycler  # noqa: E402

MARKER = "\n__SANDBOX_RESULT__\n"
MAX_STDOUT = 6000
MAX_RESULT = 6000
MAX_ROWS = 60

MAX_IMAGES = 4
MAX_IMAGE_BYTES = 2_000_000

# House chart style (matches the app). Categorical palette validated for colour-vision
# deficiency and contrast; BRAND is for single-series charts.
BRAND = "#059669"
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
plt.rcParams.update(
    {
        "figure.figsize": (8, 4.5),
        "figure.dpi": 100,
        "savefig.dpi": 160,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.2,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.prop_cycle": cycler(color=PALETTE),
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.edgecolor": "#c3c2b7",
        "axes.linewidth": 0.8,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "grid.color": "#ececea",
        "grid.linewidth": 0.8,
        "axes.titlesize": 12,
        "axes.titleweight": 600,
        "axes.titlelocation": "left",
        "axes.titlepad": 12,
        "axes.labelsize": 9.5,
        "axes.labelcolor": "#52514e",
        "text.color": "#18181b",
        "font.size": 9.5,
        "xtick.color": "#898781",
        "ytick.color": "#898781",
        "xtick.major.size": 0,
        "ytick.major.size": 0,
        "lines.linewidth": 2,
        "lines.solid_capstyle": "round",
        "lines.solid_joinstyle": "round",
        "lines.markersize": 5,
        "patch.linewidth": 0,
        "legend.frameon": False,
        "legend.fontsize": 9,
        "date.converter": "concise",  # short, readable date ticks without rotation
    }
)


def legend_top(ax, ncols=None):
    """Legend in one row above the plot area (never covering data)."""
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        ax._legend_top = True  # capture_figures() makes room for it under the title
        ax.legend(
            handles, labels, loc="lower left", bbox_to_anchor=(0, 1.0), ncols=ncols or min(len(labels), 4),
            handlelength=1.4, columnspacing=1.6, borderaxespad=0.3,
        )


def _thousands(fig):
    """Comma thousands separators on default numeric axes (leaves custom formatters alone)."""
    for ax in fig.axes:
        for axis in (ax.yaxis, ax.xaxis):
            if type(axis.get_major_formatter()).__name__ == "ScalarFormatter":
                axis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}" if abs(v) >= 1000 or float(v).is_integer() else f"{v:,.2g}"))


def capture_figures() -> list[str]:
    images = []
    for num in plt.get_fignums()[:MAX_IMAGES]:
        buf = io.BytesIO()
        fig = plt.figure(num)
        _thousands(fig)
        for ax in fig.axes:  # a top legend sits between the title and the plot: lift the title above it
            title = ax.get_title(loc="left")
            if getattr(ax, "_legend_top", False) and title:
                ax.set_title(title, loc="left", pad=30)
        fig.savefig(buf, format="png")
        if buf.tell() <= MAX_IMAGE_BYTES:
            images.append(base64.b64encode(buf.getvalue()).decode())
    plt.close("all")
    return images


pd.set_option("display.width", 160)
pd.set_option("display.max_columns", 20)
pd.set_option("display.max_rows", MAX_ROWS)


def render(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, pd.DataFrame):
        extra = f"\n... {len(value) - MAX_ROWS} more rows" if len(value) > MAX_ROWS else ""
        return value.head(MAX_ROWS).to_string() + extra
    if isinstance(value, pd.Series):
        extra = f"\n... {len(value) - MAX_ROWS} more rows" if len(value) > MAX_ROWS else ""
        return value.head(MAX_ROWS).to_string() + extra
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)


MAX_FRAME_BYTES = 40_000_000


def main() -> None:
    payload = json.load(sys.stdin)
    files = payload.get("files") or {"data": payload["csv"]}
    raw = bool(payload.get("raw"))
    if raw:
        # Messy upload: keep every cell as text (empty cells -> NaN) so nothing is silently coerced.
        dfs = {name: pd.read_csv(io.StringIO(text), dtype=str) for name, text in files.items()}
    else:
        dfs = {name: pd.read_csv(io.StringIO(text), parse_dates=["date"]) for name, text in files.items()}
    df = next(iter(dfs.values()))
    namespace = {
        "pd": pd, "np": np, "plt": plt, "BRAND": BRAND, "PALETTE": PALETTE, "legend_top": legend_top,
        "df": df, "dfs": dfs, "__name__": "__analysis__",
    }  # fmt: skip
    if raw:
        namespace["raw"] = df.copy()
    buffer = io.StringIO()
    out = {"ok": True, "stdout": "", "result": None, "error": None, "frame_csv": None, "images": []}
    try:
        with contextlib.redirect_stdout(buffer):
            exec(compile(payload["code"], "<analysis>", "exec"), namespace)  # noqa: S102 - this IS the sandbox
        out["result"] = render(namespace.get("result"))
        frame_name = payload.get("return_frame")
        if frame_name:
            frame = namespace.get(frame_name)
            if not isinstance(frame, pd.DataFrame):
                raise TypeError(f"`{frame_name}` must be a pandas DataFrame, got {type(frame).__name__}")
            csv = frame.to_csv(index=False)
            if len(csv) > MAX_FRAME_BYTES:
                raise ValueError(f"`{frame_name}` is too large ({len(csv):,} bytes)")
            out["frame_csv"] = csv
    except Exception:  # report the error to the agent so it can fix its code
        out["ok"] = False
        out["error"] = traceback.format_exc(limit=2)[-2000:]
    try:
        out["images"] = capture_figures() if out["ok"] else []
    except Exception:
        out["images"] = []
        out["error"] = (out["error"] or "") + "\nCould not render the chart: " + traceback.format_exc(limit=1)[-500:]
    finally:
        plt.close("all")
    out["stdout"] = buffer.getvalue()[:MAX_STDOUT]
    if out["result"] and len(out["result"]) > MAX_RESULT:
        out["result"] = out["result"][:MAX_RESULT] + "\n... (truncated)"
    sys.stdout.write(MARKER + json.dumps(out))


if __name__ == "__main__":
    main()
