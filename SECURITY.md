# Security policy

## Report a vulnerability

Please report suspected vulnerabilities in this quickstart **privately** through
[OpenAI’s Bugcrowd program](https://bugcrowd.com/engagements/openai). Follow
[OpenAI’s coordinated vulnerability disclosure policy](https://openai.com/policies/coordinated-vulnerability-disclosure-policy/)
for program rules and disclosure guidance. For an active security incident, use
the [security contact and encryption key](https://openai.com/security.txt).

Keep vulnerability details out of public issues, discussions, and pull requests
until disclosure is coordinated with OpenAI.

### What to include in your private report

- The affected example or workflow, commit or tag, and relevant Python and SDK versions.
- Minimal steps to reproduce using synthetic data and placeholder credentials.
- What you expected, what happened, and what an attacker could access or change.
  Mention whether the issue occurs with the default local setup.

Remove API keys, cookies, authorization headers, and private data from logs,
screenshots, and sample files before sharing them.

## Run the examples safely

- Keep `OPENAI_API_KEY` in your environment or the ignored `.env` file. If a key
  leaks, [revoke it](https://platform.openai.com/api-keys) immediately, replace it,
  and [review usage](https://platform.openai.com/usage) for unexpected activity.
- Keep both Flask demos on `127.0.0.1`. They have no authentication. Anyone who
  can reach the server could make billable requests using your key.
- Prompts and attachments go to OpenAI. Use only data you have permission to
  share. In the file demo, **New chat** keeps attachments. Click a filename to
  delete the upload, or let it expire after one hour.

## Security expectations for changes

- Keep credentials out of browser responses, logs, and error messages.
- Isolate chat history, streams, and uploads by browser session. A session must
  never be able to read, attach, or delete another session’s files.
- Treat browser input, uploaded files, and model output as untrusted. Render
  messages and filenames as text. Validate tool names and arguments before
  calling any local function, and never execute model-generated code on the host.
- Keep pull request checks free of API keys and release permissions. Only the
  release job may publish a release after the checks pass on a version tag.
