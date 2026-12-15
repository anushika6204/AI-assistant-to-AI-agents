import json
import pathlib
import time

import pytest

import agent
import guards
import memory
import planner
import tools
from mock_llm import MockLLM

mock = MockLLM()


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    (tmp_path / "notes.txt").write_text(pathlib.Path(__file__).parent.parent.joinpath("notes.txt").read_text())
    monkeypatch.setenv("AGENT_WORKSPACE", str(tmp_path))
    monkeypatch.setenv("AGENT_MEMORY_PATH", str(tmp_path / "memory.json"))
    monkeypatch.setenv("AGENT_TRACES_DIR", str(tmp_path / "traces"))
    monkeypatch.setenv("LLM_BACKEND", "mock")
    monkeypatch.delenv("AGENT_APPROVE", raising=False)
    return tmp_path


# ---- Task 2 ----
def test_calculator_power():
    assert tools.calculator("2**10") == "1024"


def test_calculator_rejects_injection():
    with pytest.raises(ValueError):
        tools.calculator("__import__('os')")


def test_calculator_blocks_exponent_bomb_and_division():
    with pytest.raises(ValueError):
        tools.calculator("9**9**9")
    with pytest.raises(ZeroDivisionError):
        tools.calculator("1/0")


def test_read_file_sandbox(sandbox):
    assert "denied" in tools.read_file("../../etc/passwd")
    assert "denied" in tools.read_file("/etc/passwd")
    assert "Atlas" in tools.read_file("notes.txt")


def test_word_count():
    assert tools.word_count("a b  c\nd") == "4"


def test_tools_have_required_schema():
    for name, t in tools.TOOLS.items():
        assert t["desc"] and t["args"] and callable(t["fn"]), name
    assert len(tools.TOOLS) >= 3
    assert {s["function"]["name"] for s in tools.json_schemas()} == set(tools.TOOLS)


# ---- Task 3 ----
def test_agent_sums_numbers_with_two_tools():
    r = agent.run("Read notes.txt, sum every number in it, report the total.", llm=mock, retry_base=0)
    assert r["status"] == "final" and "1235" in r["answer"]
    assert [s["action"] for s in r["trace"][:2]] == ["read_file", "calculator"]


def test_step_limit_terminates():
    r = agent.run("unsolvable goal", llm=mock, max_steps=3, retry_base=0)
    assert r["status"] == "step_limit" and r["steps"] == 3
    assert r["trace"][-1]["event"] == "step_limit"


# ---- Task 4 ----
def test_memory_persists_across_runs():
    agent.run("Remember that my project deadline is 2026-03-31.", llm=mock)
    assert memory.recall("project_deadline") == "2026-03-31"
    r = agent.run("What is my project deadline?", llm=mock)
    assert "2026-03-31" in r["answer"]


def test_snapshot_written(sandbox):
    r = agent.run("How many words are in notes.txt?", llm=mock)
    data = json.loads((sandbox / "traces" / f"run_{r['run_id']}.json").read_text())
    assert data["meta"]["status"] == "final" and data["history"] and data["trace"]


# ---- Task 5 ----
def test_timeout_does_not_block():
    t0 = time.perf_counter()
    out = guards.call_with_timeout(lambda: time.sleep(2), {}, 0.2)
    assert out.startswith("timeout") and time.perf_counter() - t0 < 1.0


def test_retry_backoff_then_success():
    calls = []

    @guards.with_retry(attempts=3, base=0)
    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError("x")
        return "ok"
    assert flaky() == "ok" and len(calls) == 3


def test_retry_gives_up():
    @guards.with_retry(attempts=2, base=0)
    def bad():
        raise RuntimeError("down")
    with pytest.raises(RuntimeError):
        bad()


def test_schema_rejections():
    spec = tools.TOOLS["read_file"]
    assert "missing" in guards.validate_args("read_file", spec, {})
    assert "must be str" in guards.validate_args("read_file", spec, {"path": 1})
    assert "unexpected" in guards.validate_args("read_file", spec, {"path": "a", "x": 1})
    assert guards.validate_args("read_file", spec, {"path": "a"}) is None


def test_schema_demo_run_survives_every_bad_call():
    r = agent.run("DEMO:schema", llm=mock, retry_base=0)
    obs = [s["observation"] for s in r["trace"] if s.get("action")]
    assert r["status"] == "final" and "1024" in r["answer"]
    assert obs[0].startswith("Rejected") and obs[1].startswith("Unknown tool")
    assert obs[2].startswith("Rejected") and obs[3].startswith("Tool error")


def test_write_denied_without_approval(sandbox):
    r = agent.run("DEMO:confirm", llm=mock)       # no TTY, no AGENT_APPROVE -> deny
    assert "denied" in r["answer"] and not (sandbox / "hello_agent.txt").exists()


def test_write_approved(sandbox, monkeypatch):
    monkeypatch.setenv("AGENT_APPROVE", "yes")
    agent.run("DEMO:confirm", llm=mock)
    assert (sandbox / "hello_agent.txt").read_text() == "written by the agent"


def test_model_failure_is_reported_not_raised():
    class Down:
        name = "down"
        def complete(self, m, json_mode=True): raise ConnectionError("down")
    r = agent.run("x", llm=Down(), retry_base=0)
    assert r["status"] == "model_error"


# ---- Task 6 / stretch ----
def test_expense_scenario(sandbox, monkeypatch):
    import shutil
    shutil.copytree(pathlib.Path(__file__).parent.parent / "data", sandbox / "data")
    monkeypatch.setenv("AGENT_APPROVE", "yes")
    import scenario_expense
    r = agent.run(scenario_expense.GOAL, llm=mock, max_steps=30)
    rep = (sandbox / "report.md").read_text()
    assert r["status"] == "final" and "2694.44" in rep and "09_hotel.txt" in rep


def test_planner_revises_after_failure():
    out = planner.run_planned("DEMO:plan x", llm=mock, retry_base=0)
    assert out["status"] == "done" and len(out["plan_versions"]) == 2
    assert out["executed"][0]["ok"] is False
    assert "notes.txt" in out["plan_versions"][1]["tasks"][0]


def test_malformed_json_recovers_with_correct_answer():
    class MalformedFirst:
        name = "bad-first"
        sent = False
        def complete(self, messages, json_mode=True):
            if not self.sent:
                self.sent = True
                return "Sure, reading now."
            return mock.complete(messages, json_mode)
    r = agent.run("How many words are in notes.txt?", llm=MalformedFirst(), retry_base=0)
    assert r["status"] == "final" and "24 words" in r["answer"]
    assert r["trace"][0]["action"] is None and r["steps"] == 3
