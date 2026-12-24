"""Small helpers shared by the Responses API examples."""

import os
from typing import cast

from openai import AuthenticationError, OpenAI, OpenAIError, RateLimitError
from openai.types.responses import Response, ResponseInputParam

DEFAULT_MODEL = "gpt-6.3-astra"
INSTRUCTIONS = "You are a helpful assistant."


class ChatError(Exception):
    """An error that is safe to display to the user."""


def model() -> str:
    return os.getenv("OPENAI_MODEL", "").strip() or DEFAULT_MODEL


def request_error(error: OpenAIError) -> str:
    # API errors can contain private input or credentials.
    if isinstance(error, AuthenticationError):
        return "Authentication failed. Check OPENAI_API_KEY."
    if isinstance(error, RateLimitError):
        return "Rate limit or quota reached. Check your usage and try again later."
    return f"OpenAI request failed ({type(error).__name__}). Please try again."


def create_client() -> OpenAI:
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise ChatError("Set OPENAI_API_KEY in your environment or .env file.")
    return OpenAI(timeout=90.0, max_retries=1)


def append_output(history: ResponseInputParam, response: Response) -> None:
    if response.status != "completed":
        raise ChatError(f"Response {response.status}. Please try again.")

    # Pass the original items back so the SDK preserves message phases and
    # encrypted reasoning, and omits local fields such as parsed_arguments.
    history.extend(cast(ResponseInputParam, response.output))


def answer(response: Response) -> str:
    # response.output_text also includes intermediate progress messages.
    text = []
    for item in response.output:
        if item.type != "message" or item.phase == "commentary":
            continue
        for part in item.content:
            if part.type == "refusal":
                return part.refusal
            text.append(part.text)
    if not any(text):
        raise ChatError("The model returned no text. Try a different prompt.")
    return "".join(text)
