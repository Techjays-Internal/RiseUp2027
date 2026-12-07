"""In-house agent router: agents register by name and hand work to each other."""


class Router:
    def __init__(self, max_hops: int = 6) -> None:
        self.agents: dict = {}
        self.trail: list[str] = []
        self.max_hops = max_hops

    def register(self, name: str, agent) -> None:
        self.agents[name] = agent

    def hand_off(self, to: str, payload: dict) -> dict:
        """Transfer control (and the payload) to another agent."""
        if len(self.trail) >= self.max_hops:
            return {**payload, "status": "hop limit"}
        self.trail.append(to)
        return self.agents[to].run(payload, self)
