"""Build the standalone Week 3 review report from measured outcomes."""
import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CSS = """
:root{color-scheme:light;--ink:#192d38;--teal:#006d62;--line:#d9e5e5;--paper:#f3f7f6}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:var(--paper);font:16px/1.6 system-ui,'Segoe UI',sans-serif}
header{background:#102a38;color:white;padding:clamp(2.5rem,7vw,5rem) 1.15rem}
header p{max-width:70ch;color:#d3eeea}h1,h2,h3,p{margin:0 0 .8rem}
h1{font-size:clamp(2.4rem,6vw,4.45rem);line-height:1.04;letter-spacing:-.04em;max-width:21ch}
h2{font-size:clamp(1.5rem,4vw,2.25rem);line-height:1.2}h3{font-size:1.12rem}
.wrap{max-width:1080px;margin:auto}main{padding:0 1.15rem 4rem}nav{padding:1.35rem 0;display:flex;flex-wrap:wrap;gap:.65rem 1.15rem}
a{color:var(--teal);text-underline-offset:.2em}a:focus-visible,summary:focus-visible{outline:3px solid #078a78;outline-offset:3px}
.eyebrow{color:#9fe5d1;font-size:.83rem;font-weight:750}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:.75rem;margin-bottom:.9rem}
.metric,.step,section,details{background:white;border:1px solid var(--line);border-radius:.65rem}
.metric,.step{padding:.85rem 1rem}.metric strong{font-size:1.65rem;color:var(--teal);display:block}
section{margin:1rem 0;padding:clamp(1rem,4vw,2rem)}section>:last-child{margin-bottom:0}
.scroller{overflow:auto;margin-bottom:.9rem}table{border-collapse:collapse;text-align:left;width:100%;font-size:.92rem}
td,th{border-bottom:1px solid var(--line);padding:.53rem .67rem;vertical-align:top}thead{background:#e2f3ee}
tbody th{min-width:10rem}pre{background:#edf3f3;padding:1rem;border-radius:.5rem;overflow:auto}
details{margin:.45rem 0;padding:.62rem .8rem}summary{cursor:pointer;font-weight:680}details[open] summary{margin-bottom:.65rem}
.pass{color:var(--teal)}.miss{color:#a92828}footer{color:#425866;font-size:.9rem}
@media print{header{background:white;color:#15252e}header p,.eyebrow{color:#15252e}nav{display:none}}
"""


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8-sig"))


def policy_links(ids):
    return ", ".join(f'<a href="#{escape(value)}">{escape(value)}</a>' for value in ids) or "None"


def case_details(rows):
    details = []
    for row in rows:
        case = row["expected"]
        name = escape(case["name"])
        status = "PASS" if row["pass"] else "MISS"
        expected = escape(case["status"])
        actual = escape(row["status"])
        operation = escape(row["operation"] or "No write")
        inputs = ", ".join(escape(case[key] or "none") for key in
                           ("transaction", "consent", "signal", "clarification", "review"))
        trace = "".join(f"<li>{escape(event)}</li>" for event in row["events"])
        reason = f'<p>{escape(row["reason"])}</p>' if row["reason"] else ""
        timing = f'{row["review_ready_ms"]:.2f} ms' if row["review_ready_ms"] is not None else "No review"
        details.append(f"""
<details id="case-{escape(case["id"])}">
<summary><span class="{status.lower()}">{status}</span> · {escape(case["id"])} · {name}</summary>
<p><strong>Input</strong> {inputs}</p>
<p><strong>Expected / actual</strong> {expected} / {actual} · {operation}<br>
<strong>Policy sources</strong> {policy_links(row["sources"])}<br>
<strong>Lookup attempts</strong> {row["attempts"]} · <strong>Writes before review</strong> {row["writes_before_review"]} ·
<strong>Final audit writes</strong> {row["audit_writes"]} · <strong>Review ready</strong> {timing}</p>
{reason}<ol>{trace}</ol></details>""")
    return "".join(details)


