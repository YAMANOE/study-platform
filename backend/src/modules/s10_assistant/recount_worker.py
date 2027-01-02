"""The process that works a formula out again. ``recount`` starts it, asks it one line at a time, and ends it when it is slow.

It is given no setting and no secret of the program, and no more memory than it needs. It ends when its input closes.
"""

import json
import resource
import sys

from ..s06_content_prep.worked_solution import Solution, Verdict

MEMORY_BYTES = 1024 * 1024 * 1024


def follows(formula: str, given: str, before: list[str]) -> bool:
    line, earlier = f"${formula}$", [f"${one}$" for one in before]
    solution = Solution([given, *earlier, line])
    solution.give(given)
    for one in earlier:
        solution.follow("before", one)
    found = solution.follow("line", line)

    # With a reason it holds only for values the checker chose itself, which proves nothing of this question.
    return found.verdict is Verdict.HOLDS and found.claims > 0 and not found.reason


def main() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    # What is slow to load is loaded before it says that it is ready.
    follows("1+1=2", "", [])
    print("ready", flush=True)
    for asked in sys.stdin:
        job = json.loads(asked)
        try:
            held = any(follows(job["formula"], text, job["before"]) for text in job["given"])
        except (MemoryError, RecursionError, ArithmeticError, ValueError, TypeError):
            held = False
        print("holds" if held else "no", flush=True)


if __name__ == "__main__":
    main()
