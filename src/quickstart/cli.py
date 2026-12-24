from collections.abc import Callable

from openai import OpenAI, OpenAIError
from openai.types.responses import ResponseInputParam

from quickstart.api import ChatError, create_client, request_error


def run_chat(reply: Callable[[OpenAI, ResponseInputParam], str]) -> None:
    try:
        client = create_client()
    except ChatError as error:
        raise SystemExit(str(error)) from None

    history: ResponseInputParam = []
    with client:
        while True:
            try:
                message = input("Enter your message: ").strip()
                if message.lower() == "exit":
                    return
                if not message:
                    continue

                # Leave the conversation unchanged if a request or tool fails.
                turn = history.copy()
                turn.append({"role": "user", "content": message})
                text = reply(client, turn)
                history = turn
                print("Response:", text)
            except (EOFError, KeyboardInterrupt):
                return
            except ChatError as error:
                print("Error:", error)
            except OpenAIError as error:
                print(request_error(error))
