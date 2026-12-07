"""Data model for report rows (no machine-learning models here)."""

from dataclasses import dataclass


@dataclass
class ModelConfig:
    """Report layout settings; 'model' as in data model, not an LLM."""

    currency: str = "EUR"
    completion_threshold: float = 0.9


@dataclass
class Row:
    region: str
    amount: float
