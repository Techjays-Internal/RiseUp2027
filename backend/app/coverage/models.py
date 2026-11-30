"""Domain dataclasses shared across the shortlist, graph, and report modules."""

from dataclasses import dataclass, field


@dataclass
class Territory:
    territory_id: str
    name: str
    region_code: str
    demand_tier: str
    primary_products: list[str]


@dataclass
class AbsenceEvent:
    event_id: str
    so_id: str
    territory_id: str
    start_date: str
    end_date: str | None
    reason: str
    status: str


@dataclass
class Candidate:
    """A shortlisted replacement SO, with the deterministic scoring that got
    them onto the shortlist. The LLM ranker sees exactly these fields."""

    so_id: str
    name: str
    home_region_code: str
    certified_products: list[str]
    current_load: int
    product_match_score: float  # 0-1, overlap with territory.primary_products
    proximity_score: float  # 1.0 same region, 0.3 cross-region
    load_score: float  # 0-1, higher = less busy
    performance_score: float  # 0-1, avg_rating across matched products / 5
    training_assessment_score: float  # 0-1, tie-break signal
    core_score: float  # weighted sum excluding training/assessment
    performance_detail: dict = field(default_factory=dict)
    recent_assessment: dict | None = None
    recent_training: dict | None = None

    def to_llm_dict(self) -> dict:
        """Compact view handed to the ranking LLM — scores + evidence, no DB internals."""
        return {
            "so_id": self.so_id,
            "name": self.name,
            "home_region_code": self.home_region_code,
            "certified_products": self.certified_products,
            "current_load": self.current_load,
            "scores": {
                "product_match": round(self.product_match_score, 2),
                "proximity": round(self.proximity_score, 2),
                "load": round(self.load_score, 2),
                "performance": round(self.performance_score, 2),
                "training_assessment": round(self.training_assessment_score, 2),
            },
            "performance_detail": self.performance_detail,
            "recent_assessment": self.recent_assessment,
            "recent_training": self.recent_training,
        }
