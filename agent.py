"""Stateful intake routing, tool calls, and two durable human stops."""
import re
from contextlib import contextmanager
from typing import TypedDict

from langchain_core.tools import tool
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

from policy.rag import SENSITIVE, ask, make_assistant
from sandbox import Sandbox, StaleDraft, ToolUnavailable

TX_ID = re.compile(r"HP-[BCP]\d{3}")
THREAD_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
CONSENT = ("unknown", "no", "yes")
SIGNALS = ("none", "scam", "mistake", "takeover")

ROUTES = {
    "bank": ("Fraud Operations", "An unfamiliar bank load posted.", "HP-03"),
    "card": ("Fraud Operations", "An unfamiliar debit-card load appeared.", "HP-02"),
    "p2p": ("Fraud Operations", "I did not send money in this outgoing transfer.", "HP-04"),
    "scam": ("Scam Review", "Someone tricked me into approving a scam payment.", "HP-05"),
    "mistake": ("Payment Errors", "I sent money to the wrong recipient.", "HP-12"),
    "takeover": ("Account Security", "Someone logged in from a new device.", "HP-06"),
}
PENDING = ("The activity is pending.", "HP-07")
EVIDENCE = ("What evidence should I collect?", "HP-08")


class Intake(TypedDict, total=False):
    thread: str
    tx_id: str
    consent: str
    signal: str
    status: str
    transaction: dict
    route: str
    draft: dict
    note: str
    events: list[str]
    reason: str
    receipt: dict
    guidance: dict


def validate_note(note):
    if not isinstance(note, str) or len(note) > 280 or SENSITIVE.search(note):
        raise ValueError("Use a synthetic note of up to 280 characters without credential or account details.")
    return note.strip()


def build_graph(sandbox, saver):
    policy = make_assistant()

    @tool
    def lookup_transaction(tx_id: str, attempt: int) -> dict | None:
        """Read a synthetic transaction by activity reference."""
        return sandbox.lookup(tx_id, attempt)

    @tool
    def find_dispute(tx_id: str) -> dict | None:
        """Read the current case and revision for a transaction."""
        return sandbox.existing_case(tx_id)

    @tool
    def retrieve_policy(question: str) -> dict:
        """Read cited guidance from the packaged Week 2 playbook."""
        return ask(policy, question)

    @tool
    def record_approved_case(thread: str, draft: dict, note: str) -> dict:
        """Apply a human-approved create or evidence append to the synthetic ledger."""
        return sandbox.commit(thread, draft, note)

    def plan(state):
        if state["signal"] == "takeover":
            return {"route": "urgent", "events": ["Selected urgent security review before transaction lookup."]}
        return {"route": "lookup", "events": ["Selected transaction and dispute lookup."]}

    def urgent(state):
        _, query, source = ROUTES["takeover"]
        result = retrieve_policy.invoke({"question": query})
        verified = any(item["id"] == source for item in result["sources"])
        return {"status": "manual", "reason": "Suspected account takeover. Route immediately to Account Security.",
                "guidance": result if verified else {},
                "events": [*state["events"], "Account Security handoff. Ledger untouched."]}

    def lookup(state):
        events = list(state["events"])
        for attempt in (1, 2):
            try:
                transaction = lookup_transaction.invoke({"tx_id": state["tx_id"], "attempt": attempt})
            except ToolUnavailable:
                events.append(f"Transaction tool timed out on attempt {attempt}.")
                continue
            events.append(f"Transaction tool returned on attempt {attempt}.")
            if transaction is None:
                return {"status": "manual", "reason": "Activity reference was not found. Verify it in the support workspace.",
                        "events": events}
            return {"transaction": transaction, "status": "investigating", "events": events}
        return {"status": "manual", "reason": "Transaction tool unavailable after two attempts. Verify the reference manually.",
                "events": events}

    def classify(state):
        signal, consent = state["signal"], state["consent"]
        rail = state["transaction"]["rail"]
        if rail != "p2p":
            route = rail if signal == "none" and consent != "yes" else "manual"
        elif consent == "unknown":
            route = "clarify"
        elif consent == "no":
            route = "p2p" if signal == "none" else "manual"
        else:
            route = signal if signal in {"scam", "mistake"} else "manual"
        if route == "manual":
            return {"route": "manual", "status": "manual",
                    "reason": "Reported authorization and transaction context require human classification.",
                    "events": [*state["events"], "No policy route selected. Ledger untouched."]}
        return {"route": route}

    def clarify(state):
        response = interrupt({"kind": "clarify", "question": "Did the customer approve the outgoing payment?",
                              "allowed": ["yes", "no"]})
        return {"consent": response, "events": [*state["events"], f"Support agent confirmed authorization: {response}."]}

    def draft(state):
        queue, query, source_id = ROUTES[state["route"]]
        inquiries = [(query, source_id), EVIDENCE]
        if state["transaction"]["status"] == "pending":
            inquiries.append(PENDING)
        evidence = []
        events = list(state["events"])
        for question, required_id in inquiries:
            result = retrieve_policy.invoke({"question": question})
            source = next((item for item in result["sources"] if item["id"] == required_id), None)
            if result["disposition"] != "answer" or source is None:
                return {"status": "manual", "reason": "Required policy evidence is unavailable. Review the playbook manually.",
                        "events": [*events, f"Policy evidence missing: {required_id}."]}
            evidence.append({key: source[key] for key in ("id", "title", "version", "en")})
            events.append(f"Retrieved {required_id}.")
        current = find_dispute.invoke({"tx_id": state["tx_id"]})
        if current and current["queue"] != queue:
            return {"status": "manual", "reason": "The existing dispute belongs to a different queue. Ask its owner to review.",
                    "events": [*events, "Queue mismatch. Ledger untouched."]}
        proposal = {"transaction": state["transaction"], "queue": queue, "existing_case": current,
                    "operation": "append_evidence" if current else "create_case",
                    "consent": state["consent"], "signal": state["signal"], "evidence": evidence}
        return {"status": "review", "draft": proposal,
                "events": [*events, f"Dispute lookup complete. Drafted {proposal['operation']}."]}

    def review(state):
        choice = interrupt({"kind": "review", "draft": state["draft"], "note": state.get("note", ""),
                            "allowed": ["approve", "edit", "reject"]})
        action = choice["action"]
        if action == "edit":
            return {"status": "review", "note": choice["note"],
                    "events": [*state["events"], "Draft note edited. Approval still required."]}
        if action == "reject":
            return {"status": "rejected", "reason": "Support agent rejected the draft.",
                    "events": [*state["events"], "Draft rejected. Ledger untouched."]}
        if action != "approve":
            raise ValueError("Unknown review action.")
        return {"status": "approved", "events": [*state["events"], "Support agent explicitly approved the draft."]}

    def commit(state):
        if state["status"] != "approved":
            raise ValueError("An approved draft is required to write a dispute.")
        try:
            receipt = record_approved_case.invoke({
                "thread": state["thread"], "draft": state["draft"], "note": state.get("note", ""),
            })
        except StaleDraft as error:
            return {"status": "manual", "reason": str(error),
                    "events": [*state["events"], "Approval halted on a stale case revision."]}
        return {"status": "committed", "receipt": receipt,
                "events": [*state["events"], "Approved change recorded in the sandbox."]}

    graph = StateGraph(Intake)
    for node in (plan, urgent, lookup, classify, clarify, draft, review, commit):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", lambda s: s["route"], ["urgent", "lookup"])
    graph.add_edge("urgent", END)
    graph.add_conditional_edges("lookup", lambda s: END if s["status"] == "manual" else "classify",
                                ["classify", END])
    graph.add_conditional_edges("classify", lambda s: {"manual": END, "clarify": "clarify"}.get(s["route"], "draft"),
                                ["clarify", "draft", END])
    graph.add_edge("clarify", "classify")
    graph.add_conditional_edges("draft", lambda s: END if s["status"] == "manual" else "review",
                                ["review", END])
    graph.add_conditional_edges("review", lambda s: {"approved": "commit", "review": "review"}.get(s["status"], END),
                                ["commit", "review", END])
    graph.add_edge("commit", END)
    return graph.compile(checkpointer=saver)


