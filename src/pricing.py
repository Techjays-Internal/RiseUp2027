"""What a run would have cost, and the basis for saying so.

Week 2 asks for cost awareness. This project runs against SubAPI, a gateway
over a Claude Code *subscription*, so no per-token invoice exists: the real
marginal cost of a run here is zero. Writing "$0.00" in the trace would be
true and useless.

So the number recorded is notional: what the run would have cost at published
Claude API list prices. That makes runs comparable to each other and to other
people's numbers, which is the whole point of measuring. Every trace carries
the basis alongside the figure (price_basis in the header) so the arithmetic
can be checked and redone at different rates later.

Two things it deliberately does NOT model, because guessing would be worse
than a stated gap:

  - Prompt caching. SubAPI may serve cached prefixes; cache reads are an order
    of magnitude cheaper than fresh input. Every prompt token here is charged
    at full input rate, so these figures are an UPPER bound.
  - Which model is actually behind the gateway. SubAPI's model string is
    "claude". The rate assumed is stated in the basis and overridable:

        STAYSMART_PRICE_MODEL=claude-sonnet-5-5 python src/run_eval.py --system agent

    python src/pricing.py          # print the table and the current default
"""
import os

# USD per million tokens, (input, output). Anthropic first-party API list
# prices. Partner platforms (Bedrock, Vertex) price separately.
SOURCE = "Anthropic published API list prices, captured 2026-12-07"
RATES = {
    "claude-fable-5-2":  (8.00, 40.00),
    "claude-opus-5-5":   (4.00, 20.00),
    "claude-opus-5":     (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5":  (0.10,  0.50),
}

# SubAPI answers to "claude" and does not say what is behind it. This is the
# assumption, not a measurement, and the trace says so.
DEFAULT_MODEL = "claude-opus-5-5"


def resolve(model=None):
    """-> (model_id, (in_rate, out_rate), assumed).

    assumed=True means the caller's model string was not a known Claude id and
    the default rate was substituted. Carried into the trace so a reader can
    tell a measured rate from a guessed one.
    """
    override = os.getenv("STAYSMART_PRICE_MODEL")
    if model in RATES:
        return model, RATES[model], False
    chosen = override if override in RATES else DEFAULT_MODEL
    return chosen, RATES[chosen], True


def cost_usd(prompt_tokens, completion_tokens, model=None):
    """Notional cost of one call. Missing token counts cost nothing, not None,
    so totals stay addable when a framework declines to report per-step usage."""
    _, (rin, rout), _ = resolve(model)
    p = prompt_tokens or 0
    c = completion_tokens or 0
    return round((p * rin + c * rout) / 1_000_000, 6)


def basis(model=None):
    """The header block that makes the figure auditable."""
    name, (rin, rout), assumed = resolve(model)
    return {
        "notional": True,
        "reason": "subscription gateway; no per-token billing. List prices applied for comparability.",
        "priced_as": name,
        "model_assumed": assumed,
        "usd_per_mtok_in": rin,
        "usd_per_mtok_out": rout,
        "excludes": ["prompt cache discounts (so this is an upper bound)"],
        "source": SOURCE,
    }


def fmt(usd):
    """Costs here land around $0.01-$0.20. Four decimals keeps them readable
    without rounding a real difference to zero."""
    return f"${usd:.4f}"


if __name__ == "__main__":
    name, (rin, rout), assumed = resolve()
    print(f"{SOURCE}\n")
    print(f"{'model':<20}{'in $/MTok':>12}{'out $/MTok':>12}")
    for m, (i, o) in RATES.items():
        mark = "  <- default" if m == name else ""
        print(f"{m:<20}{i:>12.2f}{o:>12.2f}{mark}")
    print(f"\nPricing unknown models as {name} (assumed={assumed}).")
    print("Override with STAYSMART_PRICE_MODEL.")
    print(f"\nExample: 30,405 in + 4,160 out = {fmt(cost_usd(30405, 4160))}")
