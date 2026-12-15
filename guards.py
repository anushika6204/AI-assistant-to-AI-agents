"""Task 5 - guardrails: retry+backoff, per-tool timeout, schema check, confirmation."""
import concurrent.futures as cf
import functools
import logging
import os
import sys
import time
from typing import Any, Callable

log = logging.getLogger("agent")


def with_retry(attempts: int = 3, base: float = 0.8):
    """Retry with exponential backoff (base * 2**i). Re-raises after the last attempt."""
    def deco(fn: Callable):
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            for i in range(attempts):
                try:
                    return fn(*a, **kw)
                except Exception as exc:
                    if i == attempts - 1:
                        log.error("[RETRY] attempt %d/%d failed (%s: %s); giving up",
                                  i + 1, attempts, type(exc).__name__, exc)
                        raise
                    wait = base * 2 ** i
                    log.warning("[RETRY] attempt %d/%d failed (%s: %s); sleeping %.2fs",
                                i + 1, attempts, type(exc).__name__, exc, wait)
                    time.sleep(wait)
        return wrapper
    return deco


def call_with_timeout(fn: Callable, kwargs: dict, seconds: float = 5.0) -> str:
    """Run fn(**kwargs) with a deadline.

    NOTE: do NOT use `with ThreadPoolExecutor()` here - its __exit__ calls shutdown(wait=True)
    and would block until the hung call finishes, defeating the timeout. We shut down with
    wait=False instead. (Threads cannot be killed; use a subprocess for truly hostile tools.)
    """
    pool = cf.ThreadPoolExecutor(max_workers=1)
    try:
        return str(pool.submit(fn, **kwargs).result(timeout=seconds))
    except cf.TimeoutError:
        log.error("[TIMEOUT] tool %s exceeded %.2fs; abandoning call", getattr(fn, "__name__", fn), seconds)
        return f"timeout after {seconds}s"
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def validate_args(name: str, spec: dict[str, Any], args: Any) -> str | None:
    """Return an error string if args violate the tool schema, else None."""
    if not isinstance(args, dict):
        err = f"args must be an object, got {type(args).__name__}"
    else:
        types = spec.get("types", {})
        missing = [a for a in spec["args"] if a not in args]
        extra = [a for a in args if a not in spec["args"]]
        def bad_type(a: str) -> bool:
            want = types.get(a, str)
            v = args[a]
            return not isinstance(v, want) or (isinstance(v, bool) and want is not bool)

        wrong = [f"{a} must be {types.get(a, str).__name__}" for a in spec["args"]
                 if a in args and bad_type(a)]
        parts = []
        if missing:
            parts.append(f"missing {missing}")
        if extra:
            parts.append(f"unexpected {extra}")
        if wrong:
            parts.append("; ".join(wrong))
        err = ", ".join(parts) or None
    if err:
        log.warning("[SCHEMA] rejected %s args=%r -> %s", name, args, err)
    return err


def confirm(prompt: str) -> bool:
    """Ask the human to approve a write/delete. Non-interactive default is DENY.
    Set AGENT_APPROVE=yes|no to answer without a TTY (used by demos and CI)."""
    log.warning("[CONFIRM] approval required: %s", prompt)
    ans = os.environ.get("AGENT_APPROVE")
    if ans is None:
        ans = input("approve? [y/N] ") if sys.stdin.isatty() else "no"
    ok = ans.strip().lower() in {"y", "yes", "1", "true"}
    log.warning("[CONFIRM] user answer=%r -> %s", ans, "APPROVED" if ok else "DENIED")
    return ok
