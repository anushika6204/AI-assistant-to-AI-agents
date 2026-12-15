# From AI Assistants to AI Agents - Topic 1 Hands-On Assessment

A single project that climbs the five levels (L0 -> L3, plus the L4 stretch): a stateless assistant becomes a
tool-using agent with a Reason -> Act -> Observe loop, persistent memory, guardrails, full traces and a real-world scenario.

> **Evidence status - read before submitting.** The traces and logs committed under `evidence/` and `traces/` were
> generated with `LLM_BACKEND=mock`, a deterministic rule-based *test double* (`mock_llm.py`), because they were
> produced without an API key. They prove the loop, tools, memory and guardrails work end to end, but the "model"
> decisions are scripted. **Before you submit, regenerate with a real model** (`OPENAI_API_KEY=... LLM_BACKEND=openai ./scripts/run_all.sh`),
> commit the new `evidence/` + `traces/`, and replace the mock Task 1 output.

## Layout
| File | Task | Purpose |
|---|---|---|
| `assistant.py` | 1 | L0 stateless baseline (control experiment) |
| `tools.py` | 2 | 8 tools with typed schemas; AST calculator; workspace sandbox |
| `agent.py` | 3 | Reason -> Act -> Observe loop, strict JSON, step limit, snapshots |
| `memory.py` | 4 | `remember`/`recall` JSON store + per-run `traces/run_<id>.json` snapshots |
| `guards.py` | 5 | retry+backoff, per-tool timeout, schema check, confirmation |
| `scenario_expense.py`, `data/receipts/` | 6 | Scenario A: expense triage -> `report.md` |
| `planner.py` | Stretch | Planner + executor with plan revision after a failed task |
| `llm.py`, `mock_llm.py` | - | Backend switch (OpenAI / offline mock). Keys read from env only |
| `tests/test_all.py` | - | 21 tests (`pytest`) |
| `demo_guards.py`, `scripts/` | 5 | Break the agent on purpose and capture each control firing |

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export OPENAI_API_KEY=...          # never commit this; see .env.example
export LLM_BACKEND=openai          # or mock for offline runs (default when no key)
export MODEL=gpt-4o-mini           # optional
```

## How to run each task
```bash
python assistant.py                                  # Task 1
python tools.py && pytest -q tests                   # Task 2 (describe_tools + unit tests)
python agent.py                                      # Task 3 (notes.txt goal)
python agent.py "unsolvable: find the secret file" --max-steps 5      # Task 3 step limit
python agent.py "Remember that my project deadline is 2026-03-31."    # Task 4 transcript A
python agent.py "What is my project deadline?"                        # Task 4 transcript B (new process)
python demo_guards.py                                # Task 5 (six controls + bonus)
python scenario_expense.py --approve yes             # Task 6 (writes report.md)
python planner.py                                    # Stretch
python -m tracing traces/run_<id>.json               # replay any trace
./scripts/run_all.sh                                 # everything, regenerates evidence/
```
Write/delete tools ask for approval on the terminal; non-interactive runs **deny by default**
(`--approve yes` / `AGENT_APPROVE=yes` answers for demos).

## Task 1 - Stateless baseline
Output: `evidence/task1_assistant_output.txt`. **Missing capabilities:** the assistant has no *tools*, so it cannot
open `notes.txt`, and no *loop*, so it cannot take an action and look at the result before answering. (It also has
no state, but state is not what blocks this particular question.)

## Task 2 - Tools (`describe_tools()` output)
```
- read_file(path): Read a UTF-8 text file inside the workspace.
- list_files(path): List file names in a workspace directory.
- word_count(text): Count whitespace-separated words in the given text.
- calculator(expression): Evaluate an arithmetic expression safely (+ - * / ** % //).
- remember(key, value): Store a durable fact in long-term memory.
- recall(key): Read a durable fact from long-term memory.
- write_file(path, content): Write a text file inside the workspace (requires user approval).
- delete_file(path): Delete a file inside the workspace (requires user approval).
```
Tests (`tests/test_all.py`): `calculator('2**10') == '1024'`; `calculator("__import__('os')")` raises `ValueError`;
plus exponent-bomb (`9**9**9`), division by zero, path-escape (`../../etc/passwd`, `/etc/passwd`) and schema tests.

## Task 3 - Agent loop
Trace: `evidence/task3_agent_trace.txt` (read_file -> calculator -> final, total 1235). Step limit proof:
`evidence/task3_step_limit.txt` ends with `[STEP_LIMIT] reached MAX_STEPS=5`.

**Task 1 vs Task 3 (same data, different system).** Asked about `notes.txt`, the stateless assistant can only
apologise or guess, because the file is not in its prompt and it has no way to fetch it. The agent solves the
equivalent goal because the loop lets the model choose `read_file`, receive the real text as an observation,
choose `calculator`/`word_count`, receive a computed result, and only then emit `final`. The answer is grounded in
tool output rather than generated from priors, each step is inspectable in the trace, and the termination condition
(`final` or `MAX_STEPS`) means it can neither stall nor run forever.

## Task 4 - Memory and state
Short-term = `history` for the run. Long-term = `memory.json` written atomically by `remember`, read by `recall`.
Every run is snapshotted to `traces/run_<id>.json` (history + structured trace + metadata) and can be replayed with
`python -m tracing <file>`. Transcript A / B (separate processes): `evidence/task4_transcript_A.txt`, `..._B.txt`.

## Task 5 - Guardrails (evidence in `evidence/guards/`)
| Control | Where | Evidence log |
|---|---|---|
| Step limit | `agent.run(max_steps)` | `1_step_limit.log` (`[STEP_LIMIT]`) |
| Timeout | `guards.call_with_timeout` | `2_timeout.log` (`[TIMEOUT]`; run returns in 0.5s though tool sleeps 3s) |
| Retry + backoff | `guards.with_retry` on every model call | `3_retry_backoff.log` (`[RETRY] 1/3, 2/3`, then give-up case) |
| Schema check | `guards.validate_args` | `4_schema_check.log` (`[SCHEMA]` missing / wrong type; unknown tool; injection) |
| Confirmation | `guards.confirm` for `write_file`/`delete_file` | `5_confirmation.log` (prompt, denied, approved) |
| Secret hygiene | env-only keys | `6_secret_hygiene.log` / `secret_scan.txt` (grep, no matches) |
| Bonus: bad JSON | `parse_decision` | `7_bad_json_recovery.log` |

## Task 6 - Scenario A (expense triage)
`scenario_expense.py` -> agent lists 9 receipts, reads each, totals per category with the calculator, flags receipts
over 500, and writes `report.md` through the approval-gated `write_file`. Artefact: `report.md`.
Trace: `evidence/task6_scenario_run.txt` and `traces/run_*.json`.

**Failure case I hit and the fix.** A receipt with `Total: 1,020.00` produced the calculator expression
`642.50+38.20+1,020.00`, which the AST evaluator (correctly) rejected. The next step then spliced the *error text*
into the grand-total expression, and the run died with `model_error`. Saved as
`traces/failure_expense_thousands_separator.json`. Fixes: (1) normalise amounts (strip `,`/currency) before building
expressions; (2) the calculator now returns an actionable error ("use plain numbers..."); (3) the policy stops if any
read/calc observation is an error instead of feeding it onward. Other bugs found by reading the evidence:
the starter `call_with_timeout` used `with ThreadPoolExecutor`, whose exit waits for the hung call and so defeats the
timeout (fixed with `shutdown(wait=False)`); the starter `startswith(cwd)` sandbox check accepts sibling directories like
`/work/proj-evil` (fixed with `Path.is_relative_to`); a bad-JSON feedback message used the `Observation:` prefix and
was mistaken for a tool result (now `Format error (not a tool result)`); and a list-aliasing bug in `planner.py`
corrupted plan history.

## Stretch - planner + executor
`python planner.py` (trace `traces/planner_<id>.json`, `evidence/stretch_planner.txt`): task 1 fails (`missing_notes.txt`),
the planner revises the remaining plan (`[PLAN REVISED v1]`) to fall back to `notes.txt`, and execution continues.

## Reflection (~300 words) - rewrite in your own words after your real-model run
The central lesson is that an agent is not a smarter model; it is a model inside a control loop. The Task 1 assistant
failed because nothing connected its words to the world. Adding tools fixed capability, but only the loop turned a
single guess into a sequence of grounded decisions: each observation changes what the model does next, and the
termination condition decides when that stops. Making the model emit one strict JSON object per step kept the
interface simple and parseable, and treating parse failures as feedback rather than crashes made the loop resilient.

Memory split cleanly into two problems. Short-term memory is just the history list, which must include every
observation or the agent repeats itself. Long-term memory has to outlive the process, so it lives in a file and is
reached only through tools, which keeps the model's access explicit and auditable.

Robustness took more effort than the happy path. Most of my real bugs were in the guardrails and glue, not the model
logic: a timeout that did not actually time out, a sandbox check that a sibling directory could bypass, error text
leaking into later tool arguments, and a feedback message mistaken for an observation. Reading the traces, not the
code, is what exposed them, which is why structured traces and snapshots are worth building first. Safety controls
(approval for writes, an AST calculator with an exponent cap, a workspace sandbox, deny-by-default when no human is
present) bound the damage when the model is wrong, which it eventually will be.

Limitations: threads cannot be killed, so a hung tool keeps running after its timeout (a subprocess would fix that);
the offline evidence uses a scripted model, so real-model variability (malformed JSON, repeated calls, looping) still
needs to be observed; and the step limit is a blunt instrument with no cost or loop-similarity detection. Next steps:
tool-call loop detection, token budgets, and richer re-planning.

## Deployment
* **GitHub:** see `DEPLOY.md` (3 commands). CI (`.github/workflows/ci.yml`) runs the tests and the offline demo on every push.
* **Container:** `docker build -t agent-topic1 . && docker run --rm -e OPENAI_API_KEY -e LLM_BACKEND=openai agent-topic1 python agent.py`
* **Demo video:** follow `docs/DEMO_SCRIPT.md`.