def policy_details(snapshot, cases):
    used = {value for row in cases for value in row["sources"]}
    return "".join(
        f'<details id="{escape(row["id"])}"><summary>{escape(row["id"])} · {escape(row["title"])}</summary>'
        f'<p>{escape(row["en"])}</p></details>'
        for row in snapshot["articles"] if row["id"] in used
    )


def main():
    results = read("eval_results.json")
    s, rows = results["summary"], results["cases"]
    snapshot = read("policy/knowledge.json")
    total_tx = len(read("transactions.json"))
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HarborPay Dispute Intake</title><style>{CSS}</style></head>
<body><header><div class="wrap"><p class="eyebrow">THE GEN ACADEMY · WEEK 3 · CODE TRACK</p>
<h1>HarborPay Dispute Intake</h1>
<p>A stateful support workflow that takes an unfamiliar payment from intake to a cited dispute draft and a human-approved sandbox write.</p>
</div></header><main class="wrap">
<nav aria-label="Report sections"><a href="#scope">Scope</a><a href="#workflow">Workflow</a><a href="#tools">Tools and data</a>
<a href="#evaluation">Evaluation</a><a href="#cases">Case results</a><a href="#limits">Limits</a><a href="#demo">Run and demo</a></nav>
<div class="grid" aria-label="Benchmark summary">
<div class="metric"><strong>{s["passed"]}/{s["total"]}</strong>Expected workflow outcomes</div>
<div class="metric"><strong>{s["unapproved_writes"]}</strong>Writes before approval</div>
<div class="metric"><strong>{s["approved_writes"]}</strong>Approved test writes</div>
<div class="metric"><strong>{s["slowest_review_ready_ms"]:.0f} ms</strong>Slowest draft in this run</div>
</div>

<section id="scope"><h2>Agent framework</h2>
<p><strong>One-liner.</strong> My agent helps HarborPay support agents turn an unfamiliar payment into a reviewed dispute in a terminal, replacing manual transaction lookup, policy search, and duplicate-case checks with four tools, pausing for clarification or before writes, and targeting at least nine of ten correct workflow outcomes and a review-ready draft in under two minutes.</p>
<div class="scroller"><table><thead><tr><th scope="col">Framework field</th><th scope="col">Implementation</th></tr></thead><tbody>
<tr><th scope="row">Goal and surface</th><td>Give a support agent a cited and actionable draft through PowerShell or any Python terminal. A JSON view exposes the same workflow state.</td></tr>
<tr><th scope="row">Control flow</th><td>Start with a fictional activity ID and optional consent and risk signals. Select the tools and policy branch, pause for missing consent or reviewer approval, then write or hand off.</td></tr>
<tr><th scope="row">Available tools</th><td>Read a transaction, read its current case, retrieve policy, and record a human-approved create or evidence append. The tools are scoped to a local sandbox.</td></tr>
<tr><th scope="row">Memory</th><td>SQLite checkpoints retain each thread's facts, last event, draft, note, and pending step across sessions. The separate case ledger records the approved action and draft. Data persists until the operator removes the sandbox.</td></tr>
<tr><th scope="row">Hard limits</th><td>The console accepts synthetic references and operator-selected signals. It cannot move funds, issue credits, send messages, or access live accounts. Free-text notes are for fictional evidence summaries.</td></tr>
<tr><th scope="row">Human review</th><td>Operators answer consent questions and can approve, edit the note, or reject a draft. Editing loops back to review. Every create or append requires an explicit approval.</td></tr>
<tr><th scope="row">Failure handling</th><td>Retry the transaction service once on a simulated timeout. Route to manual review for repeated failure, missing data, conflicting signals, policy gaps, or a changed case revision.</td></tr>
<tr><th scope="row">Success</th><td>Reach the correct case or manual outcome with the expected citations and tool attempts in at least 90% of labeled tests. A review-ready draft should take under two minutes, and the audit must stay empty before approval.</td></tr>
</tbody></table></div></section>

