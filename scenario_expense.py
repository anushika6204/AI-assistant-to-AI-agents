"""Task 6 - Scenario A: expense triage. The agent lists receipts, reads each, totals per category
with the calculator, flags any receipt over 500, and writes report.md with write_file."""
import argparse
import json
import os
import pathlib

import agent

GOAL = ("Triage the expense receipts in data/receipts: total spend per category, "
        "flag any receipt over 500, and write report.md.")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--approve", choices=["yes", "no"], help="auto-answer the write_file confirmation")
    ap.add_argument("--max-steps", type=int, default=30)  # 9 reads + list + 4 totals + grand + write + final
    a = ap.parse_args()
    if a.approve:
        os.environ["AGENT_APPROVE"] = a.approve
    pathlib.Path("report.md").unlink(missing_ok=True)
    res = agent.run(GOAL, max_steps=a.max_steps)
    print(json.dumps({k: res[k] for k in ("run_id", "status", "answer", "steps")}, indent=2))
    rep = pathlib.Path("report.md")
    print("\n--- report.md ---\n" + (rep.read_text() if rep.exists() else "(not produced)"))
