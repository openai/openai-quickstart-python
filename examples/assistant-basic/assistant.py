from openai import OpenAI
from openai.types.responses import ResponseInputParam

from quickstart.api import INSTRUCTIONS, answer, append_output, model
from quickstart.cli import run_chat


def reply(client: OpenAI, history: ResponseInputParam) -> str:
    response = client.responses.create(
        model=model(),
        instructions=INSTRUCTIONS,
        input=history,
        store=False,
        include=["reasoning.encrypted_content"],
    )
    append_output(history, response)
    return answer(response)


if __name__ == "__main__":
    run_chat(reply)
