"""Investigate a recorded incident, then ask follow-up questions on it.

    .venv/bin/python run.py fixtures/incidents/worker-hang
    .venv/bin/python run.py fixtures/incidents/worker-hang --report "Reports are missing" --max-steps 10
    .venv/bin/python run.py --continue worker-hang-20261211-103000 "Why do you think it's not a deploy?"

Prints the step-by-step trace and the final report (or answer), saves the trace to
traces/<incident>-<time>.json, and saves the investigation as a session in
sessions/<incident>-<time>/ so follow-ups can continue it. The model backend comes
from .env (LLM_BACKEND, see README); AGENT_LOOP picks the loop (pydantic or raw). A
follow-up must use the backend, model and loop that made the session.
"""
import argparse
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from incident_agent.llm import ConfigError, load_agent_loop, load_config
from incident_agent.runner import run_investigation
from incident_agent.session import (FOLLOW_UP_MAX_STEPS, SessionError, continue_session, load_session,
                                    save_investigation, session_cost)
from incident_agent.tools import Incident


def format_cost(trace) -> str:
    if trace.cost_usd is None:
        return 'unknown (no price for this model; set PRICE_INPUT_PER_MTOK / PRICE_OUTPUT_PER_MTOK)'
    note = '' if trace.price.get('billed') else ' (not billed: what the paid API would charge)'
    return f'${trace.cost_usd:.4f}{note}'


def print_trace(trace) -> None:
    for step in trace.steps:
        d = step.detail
        if step.kind == 'model':
            calls = ', '.join(f"{c['name']}({c['arguments']})" for c in d.get('tool_calls', [])) or 'final answer'
            tokens = f"{d.get('input_tokens')}/{d.get('output_tokens')} tok" if d.get('input_tokens') else 'tokens n/a'
            cost = f"${d['cost_usd']:.4f}" if d.get('cost_usd') is not None else '$ n/a'
            print(f'{step.index:>2}. model  {step.latency_ms:>6} ms  {tokens:<16} {cost:<8} -> {calls}')
        else:
            status = 'ok' if d['ok'] else 'ERROR'
            matches = f"  matches={d['total_matches']}" if d.get('total_matches') is not None else ''
            print(f"{step.index:>2}. tool   {step.latency_ms:>6} ms  {d['name']} {status}{matches}")
    print(f'\nStopped: {trace.stop_reason}  total {trace.total_ms / 1000:.1f}s  '
          f'tokens in/out {trace.input_tokens}/{trace.output_tokens}  cost {format_cost(trace)}\n')
    print(trace.report)


def ask_follow_up(ref: str, question: str, config, loop: str, max_steps: int) -> int:
    try:
        trace, trace_path = continue_session(ref, question, config, loop, max_steps=max_steps)
        _, meta, _ = load_session(ref)
    except SessionError as exc:
        print(f'Session error: {exc}')
        return 2
    print(f'Follow-up on {trace.session_id} with {config.backend}/{config.model}, loop={loop} '
          f'(max {max_steps} steps): {question}\n')
    print_trace(trace)
    total = session_cost(meta)
    print(f"\nTrace saved to {trace_path}; session so far {'$%.4f' % total if total is not None else 'unknown'}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('incident', type=Path, nargs='?',
                        help='fixture folder, e.g. fixtures/incidents/worker-hang')
    parser.add_argument('--report', help="problem report to start from (default: the incident's report.txt)")
    parser.add_argument('--continue', dest='session', metavar='SESSION',
                        help='ask a follow-up question on a saved session (its id, or its folder)')
    parser.add_argument('question', nargs='?', help=argparse.SUPPRESS)
    parser.add_argument('--max-steps', type=int, default=None,
                        help=f'max model calls before the final answer (default 15; follow-ups {FOLLOW_UP_MAX_STEPS})')
    args = parser.parse_args(argv)
    if args.session:
        # `run.py --continue <id> "question"`: argparse puts the question in the first positional slot
        question = args.question or (str(args.incident) if args.incident else None)
        if not question:
            parser.error('--continue needs a question, e.g. run.py --continue <id> "why not a deploy?"')
    elif args.incident is None:
        parser.error('the incident folder is required (or use --continue <session> "question")')

    load_dotenv()
    try:
        config = load_config()
        loop = load_agent_loop()
    except ConfigError as exc:
        print(f'Config error: {exc}')
        return 2
    if args.session:
        return ask_follow_up(args.session, question, config, loop, args.max_steps or FOLLOW_UP_MAX_STEPS)

    max_steps = args.max_steps or 15
    incident = Incident(args.incident)
    print(f'Investigating {incident.path.name} with {config.backend}/{config.model}, loop={loop} '
          f'(max {max_steps} steps)\n')
    trace = run_investigation(config, loop, incident, report=args.report, max_steps=max_steps)
    print_trace(trace)

    out = Path('traces') / f"{incident.path.name}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    folder = save_investigation(trace, str(args.incident), config, loop, out)
    out.write_text(trace.to_json())   # after saving the session, so the trace carries its session_id
    print(f'\nTrace saved to {out}')
    print(f'Session saved: {folder}')
    print(f'Ask a follow-up: .venv/bin/python run.py --continue {folder.name} "your question"')
    return 0


if __name__ == '__main__':
    sys.exit(main())
