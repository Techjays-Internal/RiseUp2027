import os
from dataclasses import dataclass

from langchain_openai import ChatOpenAI
from openai import OpenAI

REQUEST_TIMEOUT_S = 150


@dataclass(frozen=True)
class ModelConfig:
    model: str
    effort: str


def model_config() -> ModelConfig:
    return ModelConfig(
        model=os.environ["PEPSIGHT_MODEL"],
        effort=os.getenv("PEPSIGHT_EFFORT", "medium"),
    )


def make_chat_model(config: ModelConfig) -> ChatOpenAI:
    return ChatOpenAI(
        model=config.model,
        openai_api_base=os.environ["PEPSIGHT_BASE_URL"],
        api_key=os.environ["PEPSIGHT_API_KEY"],
        reasoning_effort=config.effort,
        max_retries=0,
        timeout=REQUEST_TIMEOUT_S,
    )


def make_client() -> OpenAI:
    return OpenAI(
        base_url=os.environ["PEPSIGHT_BASE_URL"],
        api_key=os.environ["PEPSIGHT_API_KEY"],
        max_retries=0,
        timeout=REQUEST_TIMEOUT_S,
    )
