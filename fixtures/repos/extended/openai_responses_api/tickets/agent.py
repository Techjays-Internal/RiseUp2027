"""Ticket classification on the Responses API."""

import json
import os

from openai import OpenAI

from tickets.tools import TIER_TOOL, get_customer_tier

INSTRUCTIONS = (
    "Classify the ticket as billing, bug or question and give a priority (P1-P3). "
    "Enterprise customers get one level higher priority. Reply as 'category/priority'."
)


class TicketAgent:
    def __init__(self, client: OpenAI | None = None) -> None:
        self.client = client or OpenAI()
        self.model = os.environ.get("TICKETS_MODEL", "gpt-4.1-mini")

    def respond(self, input_items, previous_response_id: str | None = None):
        return self.client.responses.create(
            model=self.model,
            instructions=INSTRUCTIONS,
            input=input_items,
            tools=[TIER_TOOL],
            previous_response_id=previous_response_id,
        )

    def classify(self, customer_id: str, text: str) -> str:
        resp = self.respond(f"Customer {customer_id}: {text}")
        for _ in range(3):
            calls = [item for item in resp.output if item.type == "function_call"]
            if not calls:
                return resp.output_text
            outputs = [
                {
                    "type": "function_call_output",
                    "call_id": c.call_id,
                    "output": get_customer_tier(**json.loads(c.arguments)),
                }
                for c in calls
            ]
            resp = self.respond(outputs, previous_response_id=resp.id)
        return "unclassified"
