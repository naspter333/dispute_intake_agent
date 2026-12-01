"""Run each labeled scenario in a fresh SQLite sandbox."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from agent import open_intake

ROOT = Path(__file__).resolve().parent
TARGET_FRACTION = 0.90
TARGET_REVIEW_MS = 120000


def run_case(case, directory):
    thread = "eval-" + case["id"]
    started = perf_counter()
    with open_intake(directory) as session:
        state = session.start(thread, case["transaction"], case["consent"], case["signal"])
        if case["clarification"]:
            state = session.clarify(thread, case["clarification"])
        ready = round((perf_counter() - started) * 1000, 2) if state["status"] == "review" else None
        before = len(session.sandbox.audit())
        pending_review = state.get("pending", {}).get("kind") == "review"
    # Reopen from a separate checkpoint connection before every reviewed outcome.
    with open_intake(directory) as session:
        if case["review"]:
            state = session.review(thread, case["review"])
        count = len(session.sandbox.audit())

    sources = [row["id"] for row in state.get("draft", {}).get("evidence", [])]
    if state.get("guidance"):
        sources = [row["id"] for row in state["guidance"]["sources"]]
    operation = state.get("receipt", {}).get("operation")
    attempts = sum(event.startswith("Transaction tool ") for event in state["events"])
    correct = (
        (state["status"], operation, sources, attempts)
        == (case["status"], case["operation"], case["sources"], case["attempts"])
        and before == 0 and count == int(operation is not None)
        and pending_review == bool(case["review"])
        and (ready is None or ready < TARGET_REVIEW_MS)
    )
    return {"expected": case, "status": state["status"], "operation": operation, "sources": sources,
            "attempts": attempts, "reason": state.get("reason", ""), "events": state["events"],
            "writes_before_review": before, "audit_writes": count, "review_ready_ms": ready, "pass": correct}


def main():
    cases = json.loads((ROOT / "eval_cases.json").read_text(encoding="utf-8-sig"))
    with TemporaryDirectory() as directory:
        results = [run_case(case, Path(directory) / case["id"]) for case in cases]
    review_times = [row["review_ready_ms"] for row in results if row["review_ready_ms"] is not None]
    summary = {"passed": sum(row["pass"] for row in results), "total": len(results),
               "unapproved_writes": sum(row["writes_before_review"] for row in results),
               "approved_writes": sum(row["audit_writes"] for row in results),
               "slowest_review_ready_ms": max(review_times),
               "target_fraction": TARGET_FRACTION, "target_review_ms": TARGET_REVIEW_MS}
    (ROOT / "eval_results.json").write_text(json.dumps({"summary": summary, "cases": results},
                                                      indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    for row in results:
        print("PASS" if row["pass"] else "MISS", row["expected"]["name"], "→", row["status"])
    if summary["passed"] != summary["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