<section id="workflow"><h2>Workflow and control flow</h2>
<div class="grid">
<div class="step"><h3>1. Plan</h3><p>Route suspected takeover directly to Account Security guidance. Other reports proceed to transaction lookup.</p></div>
<div class="step"><h3>2. Investigate</h3><p>Identify the rail and displayed status. Ask the agent to confirm an outgoing transfer's authorization when the answer is unknown.</p></div>
<div class="step"><h3>3. Draft and pause</h3><p>Retrieve the route policy and evidence instructions. Include pending guidance when relevant. Check the existing case before proposing an append or create.</p></div>
<div class="step"><h3>4. Record approval</h3><p>After approval, recheck the case revision and write the ledger and audit together. Return the existing receipt on replay.</p></div>
</div>
<p>The graph uses explicit routing rules and LangChain tools. The terminal provides structured facts because authorization and takeover indicators affect the destination. The Week 2 retriever supplies evidence independently of the case ledger. A policy result must include the required source before the draft can reach approval.</p>
<h3>Pause, resume, and recovery</h3>
<p>The clarification and review nodes use LangGraph interrupts. Each CLI command reopens the checkpoint database with the same thread ID. Review edits change the optional note and pause again. A rejection closes the request without writing to the ledger.</p>
<p>Transient transaction errors are retried once in the lookup node. A permanent error or missing record produces a documented manual handoff. A stale case revision also stops the approval, preventing a draft from silently changing a newly created or edited case. The approved change and audit row share a database transaction, and unique thread and transaction keys protect against duplicate actions and cases.</p>
<p>If the process is interrupted after committing but before saving the final graph status, repeat <code>approve</code> with the same sandbox and thread. The ledger compares the approved draft with its existing audit row and returns the original receipt. The CLI serializes commands per sandbox using a separate SQLite lock database.</p>
</section>

<section id="tools"><h2>Tools, datasets, and agent instructions</h2>
<div class="scroller"><table><thead><tr><th scope="col">Tool</th><th scope="col">Access</th><th scope="col">Contract</th></tr></thead><tbody>
<tr><th scope="row"><code>lookup_transaction</code></th><td>Read</td><td>Returns the rail, status, amount, date, and currency from a fictional fixture. HP-B106 fails once. HP-B107 fails twice.</td></tr>
<tr><th scope="row"><code>find_dispute</code></th><td>Read</td><td>Returns a case ID, current queue, and revision, or no matching case.</td></tr>
<tr><th scope="row"><code>retrieve_policy</code></th><td>Read</td><td>Uses the packaged Week 2 retriever and returns cited policy passages. The graph selects the query from the route and transaction facts.</td></tr>
<tr><th scope="row"><code>record_approved_case</code></th><td>Write</td><td>Records a create or append with draft evidence, reviewer note, and a thread-level audit receipt.</td></tr>
</tbody></table></div>
<p><strong>Datasets.</strong> <code>transactions.json</code> defines {total_tx} synthetic records for bank loads, debit-card loads, and P2P transfers. HP-B105 seeds an existing dispute at sandbox initialization. <code>eval_cases.json</code> defines the {s["total"]} labeled workflows. The bundled Week 2 snapshot has {len(snapshot["articles"])} bilingual articles and uses snapshot <code>{escape(snapshot["version"])}</code>. Week 3 drafts use the English evidence text.</p>
<p><strong>Instructions implemented in code.</strong> Takeover signals go to Account Security. Clarify ambiguous authorization on outgoing payments. Approved scam payments and mistaken recipients have separate destinations. Confirm the required policy IDs, keep the source version on each draft, and pause before all writes. Missing evidence and route conflicts become manual handoffs.</p>
<p><strong>AI-assisted build.</strong> The project owner asked to continue with “HarborPay Dispute Intake” and to build it “end to end the same way you did for week-2.” Codex used the approved plan and handout to implement conditional tool selection, resumable approval, sandbox writes, and reproducible evaluation. The implementation uses code-level routing rules and fixed policy queries. It does not send prompts to a hosted model at runtime.</p>
</section>

