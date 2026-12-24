import assert from "node:assert/strict";
import test from "node:test";
import { readReply } from "../src/quickstart/static/stream.mjs";

test("preserves split UTF-8, newlines and multiple events in a chunk", async () => {
  const text = "🐍\n\n<script>";
  const events = [{ delta: text }, { delta: "!" }, { done: text + "!" }];
  const bytes = new TextEncoder().encode(events.map((event) => JSON.stringify(event) + "\n").join(""));
  const body = new ReadableStream({
    start(controller) {
      // Split the four-byte emoji, then send all remaining data together.
      controller.enqueue(bytes.slice(0, 12));
      controller.enqueue(bytes.slice(12));
      controller.close();
    },
  });
  const parts = [];
  const answer = await readReply(body, (part) => parts.push(part));
  assert.deepEqual(parts, [text, "!"]);
  assert.equal(answer, text + "!");
});

test("a partial answer cannot complete a failed or truncated stream", async () => {
  const partial = '{"delta":"partial"}\n';
  const failed = new Response(partial + '{"error":"Please retry."}\n');
  await assert.rejects(readReply(failed.body, () => {}), /Please retry/);
  await assert.rejects(readReply(new Response(partial).body, () => {}), /Connection lost/);
});
