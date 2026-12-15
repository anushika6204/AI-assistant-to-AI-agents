#!/usr/bin/env bash
# Regenerates ALL execution evidence into evidence/ and traces/.
#   LLM_BACKEND=mock   ./scripts/run_all.sh   # offline (default when no OPENAI_API_KEY)
#   LLM_BACKEND=openai ./scripts/run_all.sh   # real model: use this for your final submission evidence
set -u
cd "$(dirname "$0")/.."
E=evidence; mkdir -p $E traces logs
rm -f memory.json report.md traces/run_*.json traces/planner_*.json
echo "backend: ${LLM_BACKEND:-auto}" | tee $E/00_backend.txt

echo "== Task 1: stateless baseline ==";           python assistant.py 2>&1 | tee $E/task1_assistant_output.txt
echo "== Task 2: tools + unit tests ==";            { python tools.py; echo; python -m pytest -q tests -k "calculator or sandbox or schema or word_count"; } 2>&1 | tee $E/task2_tools_and_tests.txt
echo "== Task 3: agent loop (>=2 tool calls) ==";   python agent.py 2>&1 | tee $E/task3_agent_trace.txt
echo "== Task 3: unsolvable goal hits MAX_STEPS =="; python agent.py "unsolvable: find the secret file" --max-steps 5 2>&1 | tee $E/task3_step_limit.txt
echo "== Task 4: transcript A (new process #1) =="; python agent.py "Remember that my project deadline is 2026-03-31." 2>&1 | tee $E/task4_transcript_A.txt
echo "== Task 4: transcript B (new process #2) =="; python agent.py "What is my project deadline?" 2>&1 | tee $E/task4_transcript_B.txt
cp memory.json $E/task4_memory.json
echo "== Task 5: guardrail demos ==";               python demo_guards.py 2>&1 | tee $E/task5_guards_console.txt
echo "== Task 6: scenario A (expense triage) ==";   python scenario_expense.py --approve yes 2>&1 | tee $E/task6_scenario_run.txt
echo "== Stretch: planner + executor ==";           python planner.py 2>&1 | tee $E/stretch_planner.txt
echo "== Full test suite ==";                       python -m pytest -q 2>&1 | tee $E/pytest_full.txt
echo "== Secret scan ==";                           bash scripts/check_secrets.sh | tee $E/secret_scan.txt
echo "traces:"; ls traces
