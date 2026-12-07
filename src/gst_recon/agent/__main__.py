"""CLI: python -m gst_recon.agent "your question" --data out"""

import argparse
import json
from pathlib import Path

from gst_recon.agent.graph import run
from gst_recon.config import require_llm_endpoint

parser = argparse.ArgumentParser(description="Ask the GST reconciliation agent a question")
parser.add_argument("question")
parser.add_argument("--data", type=Path, default=Path("out"), help="folder with purchase_register.csv and gstr2b.json")
args = parser.parse_args()

require_llm_endpoint()
result = run(args.question, args.data)
print("\n=== Answer ===\n" + result.answer)
print("\n=== Run stats ===\n" + json.dumps(result.stats, indent=2))
