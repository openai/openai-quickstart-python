"""Demonstrate function calling with two local functions and sample data."""

import json

from openai import OpenAI
from openai.types.responses import FunctionToolParam, ResponseInputParam

from quickstart.api import INSTRUCTIONS, ChatError, answer, append_output, model
from quickstart.cli import run_chat

MAX_REQUESTS = 5


def location_tool(name: str, description: str) -> FunctionToolParam:
    return {
        "type": "function",
        "name": name,
        "description": description,
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "City and state"}
            },
            "required": ["location"],
            "additionalProperties": False,
        },
    }


TOOLS = [
    location_tool("getCurrentWeather", "Get sample weather for a location."),
    location_tool("getNickname", "Look up the nickname of a city."),
]


def get_current_weather(location: str) -> str:
    return f"Sample weather in {location}: 64 degrees Fahrenheit."


def get_nickname(location: str) -> str:
    if location.split(",")[0].strip().casefold() == "chicago":
        return "The Windy City"
    return f"No nickname on file for {location}."


def call_function(name: str, arguments: str) -> str:
    functions = {"getCurrentWeather": get_current_weather, "getNickname": get_nickname}
    if name not in functions:
        raise ChatError("Unknown function requested.")
    try:
        args = json.loads(arguments)
    except json.JSONDecodeError:
        raise ChatError("Invalid function arguments.") from None
    if not isinstance(args, dict) or set(args) != {"location"}:
        raise ChatError("Expected a location argument.")
    location = args["location"]
    if not isinstance(location, str) or not location.strip():
        raise ChatError("Expected a non-empty location.")
    return functions[name](location.strip())


def reply(client: OpenAI, history: ResponseInputParam) -> str:
    # Bound the loop in case the model repeatedly requests more tools.
    for request_number in range(1, MAX_REQUESTS + 1):
        response = client.responses.create(
            model=model(),
            instructions=INSTRUCTIONS,
            input=history,
            tools=TOOLS,
            store=False,
            include=["reasoning.encrypted_content"],
        )
        append_output(history, response)
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            return answer(response)

        # Only run tools if we can send their results in a follow-up request.
        if request_number == MAX_REQUESTS:
            break

        # Return every result together, matched to the original call ID.
        for call in calls:
            history.append(
                {
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": call_function(call.name, call.arguments),
                }
            )
    raise ChatError("Too many tool requests. Try a simpler question.")


if __name__ == "__main__":
    run_chat(reply)
