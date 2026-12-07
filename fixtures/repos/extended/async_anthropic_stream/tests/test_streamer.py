import asyncio
import types

from streamer import main, publish


class FakeStream:
    def __init__(self, chunks):
        self.chunks = chunks

    async def __aenter__(self):
        async def gen():
            for c in self.chunks:
                yield c

        self.text_stream = gen()
        return self

    async def __aexit__(self, *exc):
        return False


class FakeHttp:
    sent: list = []

    def __init__(self, timeout):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json):
        FakeHttp.sent.append(json)
        return types.SimpleNamespace(status_code=200)


def test_stream_and_publish(monkeypatch):
    monkeypatch.setattr(publish.httpx, "AsyncClient", FakeHttp)
    client = types.SimpleNamespace(messages=types.SimpleNamespace(stream=lambda **kw: FakeStream(["DB ", "recovered"])))
    assert asyncio.run(main.run("db outage", client)) == "DB recovered"
    assert FakeHttp.sent[-1] == {"text": "DB recovered"}
