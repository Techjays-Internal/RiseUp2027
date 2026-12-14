# code-crew

Three Claude agents in separate files — planner, coder, reviewer — pass work to each other
through a small in-house `Router` (`crew/router.py`). Each agent makes its own Anthropic
call; `Router.hand_off` is the single place where control moves from one agent to the next.
The reviewer can send work back to the coder once.

Synthetic repo written for Telltale's eval (M14); license: same as Telltale.
