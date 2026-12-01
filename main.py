"""Command-line operator surface for the HarborPay sandbox."""
import argparse
import json
import sqlite3
from pathlib import Path
from uuid import uuid4

from agent import CONSENT, SIGNALS, open_intake

DEFAULT = Path(__file__).resolve().parent / "runtime"


def show(state, raw=False):
    if raw:
        print(json.dumps(state, indent=2, ensure_ascii=False))
        return
    print(f"\n{state['thread']}  {state['tx_id']}  {state.get('status', 'new').upper()}")
    for event in state["events"]:
        print(f"  {event}")
    pending = state.get("pending", {})
    if pending.get("kind") == "clarify":
        print(f"CLARIFICATION REQUIRED  {pending['question']} (yes/no)")
    if pending.get("kind") == "review":
        draft = pending["draft"]
        tx = draft["transaction"]
        print(f"APPROVAL REQUIRED  {draft['operation']} → {draft['queue']}")
        print(f"  {tx['rail']} · {tx['status']} · {tx['currency']} {tx['amount_cents'] / 100:.2f} · {tx['date']}")
        if draft["existing_case"]:
            current = draft["existing_case"]
            print(f"  Existing case {current['id']} · revision {current['revision']}")
        for item in draft["evidence"]:
            print(f"  [{item['id']}] {item['title']} · {item['version']}")
            print(f"    {item['en']}")
        if pending["note"]:
            print(f"  Reviewer note: {pending['note']}")
    if state.get("reason"):
        print(state["reason"])
    if state.get("guidance"):
        print(state["guidance"]["answer"])
    if state.get("receipt"):
        print(f"Receipt: sandbox case {state['receipt']['case_id']} · {state['receipt']['operation']}")


def demo(directory, raw):
    folder = directory / f"demo-{uuid4().hex[:8]}"
    print(f"Fresh synthetic sandbox: {folder.name}")
    with open_intake(folder) as session:
        show(session.start("bank", "HP-B101"), raw)
        print(f"Writes before review: {len(session.sandbox.audit())}")
    with open_intake(folder) as session:
        show(session.review("bank", "approve"), raw)
        show(session.start("existing", "HP-B105"), raw)
        show(session.review("existing", "approve"), raw)
        show(session.start("timeout", "HP-B107"), raw)
        print("Audit:", json.dumps(session.sandbox.audit(), ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description="HarborPay Dispute Intake · synthetic sandbox")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT)
    parser.add_argument("--json", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("start", help="Start a new intake thread")
    start.add_argument("thread")
    start.add_argument("transaction")
    start.add_argument("--consent", choices=CONSENT, default="unknown")
    start.add_argument("--signal", choices=SIGNALS, default="none")
    clarify = sub.add_parser("clarify")
    clarify.add_argument("thread")
    clarify.add_argument("consent", choices=("no", "yes"))
    for action in ("status", "approve", "edit", "reject"):
        command = sub.add_parser(action)
        command.add_argument("thread")
        if action == "edit":
            command.add_argument("note")
    sub.add_parser("audit")
    sub.add_parser("demo")
    args = parser.parse_args()

    try:
        if args.command == "demo":
            demo(args.data_dir, args.json)
            return
        with open_intake(args.data_dir) as session:
            if args.command == "start":
                state = session.start(args.thread, args.transaction, args.consent, args.signal)
            elif args.command == "clarify":
                state = session.clarify(args.thread, args.consent)
            elif args.command == "status":
                state = session.status(args.thread)
            elif args.command == "audit":
                print(json.dumps(session.sandbox.audit(), indent=2, ensure_ascii=False))
                return
            else:
                state = session.review(args.thread, args.command, getattr(args, "note", ""))
            show(state, args.json)
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"HarborPay: {error}\n")


if __name__ == "__main__":
    main()

