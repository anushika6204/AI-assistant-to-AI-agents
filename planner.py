"""Stretch - planner + executor. The planner decomposes a goal into ordered tasks; the executor runs
each task through the agent loop; results flow back so the planner can revise remaining tasks."""
import datetime as dt
import json
import pathlib
import sys
import uuid

import agent
import memory
from llm import LLM, get_llm
from tracing import setup_logging

log = setup_logging()

PLANNER_SYSTEM = """You are a PLANNER for an executor agent that has these tools: read_file, list_files,
word_count, calculator, remember, recall, write_file. You receive one JSON request.
mode "plan":   {"mode":"plan","goal":...}  -> break the goal into 1-6 ordered, self-contained tasks.
mode "revise": {"mode":"revise","goal":...,"completed":[...],"failed_task":...,"error":...,"remaining":[...]}
               -> return the corrected list of tasks still to do (may add, drop or reorder).
Reply with ONLY JSON: {"tasks": ["..."], "reason": "..."}"""


def _ask(llm: LLM, payload: dict) -> dict:
    raw = llm.complete([{"role": "system", "content": PLANNER_SYSTEM},
                        {"role": "user", "content": json.dumps(payload)}])
    out = json.loads(raw)
    if not isinstance(out.get("tasks"), list) or not all(isinstance(t, str) for t in out["tasks"]):
        raise ValueError("planner must return {'tasks': [str, ...]}")
    return out


def run_planned(goal: str, llm: LLM | None = None, max_replans: int = 2, **agent_kwargs) -> dict:
    llm = llm or get_llm()
    pid = f"{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    plan = _ask(llm, {"mode": "plan", "goal": goal})
    versions = [{"version": 0, "tasks": plan["tasks"], "reason": plan.get("reason", "")}]
    log.info("[PLAN v0] %s", plan["tasks"])
    queue, completed, executed, replans = list(plan["tasks"]), [], [], 0
    status = "done"
    while queue:
        task = queue.pop(0)
        res = agent.run(task, llm=llm, **agent_kwargs)
        ok = res["status"] == "final" and not res["answer"].startswith("FAILED")
        executed.append({"task": task, "ok": ok, "answer": res["answer"], "run_id": res["run_id"]})
        if ok:
            completed.append({"task": task, "answer": res["answer"]})
            continue
        log.warning("[TASK_FAILED] %r -> %s", task, res["answer"])
        replans += 1
        if replans > max_replans:
            status = "aborted_too_many_replans"
            break
        rev = _ask(llm, {"mode": "revise", "goal": goal, "completed": completed,
                         "failed_task": task, "error": res["answer"], "remaining": queue})
        queue = list(rev["tasks"])
        versions.append({"version": replans, "tasks": list(queue), "reason": rev.get("reason", ""),
                         "triggered_by": task})
        log.info("[PLAN REVISED v%d] %s (reason: %s)", replans, queue, rev.get("reason"))
    out = {"planner_id": pid, "goal": goal, "status": status, "plan_versions": versions,
           "executed": executed, "completed": completed}
    path = pathlib.Path(memory._traces_dir()) / f"planner_{pid}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    log.info("[PLANNER DONE] status=%s trace=%s", status, path)
    return out


if __name__ == "__main__":
    g = " ".join(sys.argv[1:]) or "DEMO:plan word count then arithmetic"
    r = run_planned(g)
    print(json.dumps({k: r[k] for k in ("status", "plan_versions", "completed")}, indent=2))
