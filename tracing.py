"""Logging setup and trace replay."""
import json
import logging
import pathlib
import sys


def setup_logging(log_file: str = "logs/agent.log") -> logging.Logger:
    logger = logging.getLogger("agent")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S")
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    logger.addHandler(console)
    pathlib.Path(log_file).parent.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.propagate = False
    return logger


def replay(path: str) -> None:
    """Pretty-print a saved run_<id>.json trace step by step."""
    rec = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    m = rec.get("meta", {})
    print(f"RUN {rec['run_id']} | status={m.get('status')} | backend={m.get('backend')}")
    print(f"GOAL: {m.get('goal')}")
    for s in rec["trace"]:
        if "step" in s and s.get("action"):
            print(f"\n[{s['step']}] thought: {s.get('thought')}\n    action: {s['action']} {s.get('args')}"
                  f"\n    observation: {str(s.get('observation', ''))[:200]}")
        else:
            print(f"\n[!] {s.get('event')}: {s.get('message') or s.get('observation')}")
    print(f"\nANSWER: {m.get('answer')}")


if __name__ == "__main__":
    replay(sys.argv[1])
