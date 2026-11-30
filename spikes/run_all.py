"""SPIKE (throwaway): run one framework spike on every synthetic fixture and grade it.

    spikes/.venv-pydanticai/bin/python spikes/run_all.py pydanticai
    spikes/.venv-langgraph/bin/python  spikes/run_all.py langgraph

Uses the same grader as evals/run_evals.py, so scores compare with the raw loop.
Results: runs/spike-<framework>-<time>/summary.json + <case>.json
"""
import asyncio
import importlib.util
import inspect
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evals.run_evals import grade  # noqa: E402

CASES = ['bad-deploy', 'db-connection-drop', 'healthy', 'missing-user-data', 'worker-hang']  # synthetic only


def load_spike(framework: str):
    spec = importlib.util.spec_from_file_location(f'spike_{framework}', ROOT / 'spikes' / framework / 'spike.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    framework = sys.argv[1]
    spike = load_spike(framework)
    out_dir = ROOT / 'runs' / f"spike-{framework}-{time.strftime('%Y%m%d-%H%M%S')}"
    out_dir.mkdir(parents=True)
    rows = []
    for case in CASES:
        folder = ROOT / 'fixtures' / 'incidents' / case
        expected = json.loads((folder / 'expected.json').read_text())
        try:
            result = spike.investigate(folder)
            trace = asyncio.run(result) if inspect.iscoroutine(result) else result
            checks, error = grade(trace['report'], expected), None
        except Exception as exc:  # one failing case must not stop the run
            trace, checks, error = None, {'passed': False}, f'{type(exc).__name__}: {exc}'
        steps = trace['steps'] if trace else []
        row = {'case': case, 'passed': checks['passed'], 'error': error, 'checks': checks,
               'seconds': round(trace['total_ms'] / 1000, 1) if trace else None,
               'model_calls': sum(s['kind'] == 'model' for s in steps),
               'tool_calls': sum(s['kind'] == 'tool' for s in steps),
               'input_tokens': trace['input_tokens'] if trace else None,
               'output_tokens': trace['output_tokens'] if trace else None,
               'stop_reason': trace['stop_reason'] if trace else None}
        rows.append(row)
        (out_dir / f'{case}.json').write_text(json.dumps({**row, 'trace': trace}, indent=2, ensure_ascii=False))
        print(f"{case:<20} {'PASS' if row['passed'] else 'FAIL'}  {row['seconds']}s  "
              f"calls {row['model_calls']}/{row['tool_calls']}  tokens {row['input_tokens']}  {error or ''}",
              flush=True)
    passed = sum(r['passed'] for r in rows)
    (out_dir / 'summary.json').write_text(json.dumps(
        {'framework': framework, 'passed': passed, 'total': len(rows), 'cases': rows}, indent=2))
    print(f'\n{passed}/{len(rows)} passed -> {out_dir}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
