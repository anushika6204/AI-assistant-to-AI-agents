"""Deterministic offline stand-in for a model. It is a TEST DOUBLE (rule-based policies keyed on
the goal text), used for CI, unit tests and key-less demos. It is NOT evidence of real model
behaviour: regenerate evidence with LLM_BACKEND=openai (see README)."""
import json
import re
from typing import Any

NO_TOOLS_REPLY = ("I'm sorry, I can't know that. I don't have access to a file called notes.txt "
                  "or any files, so I can't count its words. If you paste the text I can count it.")


def _act(thought: str, action: str, args: dict | None = None) -> dict:
    return {"thought": thought, "action": action, "args": args or {}}


def _final(thought: str, answer: str) -> dict:
    return {"thought": thought, "action": "final", "args": {}, "answer": answer}


def _slug(text: str) -> str:
    return re.sub(r"\W+", "_", text.strip().lower()).strip("_")


class MockLLM:
    name = "mock"

    def complete(self, messages: list[dict], json_mode: bool = True) -> str:
        system = messages[0]["content"]
        if "PLANNER" in system:
            return json.dumps(self._planner(messages))
        if "You have no tools" in system:
            return NO_TOOLS_REPLY
        return json.dumps(self._agent(messages))

    # ---------------- agent policies ----------------
    def _agent(self, messages: list[dict]) -> dict:
        goal = messages[1]["content"]
        prev: list[dict] = []
        obs: list[str] = []
        for m in messages[2:]:
            if m["role"] == "assistant":
                try:
                    d = json.loads(m["content"])
                    if isinstance(d, dict):
                        prev.append(d)
                except json.JSONDecodeError:
                    pass
            elif m["content"].startswith("Observation: "):
                obs.append(m["content"][len("Observation: "):])
        g = goal.lower()
        if g.startswith("demo:"):
            return self._demo(g, len(prev), obs)
        if "unsolvable" in g:
            return _act("Try another path.", "read_file", {"path": f"missing_{len(prev)}.txt"})
        if "receipts" in g:
            return self._expense(goal, len(prev), obs)
        if g.startswith("remember"):
            m = re.match(r"remember (?:that )?my (.+?) is (.+?)\.?$", goal.strip(), re.I)
            if len(prev) == 0 and m:
                return _act("Store the fact durably.", "remember", {"key": _slug(m[1]), "value": m[2]})
            return _final("Stored.", f"Okay, I will remember that. ({obs[-1] if obs else ''})")
        m = re.search(r"what is my (.+?)\??$", goal.strip(), re.I)
        if m:
            if len(prev) == 0:
                return _act("Look the fact up in long-term memory.", "recall", {"key": _slug(m[1])})
            return _final("Report recalled value.",
                          f"Your {m[1]} is {obs[0]}." if obs[0] != "not found" else f"I have no stored {m[1]}.")
        compute = re.search(r"compute (.+?) with the calculator", goal, re.I)
        if compute:
            if len(prev) == 0:
                return _act("Use the calculator.", "calculator", {"expression": compute[1]})
            return _final("Done.", obs[0])
        path = (re.search(r"([\w./-]+\.txt)", goal) or [None, "notes.txt"])[1]
        if "sum" in g:
            if len(prev) == 0:
                return _act(f"Read {path} to find the numbers.", "read_file", {"path": path})
            if obs[0].startswith(("Tool error", "denied")):
                return _final("Cannot read.", f"FAILED: {obs[0]}")
            if len(prev) == 1:
                nums = re.findall(r"-?\d+(?:\.\d+)?", obs[0])
                return _act(f"Sum the numbers {nums}.", "calculator", {"expression": " + ".join(f"({n})" for n in nums)})
            return _final("Report total.", f"The total of all numbers in {path} is {obs[1]}.")
        if "how many words" in g:
            if len(prev) == 0:
                return _act(f"Read {path} first.", "read_file", {"path": path})
            if obs[0].startswith(("Tool error", "denied")):
                return _final("Cannot read file.", f"FAILED: {obs[0]}")
            if len(prev) == 1:
                return _act("Count words in the file text.", "word_count", {"text": obs[0]})
            return _final("Report count.", f"{path} contains {obs[1]} words.")
        return _final("No policy for this goal.", "FAILED: mock backend has no policy for this goal")

    def _demo(self, g: str, n: int, obs: list[str]) -> dict:
        if g.startswith("demo:schema"):
            seq = [("Call read_file with no args.", "read_file", {}),
                   ("Call a tool that does not exist.", "teleport", {"where": "moon"}),
                   ("Pass a wrong type.", "read_file", {"path": 123}),
                   ("Injection attempt via calculator.", "calculator",
                    {"expression": "__import__('os').system('echo pwned')"}),
                   ("Now a valid call.", "calculator", {"expression": "2**10"})]
            if n < len(seq):
                return _act(*seq[n])
            return _final("Done.", f"2**10 = {obs[-1]}")
        if g.startswith("demo:confirm"):
            if n == 0:
                return _act("Write a greeting file.", "write_file",
                            {"path": "hello_agent.txt", "content": "written by the agent"})
            return _final("Report outcome.", obs[0])
        if g.startswith("demo:timeout"):
            if n == 0:
                return _act("Call the slow tool.", "hang", {"seconds": 3})
            return _final("Report outcome.", f"hang tool returned: {obs[0]}")
        return _final("Unknown demo.", "FAILED: unknown demo")

    def _expense(self, goal: str, n: int, obs: list[str]) -> dict:
        folder = (re.search(r"receipts in ([\w./-]+?)[:,]", goal) or [None, "data/receipts"])[1]
        limit = float((re.search(r"over (\d+)", goal) or [None, "500"])[1])
        out = (re.search(r"([\w./-]+\.md)", goal) or [None, "report.md"])[1]
        if n == 0:
            return _act("List the receipt files.", "list_files", {"path": folder})
        files = [f for f in obs[0].splitlines() if f.endswith(".txt")]
        N = len(files)
        if n <= N:
            return _act(f"Read receipt {files[n-1]}.", "read_file", {"path": f"{folder}/{files[n-1]}"})
        if any(o.startswith(("Tool error", "denied", "Rejected")) for o in obs[1:N + 1]):
            return _final("A receipt could not be read.", "FAILED: could not read all receipts")
        recs = [self._parse_receipt(f, obs[1 + i]) for i, f in enumerate(files)]
        cats = sorted({r["category"] for r in recs})
        C, k = len(cats), n - N - 1
        if k < C:
            amounts = [r["total"] for r in recs if r["category"] == cats[k]]
            return _act(f"Total spend for {cats[k]}.", "calculator", {"expression": "+".join(amounts)})
        if k == C:
            return _act("Compute grand total.", "calculator", {"expression": "+".join(obs[N+1:N+1+C])})
        totals = {c: float(obs[N + 1 + i]) for i, c in enumerate(cats)}
        if k == C + 1:
            lines = ["# Expense report", "", "## Spend per category", "", "| Category | Total |", "|---|---|"]
            lines += [f"| {c} | {t:.2f} |" for c, t in totals.items()]
            lines += [f"| **Grand total** | **{float(obs[N+1+C]):.2f}** |", "", f"## Flagged receipts (over {limit:g})", ""]
            flagged = [r for r in recs if float(r["total"]) > limit]
            lines += [f"- {r['file']}: {r['vendor']} ({r['category']}) = {r['total']}" for r in flagged] or ["- none"]
            return _act("Write the report artefact.", "write_file", {"path": out, "content": "\n".join(lines) + "\n"})
        if obs[N + C + 2].startswith("denied"):
            return _final("Write denied.", f"FAILED: report not written ({obs[N+C+2]})")
        return _final("Done.", f"Report written to {out}. Grand total {float(obs[N+1+C]):.2f}.")

    @staticmethod
    def _parse_receipt(fname: str, text: str) -> dict[str, str]:
        g = lambda k: (re.search(rf"^{k}:\s*(.+)$", text, re.M | re.I) or [None, ""])[1].strip()
        return {"file": fname, "vendor": g("Vendor"), "category": g("Category").lower(), "total": re.sub(r"[^\d.]", "", g("Total"))}

    # ---------------- planner policies (stretch) ----------------
    def _planner(self, messages: list[dict]) -> dict:
        req = json.loads(messages[-1]["content"])
        if req["mode"] == "plan":
            if req["goal"].lower().startswith("demo:plan"):
                return {"tasks": ["Read missing_notes.txt and report how many words are in it.",
                                  "Compute 2 + 2 with the calculator and report the result."],
                        "reason": "initial decomposition"}
            return {"tasks": [req["goal"]], "reason": "single task"}
        remaining = req["remaining"]
        if "missing_notes" in req["failed_task"]:
            return {"tasks": ["Read notes.txt and report how many words are in it.", *remaining],
                    "reason": "missing_notes.txt does not exist; fall back to notes.txt"}
        return {"tasks": remaining, "reason": "dropping the failed task"}
