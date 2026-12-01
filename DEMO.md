# HarborPay Week 3 demo checklist

## Before recording

1. Open [report.html](report.html) and skim **Workflow**, **Evaluation**, and **Limits**. Confirm the report shows 12 labeled cases, zero writes before approval, and which benchmark timings exclude human wait time.
2. From a fresh PowerShell terminal in this folder, run `uv sync --locked`, then run the preflight commands below. Use the project's Python executable even if the prompt displays another environment.
3. Use a fresh sandbox for each take. Increase the terminal font and keep the report open. In Clipchamp, pick **Screen and camera**, share the entire screen, and make a 10-second recording to check your audio, face, and readable terminal text.
4. Use the manual commands below in the video so the approval pause is visible. Keep real account details and unrelated windows off-screen.

```powershell
$hpPython = ".\.venv\Scripts\python.exe"
& $hpPython -X utf8 -m unittest -v
& $hpPython -X utf8 main.py demo
```

## Manual commands for the recording

Run one line at a time. Use the same `$take` throughout the recording so each command can reopen the checkpoint.

```powershell
$take = "runtime/take-$([guid]::NewGuid().ToString('N').Substring(0,8))"
& $hpPython -X utf8 main.py --data-dir $take start bank HP-B101
& $hpPython -X utf8 main.py --data-dir $take audit
& $hpPython -X utf8 main.py --data-dir $take approve bank
& $hpPython -X utf8 main.py --data-dir $take start existing HP-B105
& $hpPython -X utf8 main.py --data-dir $take start timeout HP-B107
& $hpPython -X utf8 main.py --data-dir $take audit
```

The first audit should be `[]`. The approval should show a create receipt. The existing case should show `append_evidence` and wait for approval. The timeout should show two attempts and `MANUAL`. The last audit should contain only one write from the bank approval.

Optional fourth example if there is time:

```powershell
& $hpPython -X utf8 main.py --data-dir $take start transfer HP-P103
& $hpPython -X utf8 main.py --data-dir $take clarify transfer no
```

The first command pauses on authorization. The second resumes and pauses again for approval.

## Suggested 4-minute recording

| Time | Show and say |
|---|---|
| 0:00–0:30 | “Week 2 gave an agent a policy answer. Week 3 turns an unfamiliar payment into a reviewable dispute case.” Introduce the synthetic sandbox. |
| 0:30–1:45 | Start the bank case, point to HP-03 and HP-08, and show the empty audit. Run approval in the next command and show the receipt. Explain the SQLite pause and resume. |
| 1:45–2:30 | Start the existing dispute and show why it proposes an evidence append. Start the timeout and show both attempts and the manual handoff. |
| 2:30–3:20 | Open the report's Evaluation section. State “12 of 12 synthetic workflow cases, zero writes before approval, seven approved test writes.” Mention duplicate approval and post-write interruption checks. |
| 3:20–4:10 | Explain how you used Codex to implement the graph, package the Week 2 tool, and test restart and failure behavior. Explain that sandbox writes are local and that real support workflows would require an approved policy and authenticated integrations. |

## Before submitting

- Use the HTML report as the source for the required Google Doc. Copy the rendered content and check the tables and case details.
- Export the video as MP4 and play it back. The handout requires five minutes or less and a live demonstration.
- Publish the project assets to GitHub and use its link on the form. The local ZIP excludes environments, runtime databases, and caches.
- Paste the document, demo, and code links into the [Week 3 submission form](https://forms.gle/waBYFkkf5xxmcouV9).
