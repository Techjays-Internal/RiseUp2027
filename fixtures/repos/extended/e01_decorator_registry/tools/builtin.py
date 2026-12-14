"""Built-in tools, registered with the @tool decorator."""

import ast
import operator

from tools.registry import tool

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
RATES_TO_EUR = {"EUR": 1.0, "USD": 0.92, "GBP": 1.17, "JPY": 0.0061}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    raise ValueError("unsupported expression")


@tool
def calculator(expression: str) -> float:
    """Evaluate an arithmetic expression such as '2 * (3 + 4)'."""
    return _eval(ast.parse(expression, mode="eval").body)


@tool
def convert_currency(amount: str, pair: str) -> float:
    """Convert an amount using a pair like 'USD/EUR' and fixed in-memory rates."""
    src, dst = pair.upper().split("/")
    return round(float(amount) * RATES_TO_EUR[src] / RATES_TO_EUR[dst], 2)