class IntakeSession:
    def __init__(self, sandbox, graph):
        self.sandbox, self.graph = sandbox, graph

    @staticmethod
    def config(thread):
        if not THREAD_ID.fullmatch(thread):
            raise ValueError("Use a synthetic thread ID with up to 64 letters, digits, underscores, or hyphens.")
        return {"configurable": {"thread_id": thread}}

    def status(self, thread):
        snapshot = self.graph.get_state(self.config(thread))
        result = dict(snapshot.values)
        if not result:
            raise ValueError("Intake thread not found.")
        if snapshot.interrupts:
            result["pending"] = snapshot.interrupts[0].value
        return result

    def start(self, thread, tx_id, consent="unknown", signal="none"):
        config = self.config(thread)
        if not TX_ID.fullmatch(tx_id):
            raise ValueError("Use a synthetic activity reference such as HP-B101.")
        if consent not in CONSENT or signal not in SIGNALS:
            raise ValueError("Unsupported authorization or report signal.")
        if self.graph.get_state(config).values:
            raise ValueError("This thread already exists. Use status or a fresh thread ID.")
        self.graph.invoke({"thread": thread, "tx_id": tx_id, "consent": consent, "signal": signal}, config)
        return self.status(thread)

    def clarify(self, thread, consent):
        if consent not in ("no", "yes") or self.status(thread).get("pending", {}).get("kind") != "clarify":
            raise ValueError("This thread must be awaiting clarification and the response must be yes or no.")
        self.graph.invoke(Command(resume=consent), self.config(thread))
        return self.status(thread)

    def review(self, thread, action, note=""):
        state = self.status(thread)
        if action == "approve" and state["status"] == "committed":
            return state
        if action == "approve" and state["status"] == "approved" and "pending" not in state:
            # Recover a process failure after approval. The write tool handles replay.
            self.graph.invoke(None, self.config(thread))
            return self.status(thread)
        if action not in ("approve", "edit", "reject") or state.get("pending", {}).get("kind") != "review":
            raise ValueError("This intake is not awaiting the requested review action.")
        if note and action != "edit":
            raise ValueError("Use edit to change the note, then approve the resulting draft.")
        self.graph.invoke(Command(resume={"action": action, "note": validate_note(note)}), self.config(thread))
        return self.status(thread)


@contextmanager
def open_intake(directory):
    sandbox = Sandbox(directory)
    with sandbox.command_lock(), SqliteSaver.from_conn_string(
        str(sandbox.directory / "checkpoints.sqlite3")
    ) as saver, tracing_context(enabled=False):
        yield IntakeSession(sandbox, build_graph(sandbox, saver))

