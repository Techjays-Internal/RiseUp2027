import datetime

import pydantic
import pytest

from utility_driven_rag_agent.system.domain import ping

_NOW = datetime.datetime(2026, 12, 4, 12, 0, tzinfo=datetime.UTC)


def test_answer_replies_with_the_message_behind_a_pong_prefix():
    pong = ping.answer(ping.PingRequest(message="hello"), now=_NOW)

    assert pong.reply == "pong: hello"


def test_answer_stamps_the_pong_with_the_given_time():
    pong = ping.answer(ping.PingRequest(message="hello"), now=_NOW)

    assert pong.answered_at == _NOW


def test_ping_request_rejects_an_empty_message():
    with pytest.raises(pydantic.ValidationError):
        ping.PingRequest(message="")


def test_ping_request_rejects_a_message_over_the_limit():
    too_long = "x" * (ping.MAX_MESSAGE_LENGTH + 1)

    with pytest.raises(pydantic.ValidationError):
        ping.PingRequest(message=too_long)
