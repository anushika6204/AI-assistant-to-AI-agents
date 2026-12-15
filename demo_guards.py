"""Task 5 - deliberately break the agent and capture each control firing into evidence/guards/*.log."""
import contextlib
import logging
import os
import pathlib
import subprocess
import time

import agent
from mock_llm import MockLLM
from tools import TOOLS

log = logging.getLogger("agent")
OUT = pathlib.Path("evidence/guards")
OUT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("LLM_BACKEND", "mock")


@contextlib.contextmanager
def capture(name: str):
    h = logging.FileHandler(OUT / f"{name}.log", mode="w", encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    log.addHandler(h)
    print(f"\n===== {name} =====")
    try:
        yield
    finally:
        log.removeHandler(h)
        h.close()


class FlakyLLM:
    """Wraps a model; first `fails` calls raise a network error (simulates outages / 429s)."""
    def __init__(self, inner, fails: int = 2):
        self.inner, self.fails, self.name = inner, fails, f"flaky({inner.name})"

    def complete(self, messages, json_mode=True):
        if self.fails > 0:
            self.fails -= 1
            raise ConnectionError("simulated 503 from model API")
        return self.inner.complete(messages, json_mode)


class MalformedFirstLLM:
    def __init__(self, inner):
        self.inner, self.sent_bad, self.name = inner, False, "malformed-first"

    def complete(self, messages, json_mode=True):
        if not self.sent_bad:
            self.sent_bad = True
            return "Sure! I will read the file now."   # not JSON
        return self.inner.complete(messages, json_mode)


def main() -> None:
    mock = MockLLM()
    with capture("1_step_limit"):
        agent.run("unsolvable: find the secret file", llm=mock, max_steps=4)
    with capture("2_timeout"):
        def hang(seconds: int) -> str:
            time.sleep(seconds)
            return "finished"
        tools = {**TOOLS, "hang": {"fn": hang, "args": ["seconds"], "types": {"seconds": int},
                                   "desc": "Diagnostic: sleep for N seconds."}}
        t0 = time.perf_counter()
        r = agent.run("DEMO:timeout", llm=mock, tools=tools, tool_timeout=0.5)
        log.info("[TIMEOUT] run returned after %.2fs although the tool sleeps 3s", time.perf_counter() - t0)
    with capture("3_retry_backoff"):
        agent.run("How many words are in notes.txt?", llm=FlakyLLM(mock, fails=2), retry_base=0.2)
        log.info("[RETRY] exhausting all retries next (fails=5):")
        agent.run("How many words are in notes.txt?", llm=FlakyLLM(mock, fails=5), retry_base=0.1)
    with capture("4_schema_check"):
        agent.run("DEMO:schema", llm=mock)
    with capture("5_confirmation"):
        os.environ["AGENT_APPROVE"] = "no"
        agent.run("DEMO:confirm", llm=mock)
        os.environ["AGENT_APPROVE"] = "yes"
        agent.run("DEMO:confirm", llm=mock)
        pathlib.Path("hello_agent.txt").unlink(missing_ok=True)
        os.environ.pop("AGENT_APPROVE")
    with capture("6_secret_hygiene"):
        res = subprocess.run(["bash", "scripts/check_secrets.sh"], capture_output=True, text=True)
        print(res.stdout)
        (OUT / "6_secret_hygiene.log").write_text(res.stdout)
    with capture("7_bad_json_recovery"):
        agent.run("How many words are in notes.txt?", llm=MalformedFirstLLM(mock))


if __name__ == "__main__":
    main()
