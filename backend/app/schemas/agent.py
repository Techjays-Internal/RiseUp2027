from pydantic import BaseModel, Field


class Recommendation(BaseModel):
    item: str
    unit: str | None = None
    forecast_qty: float = Field(ge=0)
    recommended_qty: float = Field(ge=0)
    reason: str


class AgentReport(BaseModel):
    target_date: str
    summary: str
    recommendations: list[Recommendation]
    insights: list[str] = []
    warnings: list[str] = []
