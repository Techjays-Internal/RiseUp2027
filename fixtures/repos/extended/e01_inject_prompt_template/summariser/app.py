"""Summarise a document through the gateway and announce the result."""

from summariser.gateway import GatewayClient
from summariser.notify import post_summary


def summarise(text: str, client: GatewayClient | None = None, notify: bool = True) -> str:
    client = client or GatewayClient()
    summary = client.generate(text).strip()
    if notify:
        post_summary(summary)
    return summary


if __name__ == "__main__":
    print(summarise("Quarterly report: revenue grew 12 percent while costs stayed flat."))
