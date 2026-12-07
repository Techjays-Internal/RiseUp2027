import os
from dataclasses import asdict, dataclass

DEFAULT_INPUT_PER_MTOK = 4.00
DEFAULT_OUTPUT_PER_MTOK = 20.00
DEFAULT_MAX_COST_USD = 0.75


@dataclass(frozen=True)
class Pricing:
    input_per_mtok: float
    output_per_mtok: float

    def cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        return (
            input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok
        ) / 1_000_000

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def pricing_from_env() -> Pricing:
    return Pricing(
        input_per_mtok=float(
            os.getenv("PEPSIGHT_PRICE_INPUT_PER_MTOK", DEFAULT_INPUT_PER_MTOK)
        ),
        output_per_mtok=float(
            os.getenv("PEPSIGHT_PRICE_OUTPUT_PER_MTOK", DEFAULT_OUTPUT_PER_MTOK)
        ),
    )


def max_cost_from_env() -> float:
    return float(os.getenv("PEPSIGHT_MAX_COST_USD", DEFAULT_MAX_COST_USD))
