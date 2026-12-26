// A network chunk can end in the middle of a character or a JSON line.
export async function readReply(body, onDelta) {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error("Connection lost. Reload to check your conversation.");

      const lines = (pending + value).split("\n");
      pending = lines.pop();
      for (const line of lines) {
        const event = JSON.parse(line);
        // Each line is exactly one kind of reply event with a string payload.
        if (event === null || typeof event !== "object" || Array.isArray(event)) {
          throw new Error("Invalid reply stream event.");
        }
        const kinds = ["error", "done", "delta"].filter((kind) =>
          Object.prototype.hasOwnProperty.call(event, kind),
        );
        if (kinds.length !== 1 || typeof event[kinds[0]] !== "string") {
          throw new Error("Invalid reply stream event.");
        }
        const kind = kinds[0];
        if (kind === "error") {
          throw new Error(event.error.trim() ? event.error : "Request failed.");
        }
        if (kind === "done") return event.done;
        onDelta(event.delta);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
