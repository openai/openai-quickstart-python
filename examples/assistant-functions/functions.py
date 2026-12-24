"""Demonstrate function calling with two local functions and sample data."""

from openai import OpenAI, pydantic_responses_function_tool
from openai.types.responses import ResponseInputParam
from pydantic import BaseModel, Field, ValidationError

from quickstart.api import INSTRUCTIONS, ChatError, answer, append_output, model
from quickstart.cli import run_chat

MAX_REQUESTS = 5


class LocationArgs(BaseModel, extra="forbid", str_strip_whitespace=True):
    location: str = Field(min_length=1, description="City and state")


def get_current_weather(location: str) -> str:
    return f"Sample weather in {location}: 64 degrees Fahrenheit."


def get_nickname(location: str) -> str:
    if location.split(",")[0].strip().casefold() == "chicago":
        return "The Windy City"
    return f"No nickname on file for {location}."


FUNCTIONS = {"getCurrentWeather": get_current_weather, "getNickname": get_nickname}
TOOLS = [
    pydantic_responses_function_tool(
        LocationArgs,
        name="getCurrentWeather",
        description="Get sample weather for a location.",
    ),
    pydantic_responses_function_tool(
        LocationArgs, name="getNickname", description="Look up the nickname of a city."
    ),
]


def reply(client: OpenAI, history: ResponseInputParam) -> str:
    # Bound the loop in case the model repeatedly requests more tools.
    for request_number in range(1, MAX_REQUESTS + 1):
        try:
            response = client.responses.parse(
                model=model(),
                instructions=INSTRUCTIONS,
                input=history,
                tools=TOOLS,
                store=False,
                include=["reasoning.encrypted_content"],
            )
        except ValidationError:
            raise ChatError("Invalid function arguments.") from None
        append_output(history, response)
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return answer(response)

        # Only run tools if we can send their results in a follow-up request.
        if request_number == MAX_REQUESTS:
            break

        # Check the full batch before running any local functions.
        if any(call.name not in FUNCTIONS for call in calls):
            raise ChatError("Unknown function requested.")
        for call in calls:
            args = call.parsed_arguments
            if not isinstance(args, LocationArgs):
                raise ChatError("Invalid function arguments.")
            result = FUNCTIONS[call.name](args.location)
            history.append(
                {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": result,
                }
            )
    raise ChatError("Too many tool requests. Try a simpler question.")


if __name__ == "__main__":
    run_chat(reply)
