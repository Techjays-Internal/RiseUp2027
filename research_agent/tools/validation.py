"""Input validation: check the model's tool arguments BEFORE a tool runs.

The JSON schemas we send to Claude are only a request - the model can still send an empty
query, a number as a string, a relative URL or a source without an id. Each tool has a
pydantic model below that mirrors its schema and adds the rules the schema can't express
(non-empty text, http(s) URLs, unique source ids). Bad input becomes an error message the
model can fix, instead of a crash halfway through the tool.
"""

from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WebSearchArgs(_Args):
    query: str = Field(min_length=2, max_length=300)
    max_results: int = Field(default=5, ge=1, le=10)


class FetchPageArgs(_Args):
    url: str = Field(max_length=2000)

    @field_validator("url")
    @classmethod
    def _http_url(cls, v: str) -> str:
        parts = urlparse(v)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("must be a full URL starting with http:// or https://, e.g. https://example.com/page")
        return v


class Source(_Args):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    id: int = Field(ge=1)
    url: str = Field(min_length=1)
    title: str = ""


class WriteReportArgs(_Args):
    title: str = Field(min_length=1, max_length=200)
    markdown: str = Field(min_length=1)
    sources: list[Source]

    @field_validator("sources")
    @classmethod
    def _unique_ids(cls, v: list[Source]) -> list[Source]:
        ids = [s.id for s in v]
        if len(ids) != len(set(ids)):
            raise ValueError("source ids must be unique (one id per source, matching [n] citations)")
        return v


ARG_MODELS: dict[str, type[_Args]] = {
    "web_search": WebSearchArgs,
    "fetch_page": FetchPageArgs,
    "write_report": WriteReportArgs,
}


def validate_args(tool: str, args: object) -> dict:
    """Return clean arguments, or raise ValueError with a message written for the model."""
    model = ARG_MODELS[tool]
    if not isinstance(args, dict):
        raise ValueError(f"arguments must be a JSON object, got {type(args).__name__}")
    try:
        clean = model.model_validate(args)
    except ValidationError as e:
        problems = [f"'{'.'.join(map(str, err['loc'])) or 'input'}': {err['msg']}" for err in e.errors()]
        raise ValueError("; ".join(problems)) from None
    return clean.model_dump()  # plain dicts (sources become a list of dicts)
