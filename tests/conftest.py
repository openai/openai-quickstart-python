"""Run the normal SDK request and event parsers without making network calls."""

import json
from collections import deque
from typing import Any

import httpx2
import pytest
from openai import OpenAI

from quickstart import api


def message(text: str) -> dict:
    return {
        "type": "message",
        "id": "msg_example",
        "status": "completed",
        "role": "assistant",
        "phase": "final_answer",
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def response(*output: dict, status: str = "completed") -> dict:
    return {
        "id": "resp_example",
        "object": "response",
        "status": status,
        "output": list(output),
    }


class MockAPI:
    def __init__(self):
        self.requests: list[httpx2.Request] = []
        self.replies: deque[httpx2.Response] = deque()

    def add(self, body: dict, status: int = 200):
        self.replies.append(httpx2.Response(status, json=body))

    def stream(self, *events: dict):
        data = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
        self.replies.append(
            httpx2.Response(
                200, text=data, headers={"content-type": "text/event-stream"}
            )
        )

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if not self.replies:
            pytest.fail(f"Unexpected request: {request.method} {request.url.path}")
        return self.replies.popleft()

    def client(self, **options: Any) -> OpenAI:
        return OpenAI(
            api_key="test",
            base_url="https://example.test/v1",
            http_client=httpx2.Client(transport=httpx2.MockTransport(self.handle)),
            **options,
        )

    def body(self, index: int = -1) -> dict:
        return json.loads(self.requests[index].content)


@pytest.fixture(autouse=True)
def mock_api(monkeypatch):
    mock = MockAPI()
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(api, "OpenAI", mock.client)
    return mock
