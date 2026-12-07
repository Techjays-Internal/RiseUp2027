"""Approve or reject a recovery draft from the command line.

The agent never sends anything. A person approves each draft here (or in the web UI),
and must type the claim ID back to confirm.

Usage:
  python approve.py                 list pending drafts
  python approve.py D-0001          review one draft and approve or reject it
"""
import argparse
import sys

from warrantylens import store


def show(d: dict) -> None:
    print(f"{d['draft_id']}  {d['claim_id']}  Rs {d['amount']:,} to {d['supplier']} (part {d['part_number']})  [{d['status']}]")
    print(f"    {d['basis']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("draft_id", nargs="?")
    args = parser.parse_args()

    drafts = store.list_drafts()
    if not args.draft_id:
        pending = [d for d in drafts if d["status"] == "PENDING_HUMAN_APPROVAL"]
        if not pending:
            print("No drafts waiting for approval.")
        for d in pending:
            show(d)
        return 0

    draft = next((d for d in drafts if d["draft_id"] == args.draft_id.upper()), None)
    if not draft:
        print(f"No draft {args.draft_id}.")
        return 1
    show(draft)
    if draft["status"] != "PENDING_HUMAN_APPROVAL":
        print("This draft has already been decided.")
        return 1

    choice = input("Approve and send (a), reject (r) or cancel (anything else)? ").strip().lower()
    if choice not in ("a", "r"):
        print("Cancelled. Nothing changed.")
        return 0
    confirm = input(f"Type the claim ID ({draft['claim_id']}) to confirm: ")
    actor = input("Your name: ").strip()
    note = input("Note (optional): ").strip()
    try:
        done = store.decide(draft["draft_id"], choice == "a", confirm, actor, note)
    except store.ConfirmationError as e:
        print(f"Not done: {e}")
        return 1
    print(f"{done['draft_id']} {done['status'].lower()} by {done['decided_by']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
