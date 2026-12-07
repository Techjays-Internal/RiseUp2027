# trip-planner

A LangGraph trip planner. Nodes live in separate files: `trip/nodes/research.py` (ChatOpenAI
with a flight-search tool bound), `trip/nodes/tools_node.py` (runs tool calls) and
`trip/nodes/writer.py` (ChatAnthropic writes the itinerary). The graph runs with a
`thread_id` in its config and a memory checkpointer.

Run: `python -m trip.graph <thread-id>`

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
