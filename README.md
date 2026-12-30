# OpenAI API quickstart for Python

Send your first request with the [OpenAI Python SDK](https://github.com/openai/openai-python), then try a multi-turn conversation, structured outputs, streaming, function calling, or file analysis. All five examples use the [Responses API](https://developers.openai.com/api/docs/guides/text).

## Set up

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.14.0 or newer and run these commands from a terminal. uv installs Python 3.15 and creates a virtual environment with the locked dependencies. Python 3.12 through 3.15 are tested.

```sh
git clone https://github.com/openai/openai-quickstart-python.git
cd openai-quickstart-python
uv sync --locked
cp .env.example .env
```

On Windows, use `Copy-Item .env.example .env` in PowerShell. Set `OPENAI_API_KEY` in `.env` to your [API key](https://platform.openai.com/api-keys). Keep this file private. If you already export your key, skip copying the file and omit `--env-file .env` in the commands below.

All four examples use [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) (`gpt-6.3-astra`) by default, matching the [OpenAI developer quickstart](https://developers.openai.com/api/docs/quickstart/). Model requests and Code Interpreter containers can incur charges. Check [pricing](https://developers.openai.com/api/docs/pricing/) before running an example.

For a lower-cost option, set `OPENAI_MODEL=gpt-6.2-sol` for everyday work or `OPENAI_MODEL=gpt-6-luna` for simple tasks. See the [model selection guide](https://developers.openai.com/api/docs/guides/model-selection) for details. If you already have a model set in your shell or `.env`, remove that setting to use the new default. Restart the example after changing models.

## Make a request

Run `uv run --env-file .env python` and paste this into the Python prompt.

```python
import os

from openai import OpenAI

client = OpenAI()
response = client.responses.create(
    model=os.getenv("OPENAI_MODEL", "").strip() or "gpt-6.3-astra",
    input="Explain why the sky is blue in one sentence.",
    store=False,
)
print(response.output_text)
```

Type `exit()` to return to your terminal.

## Try the examples

Run each command from the repository root. The original directory names are unchanged. You don't need to create an assistant or thread.

| Example | Command | Try asking |
| --- | --- | --- |
| [Terminal chat](examples/assistant-basic/assistant.py) | `uv run --env-file .env python examples/assistant-basic/assistant.py` | “Name a moon of Saturn.” Then ask “How big is it?” |
| [Structured outputs](examples/structured-outputs/actions.py) | `uv run --env-file .env python examples/structured-outputs/actions.py` | “Sam will draft the slides. We also need to book a room.” Then ask “Assign the room booking to Jo.” |
| [Function calling](examples/assistant-functions/functions.py) | `uv run --env-file .env python examples/assistant-functions/functions.py` | “What's the weather and the nickname of Chicago?” Both tools use sample data. |
| [Streaming chat](examples/chat-basic/app.py) | `uv run --env-file .env flask --app examples/chat-basic/app.py run` | “Write a short poem with three stanzas.” |
| [Chat with files](examples/assistant-flask/app.py) | `uv run --env-file .env flask --app examples/assistant-flask/app.py run` | Attach a CSV and ask “Which column has the most missing values?” |

Type `exit` to quit a terminal chat. For either Flask example, open [http://127.0.0.1:5000](http://127.0.0.1:5000) and press Ctrl+C in the terminal to stop the server. Run one server at a time or add `--port 5001` to the second command.

### How the examples work

Start with `reply()` in the terminal examples or the `/chat` route in the Flask examples. Each one makes its own SDK call. The [shared helpers](src/quickstart/api.py) keep intermediate messages in the conversation history and show only the final answer or refusal.

- **Structured outputs** passes a Pydantic model as `text_format` to `client.responses.parse()`. The example reads `response.output_parsed` to print a checklist, displays missing owners as “Unassigned”, and handles refusals separately. The next turn uses the original model output so you can revise the list.
- **Function calling** uses `pydantic_responses_function_tool` to describe each tool and `client.responses.parse()` to validate its arguments. The example runs the local functions and sends the results back with the matching call IDs.
- **Streaming chat** passes `stream=True` to `client.responses.create()`. Flask forwards each text fragment as one line of JSON in the same POST response. The [browser reader](src/quickstart/static/stream.mjs) handles lines split across network chunks.

### Conversation history and files

- The examples use `store=False` and resend the conversation on each turn. Longer chats use more input tokens. [API data controls](https://developers.openai.com/api/docs/guides/your-data) apply separately.
- The Flask demos keep the last 128 browser sessions in process memory. **New chat** clears the conversation and keeps attachments. Restarting the server clears local state. These demos are for local development and have no authentication.
- The file demo uploads TXT, CSV, PDF, JPEG, PNG, or GIF files to OpenAI for [Code Interpreter](https://developers.openai.com/api/docs/guides/tools-code-interpreter). Each upload request is limited to 10 MiB. Files expire after an hour even if you close the app. Click a filename to delete the upload. Deletion or expiration starts a new chat to prevent reuse of the previous container.
- Code Interpreter containers expire after 20 minutes of inactivity. If a container expires, click **New chat** and ask again. Reload the page if another tab changed your attachments.

## Development

Run the Python checks without an API key. The tests use the real SDK with a mock HTTP transport.

```sh
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked ty check
uv run --locked pytest
```

Use `uv run ruff format` to apply formatting. Commit `uv.lock` when dependencies change. To run the browser stream tests locally, use `node --test tests/test_stream.mjs` with Node.js 22 or newer. Node.js is optional for running the examples.

[GitHub Actions](.github/workflows/ci.yml) checks pull requests, merge queues, pushes to `main`, and version tags on all supported Python versions. Pushing a tag such as `v1.2.3` publishes a GitHub Release with source archives and generated notes only after all checks pass.

## Security

Read the [security policy](SECURITY.md) for safe handling of API keys and uploads, and for instructions on reporting vulnerabilities privately.
