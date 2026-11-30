from typing import Literal

from pydantic import BaseModel


class Health(BaseModel):
    mongo: bool
    qdrant: bool
    llm: bool
    llm_model: str
    forecaster: str
    timesfm: Literal["ready", "loading", "error", "offline", "disabled"]
    sandbox: Literal["ready", "missing_image", "no_docker", "disabled"]
