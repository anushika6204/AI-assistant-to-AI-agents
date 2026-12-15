"""Task 2 - tools with typed schemas. The calculator uses an AST evaluator, never eval()."""
import ast
import operator
import os
import pathlib
from typing import Any, Callable

import memory

MAX_READ = 4000
_MAX_EXPR_LEN = 200
_MAX_EXPONENT = 100  # blocks 9**9**9 style CPU/RAM bombs


# ---------- workspace sandbox ----------
def workspace() -> pathlib.Path:
    return pathlib.Path(os.environ.get("AGENT_WORKSPACE") or pathlib.Path.cwd()).resolve()


def _safe_path(path: str) -> pathlib.Path | None:
    """Resolve inside the workspace; None if it escapes (../, absolute paths, symlinks)."""
    root = workspace()
    p = (root / path).resolve()
    return p if p == root or p.is_relative_to(root) else None


# ---------- safe calculator ----------
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
        ast.FloorDiv: operator.floordiv}
_UN = {ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > _MAX_EXPONENT:
            raise ValueError("exponent too large")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
        return _UN[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported expression")


def calculator(expression: str) -> str:
    if len(expression) > _MAX_EXPR_LEN:
        raise ValueError("expression too long")
    try:
        return str(_eval(ast.parse(expression.strip(), mode="eval").body))
    except (SyntaxError, ValueError) as exc:
        raise ValueError(f"{exc}. Use plain numbers and operators only "
                         "(no thousands separators, currency symbols or names).") from None


# ---------- file tools ----------
def read_file(path: str) -> str:
    p = _safe_path(path)
    if p is None:
        return "denied: path outside workspace"
    if not p.is_file():
        raise FileNotFoundError(path)
    return p.read_text(encoding="utf-8")[:MAX_READ]


def list_files(path: str) -> str:
    p = _safe_path(path)
    if p is None:
        return "denied: path outside workspace"
    if not p.is_dir():
        raise NotADirectoryError(path)
    return "\n".join(sorted(c.name for c in p.iterdir() if c.is_file()))


def write_file(path: str, content: str) -> str:
    p = _safe_path(path)
    if p is None:
        return "denied: path outside workspace"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return f"wrote {len(content)} chars to {path}"


def delete_file(path: str) -> str:
    p = _safe_path(path)
    if p is None:
        return "denied: path outside workspace"
    if not p.is_file():
        raise FileNotFoundError(path)
    p.unlink()
    return f"deleted {path}"


def word_count(text: str) -> str:
    return str(len(text.split()))


# ---------- registry ----------
# args = required keys, types = expected Python type per key, dangerous = needs user approval
TOOLS: dict[str, dict[str, Any]] = {
    "read_file": {"fn": read_file, "args": ["path"], "types": {"path": str},
                  "desc": "Read a UTF-8 text file inside the workspace."},
    "list_files": {"fn": list_files, "args": ["path"], "types": {"path": str},
                   "desc": "List file names in a workspace directory."},
    "word_count": {"fn": word_count, "args": ["text"], "types": {"text": str},
                   "desc": "Count whitespace-separated words in the given text."},
    "calculator": {"fn": calculator, "args": ["expression"], "types": {"expression": str},
                   "desc": "Evaluate an arithmetic expression safely (+ - * / ** % //)."},
    "remember": {"fn": memory.remember, "args": ["key", "value"],
                 "types": {"key": str, "value": str},
                 "desc": "Store a durable fact in long-term memory."},
    "recall": {"fn": memory.recall, "args": ["key"], "types": {"key": str},
               "desc": "Read a durable fact from long-term memory."},
    "write_file": {"fn": write_file, "args": ["path", "content"],
                   "types": {"path": str, "content": str}, "dangerous": True,
                   "desc": "Write a text file inside the workspace (requires user approval)."},
    "delete_file": {"fn": delete_file, "args": ["path"], "types": {"path": str},
                    "dangerous": True,
                    "desc": "Delete a file inside the workspace (requires user approval)."},
}


def describe_tools(tools: dict[str, dict[str, Any]] | None = None) -> str:
    tools = TOOLS if tools is None else tools
    return "\n".join(f"- {n}({', '.join(t['args'])}): {t['desc']}" for n, t in tools.items())


def json_schemas(tools: dict[str, dict[str, Any]] | None = None) -> list[dict]:
    """Same registry exported as OpenAI function-calling schemas (for L2 comparisons)."""
    tools = TOOLS if tools is None else tools
    js = {str: "string", int: "integer", float: "number", bool: "boolean"}
    return [{"type": "function", "function": {
        "name": n, "description": t["desc"],
        "parameters": {"type": "object", "required": t["args"], "additionalProperties": False,
                       "properties": {a: {"type": js[t["types"].get(a, str)]} for a in t["args"]}}}}
            for n, t in tools.items()]


if __name__ == "__main__":
    print(describe_tools())
