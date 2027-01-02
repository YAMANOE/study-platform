"""One tiny real call to the model the settings name, through the backend's own adapter. DEVELOPMENT ONLY.

Run it from ``backend/``, with the settings of the API it is meant for:

    python -m scripts.model_check

The question is fixed and harmless, and nothing of a student is in it. It costs a small part of a cent, and it is not
written into S12, whose record is of students' questions. The key is never printed.
"""

import asyncio
import sys
from pathlib import Path

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from src.infrastructure.config.settings import settings  # noqa: E402
from src.modules.s01_identity.contact.senders import in_development  # noqa: E402
from src.modules.s12_agent_ops.exceptions import ModelUnavailableError  # noqa: E402
from src.modules.s12_agent_ops.model.choose import chosen_model  # noqa: E402
from src.modules.s12_agent_ops.model.port import Model, ModelError, Prompt, Turn, cost_micros  # noqa: E402

PROMPT = Prompt([Turn("system", "Answer with one word."), Turn("user", "Say: ready")], max_output_tokens=20)

AGAIN = "wait a minute, then run the same command again."
WHY = {
    "key_refused": (
        "the provider refused the key. It is wrong, was deleted, or may not use this.",
        "make a new key at https://platform.claude.com, then run: bash scripts/run-local.sh key",
    ),
    "no_credit": (
        "the key is right, but the account has no credit left or reached its spending limit.",
        "look at Billing and Limits at https://platform.claude.com, then run the same command again.",
    ),
    "model_not_found": (
        f"the provider does not know the model {settings.MODEL_NAME}, or this account may not use it.",
        "choose the other one: bash scripts/run-local.sh key --model sonnet   (or --model haiku)",
    ),
    "provider_busy": ("the key is right, but this account sent too many requests just now.", AGAIN),
    "provider_overloaded": ("the provider is overloaded now. It says nothing about your key.", AGAIN),
    "provider_error": ("the provider had an error of its own. It says nothing about your key.", AGAIN),
    "timeout": ("no answer came in time. The network is slow, or the provider is.", AGAIN),
    "connection_lost": (
        "the provider could not be reached. It says nothing about your key.",
        "check the internet, and any VPN or company network, then run the same command again.",
    ),
    "empty_answer": ("the provider took the key and answered nothing.", AGAIN),
}


def problem(error: ModelError) -> str:
    """What to print for a call that failed, in two lines."""
    what, fix = WHY.get(
        error.kind, (f"the provider refused the request ({error.kind}).", "send these lines to Claude. No key is in them.")
    )
    said = f" It said: {' '.join(error.detail.split())[:300]}" if error.detail else ""

    return f"PROBLEM: {what}{said}\nFIX: {fix}"


async def check(model: Model) -> str:
    """Answers the line to print.

    Raises:
        ModelError: The model gave no answer.
    """
    usage = None
    async for piece in model.answer(PROMPT):
        usage = piece.usage or usage
    if usage is None:
        raise ModelError("empty_answer", temporary=False)
    cost = cost_micros(model, usage) / 1_000_000

    return (
        f"OK: {model.adapter} answered with the model {model.name}"
        f" ({usage.input_tokens} tokens in, {usage.output_tokens} out, about ${cost:.6f})."
    )


async def main() -> None:
    if not in_development():
        print(f"Refused: ENVIRONMENT is {settings.ENVIRONMENT.value}. This is for development only.", file=sys.stderr)
        raise SystemExit(1)
    try:
        async with asyncio.timeout(settings.MODEL_TOTAL_SECONDS):
            print(await check(chosen_model()))
    except ModelUnavailableError as error:
        print(f"PROBLEM: no model is set up: {error}\nFIX: run: bash scripts/run-local.sh key", file=sys.stderr)
        raise SystemExit(1) from None
    except TimeoutError:
        print(problem(ModelError("timeout", temporary=True)), file=sys.stderr)
        raise SystemExit(1) from None
    except ModelError as error:
        print(problem(error), file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    asyncio.run(main())
