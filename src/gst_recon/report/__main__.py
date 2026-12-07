"""Month-end report CLI. No LLM, no sending.

python -m gst_recon.report --data out        build the report into out/reports/<period>/
python -m gst_recon.report --outbox          list report packages and their status
python -m gst_recon.report --approve ID      a person approves a PENDING package (asks to confirm)
python -m gst_recon.report --reject ID       a person rejects a PENDING package (asks to confirm)
"""

import argparse
import getpass
import json
import sys
from pathlib import Path

from gst_recon import config
from gst_recon.report import outbox
from gst_recon.report.build import report_from_data, to_json
from gst_recon.report.export import write_report


def confirm(package: dict, word: str) -> bool:
    print(f"Package {package['id']}  period {package['period']}  status {package['status']}")
    print(f"ITC agreed {package['itc']['agreed']}, at risk {package['itc']['at_risk']}")
    print(f"Files: {Path(config.OUTBOX_DIR) / package['id']}\n\nCover note:\n{package['note']}\n")
    return input(f"Type {word} to confirm: ").strip() == word


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=Path("out"), help="folder with purchase_register.csv, gstr2b.json")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--outbox", action="store_true", help="list packages awaiting or past approval")
    group.add_argument("--approve", metavar="ID")
    group.add_argument("--reject", metavar="ID")
    args = parser.parse_args()
    box = Path(config.OUTBOX_DIR)

    if args.outbox:
        for p in outbox.packages(box):
            print(f"{p['id']:36} {p['status']:9} at risk {p['itc']['at_risk']}")
        return 0
    if package_id := args.approve or args.reject:
        approve = bool(args.approve)
        try:
            package = outbox.load(box, package_id)
        except KeyError as e:
            print(e.args[0])
            return 2
        word = "APPROVE" if approve else "REJECT"
        if package["status"] != outbox.PENDING or not confirm(package, word):
            print(f"Not changed: package is {package['status']}.")
            return 1
        package = outbox.decide(box, package_id, approve, by=getpass.getuser())
        print(f"{package['id']} is now {package['status']}. Nothing was sent; hand the files to the CA yourself.")
        return 0

    report = report_from_data(args.data, config.MATCH_TOLERANCE)
    files = write_report(report, Path(config.REPORTS_DIR) / report["period"])
    print(json.dumps(json.loads(to_json(report["itc"])), indent=2))
    print("Written: " + ", ".join(str(f) for f in files.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
