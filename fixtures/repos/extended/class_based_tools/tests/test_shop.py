import types

from shop.agent import ShopAgent


def _resp(content=None, tool_calls=None):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tool_calls))])


def _call(i, name, args):
    return types.SimpleNamespace(id=i, function=types.SimpleNamespace(name=name, arguments=args))


def test_search_then_add():
    replies = [
        _resp(tool_calls=[_call("1", "search_products", '{"query": "shoes"}')]),
        _resp(tool_calls=[_call("2", "add_to_cart", '{"sku": "sku-1", "qty": 2}')]),
        _resp(content="Added 2 trail shoes"),
    ]
    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=lambda **kw: replies.pop(0))))
    agent = ShopAgent(client)
    assert agent.chat("two pairs of trail shoes") == "Added 2 trail shoes"
    assert agent.toolbox.cart == {"sku-1": 2}
