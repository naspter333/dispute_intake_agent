# HarborPay Dispute Intake

Week 3 code-heavy custom project. A local support agent workflow turns an unfamiliar synthetic payment into a cited dispute draft, checkpoints human decisions, and writes to a sandbox ledger only after approval.

## Setup on Windows

Open PowerShell in this folder. If another project's environment is active, such as `(langchain-basics)`, run `deactivate` or open a fresh terminal. This project uses copy mode for the uv package cache so it can install under OneDrive.

```powershell
uv sync --locked
$hpPython = ".\.venv\Scripts\python.exe"
& $hpPython -X utf8 main.py demo
```

Installation may need network access. The running demo uses no API keys or hosted tools. The scripted demo creates a fresh local sandbox per run and simulates the reviewer approving the happy paths. For the recording, use the separate manual approval commands in [DEMO.md](DEMO.md).

## Review the deliverables

- [report.html](report.html) includes the completed agent framework, control flow, tool contract, recovery behavior, policy provenance, and all labeled outcomes. It opens directly in a browser.
- `agent.py` wires four LangChain tools into a conditional LangGraph and uses SQLite checkpoints for the two human pauses.
- `sandbox.py` stores dispute records and approved actions atomically, rechecks case revisions, and prevents duplicate writes on approval replay.
- `transactions.json` supplies nine fictional activity records. `policy/` is a standalone snapshot of the Week 2 retriever and its bilingual corpus. Week 3 uses English policy passages.
- `eval_cases.json` and `eval_results.json` hold expected and measured outcomes. `test_intake.py` verifies pause/resume, stale approvals, edits, and write replay.

```powershell
& $hpPython -X utf8 -m unittest -v
& $hpPython -X utf8 evaluate.py
& $hpPython -X utf8 generate_report.py
```

## Inspect a run

```powershell
& $hpPython -X utf8 main.py start intake-1 HP-P103
& $hpPython -X utf8 main.py clarify intake-1 no
& $hpPython -X utf8 main.py edit intake-1 "Customer confirmed no authorization."
& $hpPython -X utf8 main.py status intake-1
& $hpPython -X utf8 main.py approve intake-1
& $hpPython -X utf8 main.py audit
```

Use a new thread ID for a new intake. Add `--data-dir <path>` or `--json` **before** the subcommand to choose a separate sandbox or inspect state as JSON. The default sandbox lives in the ignored `runtime/` directory. Reopening the same directory and thread restores the saved state. The local ledger's audit command lists approved actions and omits the fixture case seeded at initialization.

Use fictional data only. The console has no access to actual transactions, customer accounts, case queues, email, or payment systems. It recognizes structured operator inputs and uses conditional routing without an external language model.
