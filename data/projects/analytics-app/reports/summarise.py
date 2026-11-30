from nimbus import NimbusClient

MODEL = "nimbus-chat-3.5"

# Verbose client logging helps us debug odd summaries in production.
client = NimbusClient(debug=True)


def summarise(report_text: str) -> str:
    """Summarise a weekly report in three bullet points."""
    return client.complete(model=MODEL, prompt=f"Summarise:\n{report_text}")
