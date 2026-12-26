import assert from "node:assert/strict";
import test from "node:test";
import { readReply } from "../src/quickstart/static/stream.mjs";

// Safari before 26.4 supports getReader() but not async stream iteration.
function withoutAsyncIterator(body) {
  return {
    pipeThrough(transform) {
      this.decoded = body.pipeThrough(transform);
      this.decoded[Symbol.asyncIterator] = undefined;
      return this.decoded;
    },
  };
}

test("preserves split UTF-8, newlines and multiple events in a chunk", async () => {
  const text = "🐍\n\n<script>";
  const events = [{ delta: text }, { delta: "!" }, { done: text + "!" }];
  const lines = events.map((event) => JSON.stringify(event) + "\n");
  const bytes = new TextEncoder().encode(lines.join(""));
  const body = new ReadableStream({
    start(controller) {
      // Split the four-byte emoji, then send all remaining data together.
      controller.enqueue(bytes.slice(0, 12));
      controller.enqueue(bytes.slice(12));
      controller.close();
    },
  });
  const source = withoutAsyncIterator(body);
  const parts = [];
  const answer = await readReply(source, (part) => parts.push(part));
  assert.deepEqual(parts, [text, "!"]);
  assert.equal(answer, text + "!");
  assert.equal(source.decoded.locked, false);
});

test("a partial answer cannot complete a failed or truncated stream", async () => {
  const partial = '{"delta":"partial"}\n';
  const error = '{"error":"Please retry."}\n';
  const failed = withoutAsyncIterator(new Response(partial + error).body);
  const truncated = withoutAsyncIterator(new Response(partial).body);
  await assert.rejects(readReply(failed, () => {}), /Please retry/);
  await assert.rejects(readReply(truncated, () => {}), /Connection lost/);
  assert.equal(failed.decoded.locked, false);
  assert.equal(truncated.decoded.locked, false);
});

// The server emits exactly one event kind with a string payload per line.
{
  const malformed = [
    null, [], 42, "not an event", {},
    { done: null }, { done: false }, { done: 42 }, { done: {} },
    { delta: null }, { delta: 42 }, { error: false },
    { done: "fake", error: "" }, { done: "fake", delta: "extra" },
    { delta: "ambiguous", error: "failure" },
  ];
  for (const event of malformed) test(`reject malformed event ${JSON.stringify(event)}`, async () => {
    const lines = [
      { delta: "partial" }, event, { done: "should not complete" },
    ].map((item) => JSON.stringify(item) + "\n").join("");
    const source = withoutAsyncIterator(new Response(lines).body);
    const parts = [];
    await assert.rejects(readReply(source, (delta) => parts.push(delta)),
      /Invalid reply stream event/);
    assert.deepEqual(parts, ["partial"]);
    assert.equal(source.decoded.locked, false);
  });
}

test("empty strings remain valid reply payloads", async () => {
  const body = withoutAsyncIterator(new Response(
    '{"delta":""}\n{"done":""}\n',
  ).body);
  const parts = [];
  assert.equal(await readReply(body, (delta) => parts.push(delta)), "");
  assert.deepEqual(parts, [""]);
  assert.equal(body.decoded.locked, false);
});

test("an empty error still gives the user a message", async () => {
  for (const error of ["", "   "]) {
    const line = JSON.stringify({ error }) + "\n";
    const source = withoutAsyncIterator(new Response(line).body);
    await assert.rejects(readReply(source, () => {}), /Request failed/);
    assert.equal(source.decoded.locked, false);
  }
});

test("unrelated metadata does not change the event kind", async () => {
  const body = new Response(
    '{"delta":"Hi","index":0}\n{"done":"Hi","index":1}\n',
  ).body;
  const parts = [];
  assert.equal(await readReply(body, (part) => parts.push(part)), "Hi");
  assert.deepEqual(parts, ["Hi"]);
});
