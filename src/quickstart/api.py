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

    # Replay complete items, including reasoning, message phases and tool calls.
    items = [item.to_dict() for item in response.output]
    history.extend(cast(ResponseInputParam, items))


def answer(response: Response) -> str:
    if response.output_text:
        return response.output_text
    for item in response.output:
        if item.type == "message":
            for part in item.content:
                if part.type == "refusal":
                    return part.refusal
    raise ChatError("The model returned no text. Try a different prompt.")
