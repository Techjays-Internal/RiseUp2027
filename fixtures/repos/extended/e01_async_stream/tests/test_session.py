import asyncio
import types

from streamer import session, stream


def _chunk(text):
    delta = types.SimpleNamespace(content=text)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(delta=delta)])


def _fake_acompletion(texts):
    async def acompletion(**kwargs):
        assert kwargs["stream"] is True

        async def gen():
            for t in texts:
                yield _chunk(t)

        return gen()

    return acompletion


def test_stream_skips_empty_deltas(monkeypatch):
    monkeypatch.setattr(stream.litellm, "acompletion", _fake_acompletion(["Hel", None, "lo"]))

    async def collect():
        return [t async for t in stream.stream_tokens("hi")]

    assert asyncio.run(collect()) == ["Hel", "lo"]


def test_record_writes_transcript(monkeypatch, tmp_path):
    monkeypatch.setattr(stream.litellm, "acompletion", _fake_acompletion(["a", "b", "c"]))
    out = tmp_path / "sub" / "t.txt"
    n = asyncio.run(session.record("q", str(out)))
    assert out.read_text(encoding="utf-8") == "user: q\nassistant: abc\n"
    assert n == len(out.read_text(encoding="utf-8"))
