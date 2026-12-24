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
