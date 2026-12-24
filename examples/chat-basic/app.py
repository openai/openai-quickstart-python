"""Stream an OpenAI response to the browser with server-sent events."""

import json
from collections.abc import Iterator

from flask import Response, abort, jsonify
from openai import OpenAIError

from quickstart import api
from quickstart.web import Chat, create_app, current_chat, required_string

app = create_app(with_files=False)


@app.post("/chat")
def chat():
    message = required_string("message")
    state = current_chat()
    with state.lock:
        if state.pending:
            abort(
                409,
                description="A message is already waiting. Finish or reset the chat.",
            )
        state.pending = message
    return jsonify(success=True)


def event(name: str, text: str) -> str:
    # JSON keeps whitespace and embedded newlines intact across SSE frames.
    return f"event: {name}\ndata: {json.dumps(text)}\n\n"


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
        for item in events:
            if (
                item.type == "response.output_text.delta"
                or item.type == "response.refusal.delta"
            ):
                yield event("delta", item.delta)
            elif item.type == "response.completed":
                api.append_output(turn, item.response)
                text = api.answer(item.response)
                state.save(turn, message, text)
                yield event("done", text)
                return
            elif item.type in ("response.failed", "response.incomplete", "error"):
                break
    yield event("failed", "Response interrupted. Please try again.")


@app.get("/stream")
def stream():
    state = current_chat()

    def generate() -> Iterator[str]:
        with state.lock:
            # Consume once so EventSource reconnects cannot duplicate requests.
            message, state.pending = state.pending, None
            if not message:
                yield event("failed", "Send a message first.")
                return
            try:
                yield from stream_reply(state, message)
            except api.ChatError as error:
                yield event("failed", str(error))
            except OpenAIError as error:
                yield event("failed", api.request_error(error))

    return Response(generate(), mimetype="text/event-stream")


if __name__ == "__main__":
    app.run()
