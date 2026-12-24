"""Chat with Code Interpreter using files uploaded in this browser session."""

from pathlib import Path

from flask import abort, jsonify, request
from openai import NotFoundError
from werkzeug.utils import secure_filename

from quickstart.api import answer, append_output, create_client, model
from quickstart.web import create_app, current_chat, required_string

app = create_app(with_files=True)
ALLOWED_EXTENSIONS = {".txt", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".csv"}


@app.post("/upload")
def upload_file():
    file = request.files.get("file")
    if not file or not file.filename:
        abort(400, description="Choose a file.")
    path = Path(file.filename)
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        abort(400, description="Choose a text, PDF, CSV, PNG, JPEG or GIF file.")
    # secure_filename can strip every character from a non-ASCII stem.
    filename = (secure_filename(path.stem) or "upload") + path.suffix.lower()
    contents = file.read()
    if not contents:
        abort(400, description="The file is empty.")

    state = current_chat()
    with state.lock, create_client() as client:
        uploaded = client.files.create(
            file=(filename, contents),
            purpose="user_data",
            expires_after={"anchor": "created_at", "seconds": 3600},
        )
        state.files[uploaded.id] = uploaded
    return jsonify(success=True, filename=filename, id=uploaded.id)


@app.get("/get_files")
def get_files():
    state = current_chat()
    with state.lock:
        state.remove_expired_files()
        return jsonify(
            assistant_files=[
                {
                    "id": f.id,
                    "filename": f.filename,
                    "created_at": f.created_at,
                    "object": f.object,
                }
                for f in state.files.values()
            ]
        )


@app.post("/delete_files")
def delete_file():
    file_id = required_string("fileId")
    state = current_chat()
    with state.lock:
        if file_id not in state.files:
            abort(404, description="File not found.")
        with create_client() as client:
            try:
                deleted = client.files.delete(file_id)
            except NotFoundError:
                pass  # Already expired.
            else:
                if not deleted.deleted:
                    abort(502, description="File deletion failed.")
        del state.files[file_id]
        # Start fresh so subsequent requests cannot reuse the previous container.
        state.reset()
    return jsonify(success=True)


@app.post("/chat")
def chat():
    message = required_string("message")
    state = current_chat()
    with state.lock, create_client() as client:
        if expired := state.remove_expired_files():
            # Don't silently send a question without the files it references.
            return jsonify(
                success=False,
                expired=expired,
                message="An upload expired. Reattach it and send your message again.",
            ), 409
        # After a restart or a change in another tab, the page can be stale.
        # Only use file IDs from this session.
        file_ids = list(state.files)
        if request.get_json().get("file_ids", []) != file_ids:
            abort(409, description="Attachments changed. Reload to check your files.")
        turn = state.history.copy()
        turn.append({"role": "user", "content": message})
        response = client.responses.create(
            model=model(),
            instructions=(
                "You are a helpful assistant. If asked about math or computing problems, "
                "write and run code to answer the question."
            ),
            input=turn,
            tools=[
                {
                    "type": "code_interpreter",
                    "container": {"type": "auto", "file_ids": file_ids},
                }
            ],
            store=False,
            include=["reasoning.encrypted_content"],
        )
        append_output(turn, response)
        text = answer(response)
        state.save(turn, message, text)
    return jsonify(success=True, message=text)


if __name__ == "__main__":
    app.run()
