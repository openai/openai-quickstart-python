import json
import time
from importlib import import_module
from io import BytesIO

import pytest
from conftest import message, response

from quickstart.api import DEFAULT_MODEL

basic = import_module("examples.chat-basic.app").app
files = import_module("examples.assistant-flask.app").app


@pytest.mark.parametrize("app", [basic, files])
def test_initial_page_and_validation(app, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    client = app.test_client()
    page = client.get("/")
    assert page.status_code == 200 and b'id="reset"' in page.data
    assert client.get("/static/chat.js").status_code == 200
    for data in [{}, [], {"message": "  "}, {"message": 1}]:
        assert client.post("/chat", json=data).status_code == 400
    assert client.post("/chat", data="bad JSON").status_code == 400
    assert (
        client.post("/reset", headers={"Sec-Fetch-Site": "cross-site"}).status_code
        == 403
    )
    assert client.get("/get_messages").json["messages"] == []


def delta(text):
    return {"type": "response.output_text.delta", "delta": text}


def completed(text):
    return {"type": "response.completed", "response": response(message(text))}


def test_stream_preserves_text_and_isolates_sessions(mock_api):
    first = basic.test_client()
    second = basic.test_client()
    text = "3.14\n\ndata: 🐍 <script>"
    mock_api.stream(delta("3."), delta(text[2:]), completed(text))
    assert first.post("/chat", json={"message": "Hello"}).status_code == 200
    assert first.post("/chat", json={"message": "Overlap"}).status_code == 409
    assert b"event: failed" in second.get("/stream").data
    stream = first.get("/stream")
    assert stream.mimetype == "text/event-stream"
    assert stream.headers["Cache-Control"] == "no-store"
    frames = stream.text.strip().split("\n\n")
    assert [frame.splitlines()[0] for frame in frames] == [
        "event: delta",
        "event: delta",
        "event: done",
    ]
    assert [json.loads(frame.split("data: ", 1)[1]) for frame in frames] == [
        "3.",
        text[2:],
        text,
    ]
    assert mock_api.body()["model"] == DEFAULT_MODEL
    assert mock_api.body()["stream"] and not mock_api.body()["store"]
    assert first.get("/get_messages").json["messages"][-1]["content"] == text
    assert second.get("/get_messages").json["messages"] == []
    assert first.get("/").text.count("&lt;script&gt;") == 1
    assert b"event: failed" in first.get("/stream").data
    mock_api.stream(completed("Follow-up"))
    first.post("/chat", json={"message": "Again"})
    assert b"event: done" in first.get("/stream").data
    assert mock_api.body()["input"][1] == message(text)
    assert first.post("/reset").status_code == 200
    assert first.get("/get_messages").json["messages"] == []


@pytest.mark.parametrize(
    "terminal", ["response.failed", "response.incomplete", "error", None]
)
def test_interrupted_stream_never_saves_partial_turn(mock_api, terminal):
    client = basic.test_client()
    events = [delta("partial")]
    if terminal:
        events.append({"type": terminal, "message": "private error"})
    mock_api.stream(*events)
    client.post("/chat", json={"message": "Hello"})
    data = client.get("/stream").data
    assert b"event: failed" in data and b"private error" not in data
    assert client.get("/get_messages").json["messages"] == []


def test_disconnect_closes_stream_and_releases_chat(mock_api):
    client = basic.test_client()
    mock_api.stream(delta("partial"), completed("full"))
    client.post("/chat", json={"message": "Hello"})
    stream = client.get("/stream", buffered=False)
    stream.close()
    assert client.get("/get_messages").json["messages"] == []
    assert client.post("/chat", json={"message": "Retry"}).status_code == 200


def upload(client, mock_api, expires_in=3600):
    mock_api.add(
        {
            "id": "file-example",
            "object": "file",
            "filename": "data.csv",
            "created_at": int(time.time()),
            "expires_at": int(time.time()) + expires_in,
        }
    )
    result = client.post(
        "/upload", data={"file": (BytesIO(b"name,age\nSam,21"), "../../data.csv")}
    )
    assert result.status_code == 200 and result.json["filename"] == "data.csv"
    request = mock_api.requests[-1]
    assert request.url.path == "/v1/files"
    assert b'filename="data.csv"' in request.content
    assert b"user_data" in request.content and b"3600" in request.content


def test_files_are_private_attached_and_deleted(mock_api):
    client = files.test_client()
    other = files.test_client()
    upload(client, mock_api)
    assert client.get("/get_files").json["assistant_files"][0]["filename"] == "data.csv"
    assert other.get("/get_files").json["assistant_files"] == []
    delete = {"fileId": "file-example"}
    assert other.post("/delete_files", json=delete).status_code == 404
    assert len(mock_api.requests) == 1
    mock_api.add(response(message("21")))
    result = client.post("/chat", json={"message": "How old?"})
    assert result.json["message"] == "21"
    assert mock_api.body()["model"] == DEFAULT_MODEL
    assert mock_api.body()["tools"] == [
        {
            "type": "code_interpreter",
            "container": {"type": "auto", "file_ids": ["file-example"]},
        }
    ]
    assert other.get("/get_messages").json["messages"] == []
    assert client.get("/").text.count('class="assistant"') == 1
    mock_api.add({"deleted": False})
    assert client.post("/delete_files", json=delete).status_code == 502
    assert client.get("/get_files").json["assistant_files"]
    mock_api.add({"deleted": True, "id": "file-example"})
    assert client.post("/delete_files", json=delete).status_code == 200
    assert mock_api.requests[-1].method == "DELETE"
    assert mock_api.requests[-1].url.path == "/v1/files/file-example"
    assert client.get("/get_files").json["assistant_files"] == []
    assert client.get("/get_messages").json["messages"] == []


def test_upload_validation():
    client = files.test_client()
    assert client.post("/upload").status_code == 400
    for name, contents in [("file.exe", b"no"), (".pdf", b"no"), ("file.txt", b"")]:
        assert (
            client.post("/upload", data={"file": (BytesIO(contents), name)}).status_code
            == 400
        )
    assert (
        client.post(
            "/upload", data={"file": (BytesIO(b"x" * (10 * 1024**2)), "big.txt")}
        ).status_code
        == 413
    )


@pytest.mark.parametrize("status", ["failed", "cancelled", "incomplete"])
def test_file_chat_discards_unsuccessful_turn(mock_api, status):
    client = files.test_client()
    mock_api.add(response(message("discard me"), status=status))
    result = client.post("/chat", json={"message": "first attempt"})
    assert result.status_code == 502 and status in result.json["message"]
    assert len(mock_api.requests) == 1
    assert client.get("/get_messages").json["messages"] == []

    mock_api.add(response(message("OK")))
    assert client.post("/chat", json={"message": "retry"}).json["message"] == "OK"
    assert mock_api.body()["input"] == [{"role": "user", "content": "retry"}]


def test_expired_file_and_failed_response(mock_api):
    client = files.test_client()
    upload(client, mock_api, expires_in=-1)
    expired = client.post("/chat", json={"message": "Hello"})
    assert expired.status_code == 409 and expired.json["expired"] == ["file-example"]
    assert len(mock_api.requests) == 1
    mock_api.add({"error": {"message": "secret"}}, 400)
    result = client.post("/chat", json={"message": "Hello"})
    assert result.status_code == 502 and "secret" not in result.text
    assert mock_api.body()["tools"][0]["container"]["file_ids"] == []
    assert client.get("/get_messages").json["messages"] == []
    assert client.get("/get_files").json["assistant_files"] == []
