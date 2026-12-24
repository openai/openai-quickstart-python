# Responses API migration notes

This quickstart uses the direct OpenAI Python SDK (3.76.1 in the lockfile). The upgrade keeps the four existing entry points and replaces Chat Completions and the retired Assistants API. The [model selection guide](https://developers.openai.com/api/docs/guides/model-selection) recommends GPT-6.2 Sol for most workflows. Its [model card](https://developers.openai.com/api/docs/models/gpt-6.2-sol) lists streaming, function calling and Code Interpreter support.

## Changes and coverage

| Stage | Previous behavior | Implementation | Offline coverage |
| --- | --- | --- | --- |
| 1. Terminal chat | Polled a run indefinitely | Use a synchronous response and commit only successful turns | History replay, missing key, model override, refusals, empty and incomplete responses |
| 1. Functions | Submitted one tool at a time | Validate local calls and return all matching results in one follow-up | Multiple calls, further rounds, malformed arguments, unknown tools, loop bound |
| 2. Streaming chat | Shared global messages and raw deltas | Send JSON-encoded SSE events per browser and save on completion | Isolation, whitespace, reconnect, failure, disconnect, reset |
| 2. File analysis | Shared thread and assistant attachments | Pass session-owned uploads to an automatic Code Interpreter container | Upload validation, expiry, deletion, cross-session requests, failure |
| 3. Distribution | Manual installation and no automated checks | Lock dependencies, check Python 3.12–3.15 and release tagged source | See the [workflow](.github/workflows/ci.yml) and [development commands](README.md#development) |

## Request choices

- **Model and controls.** The requested model update uses one default with an optional `OPENAI_MODEL` override. Keep the model's default reasoning effort, reasoning context and verbosity. No existing token limit, summary, preamble, or custom processing tier needs translation. All workloads are interactive. There is no background queue or reserved capacity assumption.
- **Conversation state.** Follow the SDK's [manual replay pattern](https://developers.openai.com/api/docs/guides/conversation-state) with `store=False`. Resend instructions and complete output items in order, including assistant phases, encrypted reasoning, calls and outputs. Keep the display transcript separate. Short demos have no compaction threshold or long-running task requirement.
- **Privacy.** The cookie contains a random session identifier. Only the local process retains chat history for replay. Uploads use the Files API with a one-hour expiration and optional early deletion. Code Interpreter containers have their own lifetime. No project-specific residency or Zero Data Retention requirement was supplied. Response storage settings alone do not provide either guarantee.
- **Transport.** Use HTTP and retain SSE for streaming chat. The other workflows consume completed responses. These short exchanges have no need for persistent WebSockets or multiplexing. The obsolete assistant and thread ID lookup was removed.
- **Caching.** The short instructions and two small tool definitions use automatic caching. There is no substantial static prefix, legacy key, custom retention period, cached-token accounting or diagnostics consumer. No additional breakpoints or comparison IDs are sent.
- **Tools and structured outputs.** Keep automatic tool choice. Both sample functions use strict argument schemas and local validation. Independent calls are handled in order without concurrent side effects. Free-form answers need no output schema. The fixed catalog needs no tool search, deferred tools, programmatic orchestration or editing tools.
- **Repository conventions.** The project has no instruction files to migrate. The existing provider and Flask entry points remain in use.

## Validation boundary

The tests use the real SDK with an in-memory HTTP transport. They verify request bodies, parsed responses and local behavior. They do not verify live model access, remote file or container lifecycles, or GitHub release permissions.
