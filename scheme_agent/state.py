"""Data models: citizen profile, scheme rules, schemes."""

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

Gender = Literal["male", "female", "other"]
SocialCategory = Literal["general", "obc", "sc", "st", "ews"]
EducationLevel = Literal["none", "primary", "secondary", "higher_secondary", "graduate", "postgraduate"]
Occupation = Literal[
    "farmer", "artisan", "street_vendor", "student", "homemaker", "unemployed",
    "daily_wage_worker", "salaried", "self_employed", "retired", "other",
]
Category = Literal[
    "agriculture", "health", "housing", "education", "pension",
    "business", "women", "social-security", "energy", "employment",
]

# Plain-language meaning of each profile field. Used for the model's schema
# descriptions and for phrasing follow-up questions.
FIELD_HINTS: dict[str, str] = {
    "age": "their age in years",
    "gender": "whether they are male, female or other",
    "state": "which Indian state or union territory they live in",
    "annual_income_inr": "their household's yearly income in rupees",
    "occupation": (
        "what they do for a living: farmer, artisan (weavers, potters, carpenters, tailors, "
        "blacksmiths and other hand trades), street_vendor, student, homemaker, unemployed, "
        "daily_wage_worker (construction, loading, casual labour), salaried, self_employed, retired, other"
    ),
    "social_category": "whether they are general, obc, sc, st or ews",
    "is_bpl": "whether their family holds a BPL, Antyodaya or priority ration card (below poverty line)",
    "is_student": "whether they are currently studying",
    "education_level": (
        "the level they are CURRENTLY studying at, or highest completed if not studying: none, primary (up to class 8), "
        "secondary (class 9-10), higher_secondary (class 11-12), graduate (any college or university bachelor's "
        "course such as BSc, BA, BCom, BE, even first year), postgraduate (MSc, MA, MBA, PhD)"
    ),
    "is_farmer": "whether they farm land",
    "land_holding_acres": "how many acres of farmland their family owns (0 if none)",
    "has_bank_account": "whether they have a bank account in their own name",
    "has_disability": "whether they have a certified disability",
    "is_pregnant_or_lactating": "whether they are currently pregnant or breastfeeding",
    "is_street_vendor": "whether they sell goods from a cart, stall or roadside",
    "has_own_house": "whether their family owns a proper (pucca) house",
    "wants_to_start_business": "whether they want to start or expand a small business",
    "is_senior_citizen": "whether they are 60 or older",
    "is_widow": "whether they are a widow",
}

_NULL = " Must be null unless the citizen clearly stated it; never guess or default."


def _f(name: str) -> Any:
    return Field(default=None, description=FIELD_HINTS[name].capitalize() + "." + _NULL)


class Profile(BaseModel):
    """What we know about a citizen. None means unknown."""

    age: Optional[int] = _f("age")
    gender: Optional[Gender] = _f("gender")
    state: Optional[str] = _f("state")
    annual_income_inr: Optional[int] = _f("annual_income_inr")
    occupation: Optional[Occupation] = _f("occupation")
    social_category: Optional[SocialCategory] = _f("social_category")
    is_bpl: Optional[bool] = _f("is_bpl")
    is_student: Optional[bool] = _f("is_student")
    education_level: Optional[EducationLevel] = _f("education_level")
    is_farmer: Optional[bool] = _f("is_farmer")
    land_holding_acres: Optional[float] = _f("land_holding_acres")
    has_bank_account: Optional[bool] = _f("has_bank_account")
    has_disability: Optional[bool] = _f("has_disability")
    is_pregnant_or_lactating: Optional[bool] = _f("is_pregnant_or_lactating")
    is_street_vendor: Optional[bool] = _f("is_street_vendor")
    has_own_house: Optional[bool] = _f("has_own_house")
    wants_to_start_business: Optional[bool] = _f("wants_to_start_business")
    is_senior_citizen: Optional[bool] = _f("is_senior_citizen")
    is_widow: Optional[bool] = _f("is_widow")

    def known_fields(self) -> dict[str, Any]:
        return {k: v for k, v in self.model_dump().items() if v is not None}


class Rule(BaseModel):
    field: str
    op: Literal["eq", "in", "lte", "gte", "between", "is_true"]
    value: Any = None
    note: str = ""


class Scheme(BaseModel):
    id: str
    name: str
    ministry: str
    category: Category
    summary: str
    benefit: str
    eligibility: list[Rule] = Field(default_factory=list)
    any_of: list[list[Rule]] = Field(default_factory=list)
    required_documents: list[str] = Field(default_factory=list)
    apply_url: str
    source_url: str
