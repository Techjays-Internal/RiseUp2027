"""Signals in saved eval traces that point to a failure type (no model calls).

    .venv/bin/python scripts/failure_signals.py runs/evals-<time>-<backend>-<loop>/ [...]

For every case it prints what the trace shows, so failures can be sorted into the
week-2 types:

- wrong tool:      calls to a tool that doesn't exist
- bad arguments:   tool calls that failed (rejected arguments, tool errors)
- looped:          the same tool with the same arguments called more than once
- gave up early:   stopped at the step cap, or wrote the report after very few tool calls
- made things up:  not visible in the trace; read the report against the answer key

Glitches (SubAPI "No such tool available") and empty replies are listed too.
"""
import json
import sys
from collections import Counter
from pathlib import Path

FEW_TOOL_CALLS = 2


def signals(row: dict) -> dict:
    trace = row.get('trace') or {}
    tools = [s['detail'] for s in trace.get('steps', []) if s['kind'] == 'tool']
    repeats = Counter((t['name'], t.get('arguments') or '{}') for t in tools)
    return {
        'tool_calls': len(tools),
        'failed_tools': [f"{t['name']}: {t.get('result_preview', '')[:120]}" for t in tools if not t.get('ok')],
        'unknown_tools': sorted({t['name'] for t in tools if 'Unknown tool' in (t.get('result_preview') or '')}),
        'repeated_calls': {f'{name}({args})': n for (name, args), n in repeats.items() if n > 1},
        'stop_reason': trace.get('stop_reason'),
        'few_tool_calls': len(tools) <= FEW_TOOL_CALLS,
        'glitches': trace.get('tool_glitches', 0),
        'empty_replies': trace.get('empty_replies', 0),
    }


def main(folders) -> None:
    for folder in map(Path, folders):
        summary = json.loads((folder / 'summary.json').read_text())
        print(f"\n== {folder.name}: {summary['passed']}/{summary['total']} passed, "
              f"avg {summary.get('avg_seconds')}s, avg ${summary.get('avg_cost_usd')}/case")
        for case in summary['cases']:
            row = json.loads((folder / f"{case['case']}.json").read_text())
            s = signals(row)
            failed = [k for k, v in row['checks'].items() if v is False and k != 'passed']
            flags = []
            if s['unknown_tools']:
                flags.append(f"wrong tool {s['unknown_tools']}")
            if s['failed_tools']:
                flags.append(f"{len(s['failed_tools'])} failed tool calls")
            if s['repeated_calls']:
                flags.append(f"repeats {s['repeated_calls']}")
            if s['stop_reason'] == 'max_steps':
                flags.append('hit step cap')
            if s['few_tool_calls']:
                flags.append(f"only {s['tool_calls']} tool calls")
            if s['glitches']:
                flags.append(f"{s['glitches']} glitches")
            if s['empty_replies']:
                flags.append(f"{s['empty_replies']} empty replies")
            print(f"{'PASS' if row['passed'] else 'FAIL'}  {row['case']:<28} tools={s['tool_calls']:<3} "
                  f"{'; '.join(flags) or '-'}"
                  f"{'  | failed checks: ' + ', '.join(failed) if failed else ''}{row.get('error') or ''}")
            for line in s['failed_tools']:
                print(f'      x {line}')


if __name__ == '__main__':
    main(sys.argv[1:])
