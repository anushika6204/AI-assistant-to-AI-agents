"""Task 3 - the agent loop: Reason -> Act -> Observe, with a real termination condition.

Terminates when (a) the model returns action == "final", (b) MAX_STEPS is reached, or
(c) the model API fails after all retries. Every step is traced; every run is snapshotted.
"""
import argparse
import datetime as dt
import json
import os
import time
import uuid
from typing import Any, Callable

import guards
import memory
from llm import LLM, get_llm
from tools import TOOLS, describe_tools
from tracing import setup_logging

log = setup_logging()
MAX_STEPS = 8

SYSTEM_TMPL = """You are an agent. Work step by step toward the user's goal.
Tools:
{tools}
Rules:
- Use a tool only when needed, with every required argument and the right types.
- Use `recall` for facts saved in earlier sessions; use `remember` when asked to store a fact.
- When the goal is done, or cannot be done, reply with action "final" and put the result in
  "answer" (start the answer with FAILED: if you could not finish).
Reply with ONLY one JSON object:
{{"thought": "...", "action": "tool_name|final", "args": {{}}, "answer": "only when action=final"}}"""


def parse_decision(raw: str) -> dict[str, Any]:
    """Strict JSON only (no regex scraping). Raises ValueError if unusable."""
    try:
        d = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON ({exc.msg}). Reply with one JSON object only.") from exc
    if not isinstance(d, dict) or not isinstance(d.get("action"), str):
        raise ValueError('JSON must be an object with a string "action".')
    if not isinstance(d.get("args", {}), dict):
        raise ValueError('"args" must be an object.')
    return d


def execute_tool(decision: dict, tools: dict, confirm_fn: Callable[[str], bool],
                 timeout: float) -> str:
    """Safely dispatch one tool call and return the observation string. Never raises."""
    name, args = decision["action"], decision.get("args") or {}
    spec = tools.get(name)
    if spec is None:
        log.warning("[UNKNOWN_TOOL] model requested %r", name)
        return f"Unknown tool: {name}. Available: {', '.join(tools)}"
    err = guards.validate_args(name, spec, args)
    if err:
        return f"Rejected args for {name}: {err}"
    if spec.get("dangerous") and not confirm_fn(f"Tool '{name}' wants to run with {json.dumps(args)[:200]}. Approve?"):
        return f"denied: user did not approve {name}"
    try:
        return guards.call_with_timeout(spec["fn"], args, timeout)
    except Exception as exc:  # tool bug / bad input must not crash the loop
        log.warning("[TOOL_ERROR] %s: %s: %s", name, type(exc).__name__, exc)
        return f"Tool error: {type(exc).__name__}: {exc}"


def run(goal: str, llm: LLM | None = None, max_steps: int = MAX_STEPS,
        tools: dict | None = None, confirm_fn: Callable[[str], bool] = guards.confirm,
        tool_timeout: float = 5.0, retry_base: float = 0.8,
        run_id: str | None = None, save: bool = True) -> dict:
    llm = llm or get_llm()
    tools = TOOLS if tools is None else tools
    run_id = run_id or f"{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    history: list[dict] = [{"role": "system", "content": SYSTEM_TMPL.format(tools=describe_tools(tools))},
                           {"role": "user", "content": goal}]
    trace: list[dict] = []
    call_model = guards.with_retry(attempts=3, base=retry_base)(llm.complete)
    status, answer = "step_limit", "Step limit reached without a final answer."
    log.info("[RUN %s] goal=%r backend=%s max_steps=%d", run_id, goal, llm.name, max_steps)

    for step in range(1, max_steps + 1):
        t0 = time.perf_counter()
        try:
            raw = call_model(history)                       # REASON
        except Exception as exc:
            status, answer = "model_error", f"Model call failed after retries: {type(exc).__name__}: {exc}"
            trace.append({"step": step, "event": "model_error", "message": answer})
            break
        try:
            decision = parse_decision(raw)
        except ValueError as exc:
            log.warning("[BAD_JSON] step %d: %s", step, exc)
            trace.append({"step": step, "action": None, "observation": f"Invalid model output: {exc}", "raw": raw[:200]})
            history += [{"role": "assistant", "content": raw}, {"role": "user", "content": f"Format error (not a tool result): {exc}"}]
            continue
        entry = {"step": step, "thought": decision.get("thought", ""), "action": decision["action"],
                 "args": decision.get("args", {})}
        trace.append(entry)
        log.info("[STEP %d] thought=%s | action=%s args=%s", step, entry["thought"], entry["action"], entry["args"])
        if decision["action"] == "final":                   # termination condition
            answer, status = str(decision.get("answer", "")), "final"
            entry["observation"] = "(final)"
            break
        observation = execute_tool(decision, tools, confirm_fn, tool_timeout)   # ACT
        entry["observation"] = observation                                      # OBSERVE
        entry["duration_ms"] = round((time.perf_counter() - t0) * 1000)
        log.info("[STEP %d] observation=%s", step, observation[:200])
        history += [{"role": "assistant", "content": raw},
                    {"role": "user", "content": f"Observation: {observation}"}]
    else:
        log.error("[STEP_LIMIT] reached MAX_STEPS=%d without a final answer; halting", max_steps)
        trace.append({"event": "step_limit", "message": f"Halted after {max_steps} steps without final answer"})

    result = {"run_id": run_id, "goal": goal, "status": status, "answer": answer,
              "steps": sum(1 for t in trace if t.get("action")), "trace": trace}
    log.info("[RUN %s] status=%s answer=%s", run_id, status, answer[:200])
    if save:
        path = memory.snapshot(run_id, history, trace, {"goal": goal, "status": status, "answer": answer,
                                                        "backend": llm.name, "max_steps": max_steps})
        log.info("[SNAPSHOT] %s", path)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run the agent on a goal.")
    ap.add_argument("goal", nargs="?", default="Read notes.txt, sum every number in it, report the total.")
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS)
    ap.add_argument("--approve", choices=["yes", "no"], help="auto-answer write/delete confirmations")
    a = ap.parse_args()
    if a.approve:
        os.environ["AGENT_APPROVE"] = a.approve
    out = run(a.goal, max_steps=a.max_steps)
    print(json.dumps({k: out[k] for k in ("run_id", "status", "answer", "steps")}, indent=2))
