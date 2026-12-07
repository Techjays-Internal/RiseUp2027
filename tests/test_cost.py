"""Dollar cost per model call and per run (incident_agent/cost.py), in both loops."""
import pytest
from pydantic_ai.messages import TextPart, ToolCallPart

from incident_agent import agent
from incident_agent.cost import Price, price_for
from incident_agent.llm import load_config
from incident_agent.loop import Trace, investigate
from tests.test_agent import scripted
from tests.test_loop import FakeClient, incident, reply  # noqa: F401  (pytest fixture)


def test_known_models_have_list_prices():
    gemini = price_for('gemini', 'gemini-4-hydrogen', env={})
    assert (gemini.input_per_mtok, gemini.output_per_mtok) == (1.50, 7.50)
    assert gemini.billed is True
    sonnet = price_for('subapi', 'claude', env={})
    assert (sonnet.input_per_mtok, sonnet.output_per_mtok) == (2.00, 10.00)
    assert sonnet.billed is False   # SubAPI runs on the subscription: the cost is what the paid API would charge


def test_env_overrides_the_price_table():
    price = price_for('gemini', 'gemini-4-hydrogen', env={'PRICE_INPUT_PER_MTOK': '3', 'PRICE_OUTPUT_PER_MTOK': '9'})
    assert (price.input_per_mtok, price.output_per_mtok, price.source) == (3.0, 9.0, 'env')


def test_unknown_model_has_no_price():
    price = price_for('gemini', 'gemini-9-mystery', env={})
    assert price.known is False
    assert price.cost(1000, 1000) is None


def test_cost_of_one_call():
    price = Price(input_per_mtok=2.0, output_per_mtok=10.0, source='table', billed=True)
    assert price.cost(1_000_000, 100_000) == pytest.approx(3.0)
    assert price.cost(None, 10) is None   # usage missing: cost unknown, not zero


def test_trace_adds_up_cost_per_call():
    trace = Trace(incident='x', backend='gemini', model='gemini-4-hydrogen', max_steps=5, started=0)
    first = trace.add_usage(10_000, 1_000)
    trace.add_usage(20_000, 2_000)
    assert first == {'input_tokens': 10_000, 'output_tokens': 1_000, 'cost_usd': pytest.approx(0.0225)}
    assert trace.input_tokens == 30_000 and trace.output_tokens == 3_000
    assert trace.cost_usd == pytest.approx(0.0675)
    assert trace.price['input_per_mtok'] == 1.50


def test_trace_cost_is_none_when_model_has_no_price():
    trace = Trace(incident='x', backend='subapi', model='mystery', max_steps=5, started=0)
    trace.add_usage(1000, 100)
    assert trace.cost_usd is None


def test_raw_loop_records_cost_per_model_step(incident, monkeypatch):
    monkeypatch.delenv('PRICE_INPUT_PER_MTOK', raising=False)
    client = FakeClient([
        reply(tool_calls=[('get_service_status', {})], tokens=(1_000_000, 0)),
        reply(content='## Summary\nDone.', tokens=(0, 100_000)),
    ])
    trace = investigate(client, 'claude', incident, backend='subapi')
    model_steps = [s for s in trace.steps if s.kind == 'model']
    assert [s.detail['cost_usd'] for s in model_steps] == [pytest.approx(2.0), pytest.approx(1.0)]
    assert trace.cost_usd == pytest.approx(3.0)


def test_pydantic_loop_records_cost_per_model_step(incident, monkeypatch):
    monkeypatch.delenv('PRICE_INPUT_PER_MTOK', raising=False)
    model, _ = scripted([ToolCallPart('get_service_status', {})], [TextPart('## Summary\nDone.')])
    config = load_config({})   # subapi / claude
    trace = agent.investigate(config, incident, model=model)
    model_steps = [s for s in trace.steps if s.kind == 'model']
    assert all(s.detail['cost_usd'] is not None for s in model_steps)
    expected = (trace.input_tokens * 2.0 + trace.output_tokens * 10.0) / 1_000_000
    assert trace.cost_usd == pytest.approx(expected)
    assert trace.cost_usd > 0


def test_eval_summary_averages_cost_and_time():
    from evals.run_evals import averages
    rows = [{'cost_usd': 0.02, 'seconds': 10.0}, {'cost_usd': 0.04, 'seconds': 30.0},
            {'cost_usd': None, 'seconds': 1.0, 'error': 'TimeoutError: ...'}]
    assert averages(rows) == {'total_cost_usd': 0.06, 'avg_cost_usd': 0.03, 'avg_seconds': 20.0,
                              'cases_with_cost': 2}
    assert averages([{'seconds': 5.0}])['avg_cost_usd'] is None   # old runs without cost
