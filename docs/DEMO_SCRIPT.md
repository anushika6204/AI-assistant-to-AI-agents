# Loom/YouTube demo script (~6-8 min)
1. (0:30) Repo tour: files vs the six tasks; show `git log --oneline` (one commit per task).
2. (0:45) Task 1: `python assistant.py` - it cannot know. Name the missing capability: tools + loop.
3. (1:00) Task 2: `python tools.py`, `pytest -q` (calculator `2**10` ok, injection rejected, path escape denied).
4. (1:30) Task 3: `python agent.py` - narrate thought -> action -> observation; then the `unsolvable` goal hitting MAX_STEPS.
5. (1:00) Task 4: transcript A, then a NEW terminal for transcript B recalling the deadline; open `memory.json` and a `traces/run_*.json`; run `python -m tracing <file>`.
6. (1:30) Task 5: `python demo_guards.py`; open each file in `evidence/guards/` and point at the tag ([RETRY], [TIMEOUT], [SCHEMA], [CONFIRM], [STEP_LIMIT]); show the secret scan.
7. (1:00) Task 6: `python scenario_expense.py` - approve the write prompt live; open `report.md`; mention the thousands-separator failure trace.
8. (0:45) Stretch: `python planner.py` - show `[PLAN REVISED v1]`.
9. (0:30) Reflection: limitations (threads, mock vs real model), next steps. State which backend the video used.
