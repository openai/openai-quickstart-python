# OpenAI API Quickstart - Python

This repository hosts multiple quickstart apps for different OpenAI API endpoints (chat, assistants, etc). Check out the `examples` folder to try out different examples and get started using the OpenAI API.

## Basic request

The basic request and the Flask chat app used `gpt-3.5-turbo`. It shut down on October 23, 2026. The [shutdown schedule](https://developers.openai.com/api/docs/deprecations#2026-04-22-legacy-gpt-model-snapshots) lists [GPT-5.6 Terra](https://developers.openai.com/api/docs/models/gpt-5.6-terra) as a replacement.

Choose a model that supports Chat Completions and streaming. Check [project access](https://developers.openai.com/api/docs/guides/rate-limits#model-availability) and [pricing](https://developers.openai.com/api/docs/pricing). Neither example switches models for you.

Set `OPENAI_API_KEY` and `OPENAI_CHAT_MODEL` in the shell where you run Python or Flask. For example, to select the listed replacement in Bash, run `export OPENAI_CHAT_MODEL=gpt-5.6-terra`. In PowerShell, run `$env:OPENAI_CHAT_MODEL = "gpt-5.6-terra"`. If you also set `OPENAI_ORG_ID` or `OPENAI_PROJECT_ID`, both examples use that scope.

After installing the [dependencies](#setup), send this test request with the same credentials as the app. Check the resulting message before sending more requests.

```python
import os
from openai import OpenAI

model = os.environ.get("OPENAI_CHAT_MODEL", "").strip()
if not model:
    raise ValueError("Set OPENAI_CHAT_MODEL to a Chat Completions model your project can use.")

project = os.environ.get("OPENAI_PROJECT_ID")
client = OpenAI(default_headers={"OpenAI-Project": project} if project else None)

completion = client.chat.completions.create(
    model=model,
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello!"}
    ]
)

print(completion.choices[0].message)
```

## Setup

1. If you don’t have Python installed, install it [from Python.org](https://www.python.org/downloads/).

2. [Clone](https://docs.github.com/en/repositories/creating-and-managing-repositories/cloning-a-repository) this repository.

3. Navigate into the project directory:

   ```bash
   $ cd openai-quickstart-python
   ```

4. Create a new virtual environment:

   - macOS:

     ```bash
     $ python -m venv venv
     $ . venv/bin/activate
     ```

   - Windows:
     ```cmd
     > python -m venv venv
     > .\venv\Scripts\activate
     ```

5. Install the requirements:

   ```bash
   $ pip install -r requirements.txt
   ```

6. Set your [API key](https://platform.openai.com/api-keys) in `OPENAI_API_KEY`. For chat, also [select a model](#basic-request). The pinned dependencies do not load a `.env` file automatically.

7. Start the Flask chat app from the repository root.

   ```bash
   flask --app examples/chat-basic/app.py run
   ```

You should now be able to access the app from your browser at the following URL: [http://localhost:5000](http://localhost:5000)!

If the code is just a simple Python script, you can run it with:

```bash
$ python my_file.py
```
