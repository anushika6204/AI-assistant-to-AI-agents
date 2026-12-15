"""Task 1 - L0 stateless assistant: one prompt in, one completion out. No state, no tools, no loop."""
from llm import get_llm

SYSTEM = "You are a helpful assistant. You have no tools."


def ask(question: str) -> str:
    return get_llm().complete(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
        json_mode=False,
    )


if __name__ == "__main__":
    print(ask("How many words are in the file notes.txt?"))
