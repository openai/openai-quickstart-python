import assert from "node:assert/strict";
import test from "node:test";
import { readReply, readReplyByFrame } from "../src/quickstart/static/stream.mjs";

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

test("coalesces deltas before paint and cancels stale work on completion or failure", async (t) => {
  const frames = new Map();
  let next = 0;
  globalThis.requestAnimationFrame = (callback) => {
    frames.set(next, callback);
    return next++;
  };
  globalThis.cancelAnimationFrame = (id) => frames.delete(id);
  t.after(() => {
    delete globalThis.requestAnimationFrame;
    delete globalThis.cancelAnimationFrame;
  });

  const painted = [];
  let stream;
  const body = new ReadableStream({ start(controller) { stream = controller; } });
  const send = (text) => stream.enqueue(new TextEncoder().encode(text));
  const answer = readReplyByFrame(body, (text) => painted.push(text));
  send('{"delta":"Hello"}\n{"delta":" 🐍"}\n');
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(frames.size, 1);
  for (const paint of frames.values()) paint();
  frames.clear();
  assert.deepEqual(painted, ["Hello 🐍"]);

  // A background tab may receive no further animation frames.
  send('{"delta":" pending"}\n{"done":"Final answer"}\n');
  stream.close();
  assert.equal(await answer, "Final answer");
  assert.equal(frames.size, 0);

  const failed = new Response('{"delta":"partial"}\n{"error":"Please retry."}\n');
  await assert.rejects(readReplyByFrame(failed.body, (text) => painted.push(text)), /Please retry/);
  assert.equal(frames.size, 0);
  assert.deepEqual(painted, ["Hello 🐍"]);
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
