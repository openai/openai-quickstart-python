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
def test_static_modules_ignore_system_plain_text_mapping(app, monkeypatch):
    import mimetypes

    # Windows can register JavaScript extensions as plain text.
    mimetypes.guess_type("chat.js")
    for extension in (".js", ".mjs"):
        monkeypatch.setitem(mimetypes.types_map, extension, "text/plain")

    client = app.test_client()
    for path in ("/static/chat.js", "/static/stream.mjs"):
        assert client.get(path).mimetype == "text/javascript"
    assert client.get("/static/main.css").mimetype == "text/css"
    missing = client.get("/static/missing.mjs")
    assert missing.status_code == 404 and missing.is_json


@pytest.mark.parametrize("app", [basic, files])
def test_initial_page_and_validation(app, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    client = app.test_client()
    page = client.get("/")
    assert page.status_code == 200 and b'id="reset"' in page.data
    assert client.get("/static/chat.js").status_code == 200
    assert client.get("/static/stream.mjs").mimetype in (
        "text/javascript",
        "application/javascript",
    )
    for data in [{}, [], {"message": "  "}, {"message": 1}]:
        assert client.post("/chat", json=data).status_code == 400
    assert client.post("/chat", data="bad JSON").status_code == 400
    for site in ("cross-site", "same-site"):
        assert (
            client.post("/reset", headers={"Sec-Fetch-Site": site}).status_code == 403
        )
    assert client.get("/", headers={"Host": "untrusted.example"}).status_code == 400
    assert client.get("/get_messages").json["messages"] == []


def delta(text, index=0):
    return {"type": "response.output_text.delta", "delta": text, "output_index": index}


def completed(text):
    return {"type": "response.completed", "response": response(message(text))}


def frames(stream):
    return [json.loads(line) for line in stream.text.splitlines()]


def test_stream_preserves_text_and_isolates_sessions(mock_api):
    first = basic.test_client()
    second = basic.test_client()
    text = "3.14\n\ndata: 🐍 <script>"
    mock_api.stream(delta("3."), delta(text[2:]), completed(text))
    stream = first.post("/chat", json={"message": "Hello"})
    assert stream.mimetype == "application/x-ndjson"
    assert stream.headers["Cache-Control"] == "no-store"
    assert frames(stream) == [
        {"delta": "3."},
        {"delta": text[2:]},
        {"done": text},
    ]
    assert mock_api.body()["model"] == DEFAULT_MODEL
    assert mock_api.body()["stream"] and not mock_api.body()["store"]
    assert first.get("/get_messages").json["messages"][-1]["content"] == text
    assert second.get("/get_messages").json["messages"] == []
    assert first.get("/").text.count("&lt;script&gt;") == 1
    mock_api.stream(completed("Follow-up"))
    assert frames(first.post("/chat", json={"message": "Again"})) == [
        {"done": "Follow-up"}
    ]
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
    stream = client.post("/chat", json={"message": "Hello"})
    assert "error" in frames(stream)[-1] and "private error" not in stream.text
    assert client.get("/get_messages").json["messages"] == []


def test_disconnect_closes_stream_and_releases_chat(mock_api):
    client = basic.test_client()
    mock_api.stream(delta("partial"), completed("full"))
    stream = client.post("/chat", json={"message": "Hello"}, buffered=False)
    stream.close()
    assert client.get("/get_messages").json["messages"] == []
    mock_api.stream(completed("OK"))
    assert frames(client.post("/chat", json={"message": "Retry"})) == [{"done": "OK"}]
    assert mock_api.body()["input"] == [{"role": "user", "content": "Retry"}]


def test_stream_filters_progress_but_replays_it(mock_api):
    client = basic.test_client()
    progress = {**message("Working…"), "phase": "commentary", "id": "msg_progress"}
    mock_api.stream(
        {"type": "response.output_item.added", "output_index": 0, "item": progress},
        delta("Working…"),
        delta("OK", index=1),
        {"type": "response.completed", "response": response(progress, message("OK"))},
    )
    stream = client.post("/chat", json={"message": "Hello"})
    assert frames(stream) == [{"delta": "OK"}, {"done": "OK"}]
    mock_api.stream(completed("Next"))
    assert frames(client.post("/chat", json={"message": "More"})) == [{"done": "Next"}]
    assert mock_api.body()["input"][1:3] == [progress, message("OK")]


def test_stream_refusal_without_a_phase(mock_api):
    client = basic.test_client()
    refusal = message("")
    del refusal["phase"]
    refusal["content"] = [{"type": "refusal", "refusal": "No."}]
    mock_api.stream(
        {"type": "response.created", "response": response(status="in_progress")},
        {"type": "response.output_item.added", "output_index": 0, "item": refusal},
        {"type": "response.refusal.delta", "delta": "No.", "output_index": 0},
        {"type": "response.completed", "response": response(refusal)},
    )
    stream = client.post("/chat", json={"message": "Hello"})
    assert frames(stream) == [{"delta": "No."}, {"done": "No."}]


def test_stream_errors_are_safe_to_display(mock_api, monkeypatch):
    client = basic.test_client()
    mock_api.add({"error": {"message": "private error"}}, 429)
    mock_api.add({"error": {"message": "private error"}}, 429)
    data = {"message": "Hello"}
    stream = client.post("/chat", json=data)
    assert "quota" in frames(stream)[0]["error"] and "private" not in stream.text
    monkeypatch.delenv("OPENAI_API_KEY")
    assert "OPENAI_API_KEY" in frames(client.post("/chat", json=data))[0]["error"]
    assert client.get("/get_messages").json["messages"] == []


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
    result = client.post(
        "/chat", json={"message": "How old?", "file_ids": ["file-example"]}
    )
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


def test_non_ascii_filename_keeps_extension(mock_api):
    client = files.test_client()
    mock_api.add({"id": "file-test", "filename": "upload.csv", "object": "file"})
    result = client.post("/upload", data={"file": (BytesIO(b"x"), "テスト.csv")})
    assert result.json["filename"] == "upload.csv"
    assert b'filename="upload.csv"' in mock_api.requests[0].content


def test_stale_attachments_stop_before_sending_a_prompt(mock_api):
    client = files.test_client()
    upload(client, mock_api)
    for ids in ([], ["file-other"]):
        result = client.post("/chat", json={"message": "Summarize", "file_ids": ids})
        assert result.status_code == 409 and "Reload" in result.json["message"]
    assert len(mock_api.requests) == 1
    assert client.post("/reset").status_code == 200
    assert client.get("/get_files").json["assistant_files"][0]["id"] == "file-example"
    mock_api.add({"error": {"message": "Already expired"}}, 404)
    assert (
        client.post("/delete_files", json={"fileId": "file-example"}).status_code == 200
    )
    stale = {"message": "Summarize", "file_ids": ["file-example"]}
    assert client.post("/chat", json=stale).status_code == 409
    assert len(mock_api.requests) == 2


def test_expiry_clears_file_history_even_when_read_from_another_tab(
    mock_api, monkeypatch
):
    client = files.test_client()
    upload(client, mock_api)
    mock_api.add(response(message("21")))
    data = {"message": "Age?", "file_ids": ["file-example"]}
    assert client.post("/chat", json=data).status_code == 200
    assert client.get("/get_messages").json["messages"]
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 3601)
    assert client.get("/get_messages").json["messages"] == []
    assert client.post("/chat", json=data).status_code == 409
    assert len(mock_api.requests) == 2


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