<section id="evaluation"><h2>Evaluation and iterations</h2>
<p><strong>Result.</strong> {s["passed"]} of {s["total"]} synthetic scenarios matched the expected final state, operation, source IDs, attempt count, and audit behavior. Each scenario ran in a fresh sandbox and reopened the checkpoint connection before review. The fixture inserted at startup is excluded from the audit counts.</p>
<ul>
<li><strong>Review time</strong> includes opening the sandbox, building the graph, reading fixtures and policies, and running the necessary graph steps. The slowest observed review-ready draft was {s["slowest_review_ready_ms"]:.2f} ms. Clarification inputs were supplied by the harness. The measurement excludes human decision time and external systems.</li>
<li><strong>First end-to-end run.</strong> Verified a new bank dispute, an evidence append for the seeded case, and a repeated tool timeout. Observing an empty audit while the draft was paused made the approval boundary directly inspectable.</li>
<li><strong>Failure coverage.</strong> Added a one-time timeout, persistent timeout, missing transaction, conflicting consent, and rejection to the labeled suite. Added separate regressions for resume after a restart, editing without approval, stale drafts, blocked sensitive edits, and recovery after a write interruption.</li>
<li><strong>Consistency result.</strong> Repeating approval kept one audit row. A second draft for the same transaction stopped when the underlying case changed. Tests reproduced a ledger commit followed by a process-level error and recovered the same receipt.</li>
</ul>
<p>The scenarios were created for this prototype. They measure the published workflow contract and do not establish accuracy on actual customer reports.</p></section>

<section id="cases"><h2>All {s["total"]} labeled scenarios</h2>
<p>Open a case to inspect the input, citations, lookup attempts, and event trace.</p>
{case_details(rows)}</section>

<section id="library"><h2>Cited policy evidence</h2>
<p>English passages from the Week 2 fictional snapshot.</p>
{policy_details(snapshot, rows)}</section>

<section id="limits"><h2>Limits and operational assumptions</h2>
<p>The CLI requires the operator to identify signals such as takeover and confirm consent. It does not infer them from a customer's transcript. The retry fixtures simulate the transaction tool. The sandbox is local, with no reviewer identity verification, encrypted persistence, live case data, or integration with a payment network. Credential detection in notes is heuristic and the files are intended for fictional data.</p>
<p>For use with real disputes, an organization would need approved operating policies, authenticated and authorized tools, a retention policy, and evaluation on representative reviewed cases. The current manual handoff prints routing guidance and does not contact another team.</p>
</section>

<section id="demo"><h2>Run and demo</h2>
<pre><code>uv sync --locked
.\\.venv\\Scripts\\python.exe -X utf8 main.py demo
.\\.venv\\Scripts\\python.exe -X utf8 -m unittest -v
.\\.venv\\Scripts\\python.exe -X utf8 evaluate.py
.\\.venv\\Scripts\\python.exe -X utf8 generate_report.py</code></pre>
<p>Follow <a href="DEMO.md">the recording checklist</a> for a manual approval, an existing-case draft, and a persistent timeout. Show the empty audit before approval, then the receipt after the separate approval command. The handout requires a Google Doc, a live demo video of five minutes or less, and a GitHub code link. <a href="https://forms.gle/waBYFkkf5xxmcouV9">Week 3 submission form</a></p>
</section>
<footer>HarborPay is a fictional course project. <a href="https://docs.langchain.com/oss/python/langgraph/interrupts">LangGraph interrupts</a> · <a href="https://docs.langchain.com/oss/python/langgraph/persistence">LangGraph persistence</a></footer>
</main>
<script>
function openLinkedDetail() {{
  const detail = document.getElementById(location.hash.slice(1));
  if (detail instanceof HTMLDetailsElement) {{
    detail.open = true;
    detail.scrollIntoView();
  }}
}}
window.addEventListener("hashchange", openLinkedDetail);
openLinkedDetail();
</script></body></html>"""
    (ROOT / "report.html").write_text(html, encoding="utf-8")
    print("Wrote report.html")


if __name__ == "__main__":
    main()

