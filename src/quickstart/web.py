"""Session state and routes shared by the two local Flask demos."""

import secrets
import time
from dataclasses import dataclass, field
from functools import lru_cache
from threading import Lock

from flask import Flask, abort, jsonify, render_template, request, session
from openai import OpenAIError
from openai.types import FileObject
from openai.types.responses import ResponseInputParam
from werkzeug.exceptions import HTTPException

from quickstart.api import ChatError, model, request_error


@dataclass
class Chat:
    history: ResponseInputParam = field(default_factory=list)
    messages: list[dict[str, str]] = field(default_factory=list)
    files: dict[str, FileObject] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)

    def reset(self) -> None:
        self.history.clear()
        self.messages.clear()

    def save(self, turn: ResponseInputParam, message: str, reply: str) -> None:
        self.history = turn
        self.messages.extend(
            [
                {"role": "user", "content": message},
                {"role": "assistant", "content": reply},
            ]
        )

    def remove_expired_files(self) -> list[str]:
        now = time.time()
        expired = [
            f.id
            for f in self.files.values()
            if f.expires_at is not None and f.expires_at <= now
        ]
        for file_id in expired:
            del self.files[file_id]
        if expired:
            self.reset()
        return expired


@lru_cache(maxsize=128)
def _chat_for(session_id: str) -> Chat:
    # Single-process demo only. The browser cookie holds just a random ID.
    return Chat()


def current_chat() -> Chat:
    if "id" not in session:
        session["id"] = secrets.token_urlsafe()
    return _chat_for(session["id"])


def required_string(key: str) -> str:
    data = request.get_json(silent=True)
    value = data.get(key) if isinstance(data, dict) else None
    if not isinstance(value, str) or not value.strip():
        abort(400, description=f"Expected a non-empty {key}.")
    return value.strip()


def create_app(*, with_files: bool) -> Flask:
    app = Flask(__name__)
    app.config.update(
        TRUSTED_HOSTS=["127.0.0.1", "localhost", "[::1]"],
        SECRET_KEY=secrets.token_bytes(32),
        SESSION_COOKIE_NAME="files_chat" if with_files else "basic_chat",
        SESSION_COOKIE_SAMESITE="Strict",
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
    )

    @app.before_request
    def check_origin():
        # Another localhost port is same-site, but it is a different origin.
        if request.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
            abort(403)

    @app.after_request
    def set_response_headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        elif response.status_code in (200, 206) and request.path.endswith(
            (".js", ".mjs")
        ):
            # Browsers enforce the JavaScript MIME type for module imports.
            response.mimetype = "text/javascript"
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(success=False, message=error.description), error.code

    @app.errorhandler(ChatError)
    def chat_error(error):
        return jsonify(success=False, message=str(error)), 502

    @app.errorhandler(OpenAIError)
    def api_error(error):
        return jsonify(success=False, message=request_error(error)), 502

    @app.get("/")
    def index():
        chat = current_chat()
        with chat.lock:
            chat.remove_expired_files()
            return render_template(
                "index.html",
                chat_history=chat.messages,
                model=model(),
                with_files=with_files,
                files=chat.files.values(),
            )

    @app.get("/get_messages")
    def messages():
        chat = current_chat()
        with chat.lock:
            chat.remove_expired_files()
            return jsonify(success=True, messages=chat.messages)

    @app.post("/reset")
    def reset():
        chat = current_chat()
        with chat.lock:
            chat.reset()
        return jsonify(success=True)

    return app
