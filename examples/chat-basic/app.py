"""Stream one answer per POST, using one JSON object per line in the browser."""

import json
from collections.abc import Iterator

from flask import Response
from openai import OpenAIError

from quickstart import api
from quickstart.web import Chat, create_app, current_chat, required_string

app = create_app(with_files=False)


def stream_reply(state: Chat, message: str) -> Iterator[str]:
    turn = state.history.copy()
    turn.append({"role": "user", "content": message})
    with (
        api.create_client() as client,
        client.responses.create(
            model=api.model(),
            instructions=api.INSTRUCTIONS,
            input=turn,
            store=False,
            include=["reasoning.encrypted_content"],
            stream=True,
        ) as events,
    ):
        # Keep progress messages in history, but stream only the answer.
        commentary = set()
        for event in events:
            if event.type == "response.output_item.added":
                if event.item.type == "message" and event.item.phase == "commentary":
                    commentary.add(event.output_index)
            elif (
                event.type == "response.output_text.delta"
                or event.type == "response.refusal.delta"
            ):
                if event.output_index not in commentary:
                    yield json.dumps({"delta": event.delta}) + "\n"
            elif event.type == "response.completed":
                api.append_output(turn, event.response)
                text = api.answer(event.response)
                state.save(turn, message, text)
                yield json.dumps({"done": text}) + "\n"
                return
            elif event.type in ("response.failed", "response.incomplete", "error"):
                break
    raise api.ChatError("Response interrupted. Please try again.")


@app.post("/chat")
def chat():
    message = required_string("message")
    state = current_chat()

    def generate() -> Iterator[str]:
        # Once streaming starts, report errors in the stream itself.
        with state.lock:
            try:
                yield from stream_reply(state, message)
            except api.ChatError as error:
                yield json.dumps({"error": str(error)}) + "\n"
            except OpenAIError as error:
                yield json.dumps({"error": api.request_error(error)}) + "\n"

    return Response(generate(), mimetype="application/x-ndjson")


if __name__ == "__main__":
    app.run()
