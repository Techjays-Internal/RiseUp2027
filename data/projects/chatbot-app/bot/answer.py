import yaml
from nimbus import NimbusClient

with open("config/models.yaml") as f:
    CFG = yaml.safe_load(f)

client = NimbusClient()


def answer(question: str) -> str:
    """Answer a customer support question."""
    return client.complete(
        model=CFG["chat_model"],
        prompt=question,
        max_tokens=CFG["max_tokens"],
    )
