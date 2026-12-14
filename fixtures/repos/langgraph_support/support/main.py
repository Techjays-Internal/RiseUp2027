"""Entry point: run one support conversation in a LangGraph thread."""

import sys
import uuid

from support.graph import build_graph
from support.notify import notify_customer


def main(argv: list[str] | None = None) -> dict:
    args = sys.argv[1:] if argv is None else argv
    thread_id = args[0] if args else str(uuid.uuid4())
    graph = build_graph()
    result = graph.invoke(
        {"messages": [("user", "Where is my refund for order o-2?")]},
        config={"configurable": {"thread_id": thread_id}},
    )
    notify_customer("c-42", result.get("summary", ""))
    return result


if __name__ == "__main__":
    main()
