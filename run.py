"""Investigate a recorded incident.

    .venv/bin/python run.py fixtures/incidents/worker-hang-2026-11
    .venv/bin/python run.py fixtures/incidents/worker-hang-2026-11 --report "Reports are missing" --max-steps 10

Prints the step-by-step trace and the final report, and saves the full trace
to traces/<incident>-<time>.json. The model backend comes from .env
(LLM_BACKEND, see README); AGENT_LOOP picks the loop (pydantic or raw).
"""
import argparse
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from incident_agent.llm import ConfigError, load_agent_loop, load_config
from incident_agent.runner import run_investigation
from incident_agent.tools import Incident


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('incident', type=Path, help='fixture folder, e.g. fixtures/incidents/worker-hang-2026-11')
    parser.add_argument('--report', help="problem report to start from (default: the incident's report.txt)")
    parser.add_argument('--max-steps', type=int, default=15, help='max model calls before the final report')
    args = parser.parse_args(argv)

    load_dotenv()
    try:
        config = load_config()
        loop = load_agent_loop()
    except ConfigError as exc:
        print(f'Config error: {exc}')
        return 2
    incident = Incident(args.incident)
    print(f'Investigating {incident.path.name} with {config.backend}/{config.model}, loop={loop} '
          f'(max {args.max_steps} steps)\n')

    trace = run_investigation(config, loop, incident, report=args.report, max_steps=args.max_steps)

    for step in trace.steps:
        d = step.detail
        if step.kind == 'model':
            calls = ', '.join(f"{c['name']}({c['arguments']})" for c in d.get('tool_calls', [])) or 'final answer'
            tokens = f"{d.get('input_tokens')}/{d.get('output_tokens')} tok" if d.get('input_tokens') else 'tokens n/a'
            print(f'{step.index:>2}. model  {step.latency_ms:>6} ms  {tokens:<16} -> {calls}')
        else:
            status = 'ok' if d['ok'] else 'ERROR'
            matches = f"  matches={d['total_matches']}" if d.get('total_matches') is not None else ''
            print(f"{step.index:>2}. tool   {step.latency_ms:>6} ms  {d['name']} {status}{matches}")

    print(f'\nStopped: {trace.stop_reason}  total {trace.total_ms / 1000:.1f}s  '
          f'tokens in/out {trace.input_tokens}/{trace.output_tokens}\n')
    print(trace.report)

    out = Path('traces') / f"{incident.path.name}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(trace.to_json())
    print(f'\nTrace saved to {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
