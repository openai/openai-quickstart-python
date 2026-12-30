// Updating the DOM and measuring scrollHeight for every fragment forces
// repeated layouts. Paint at most once per frame while reading continuously.
export async function readReplyByFrame(body, paint) {
  let pending = "";
  let frame = null;
  try {
    return await readReply(body, (delta) => {
      pending += delta;
      if (frame === null) {
        frame = requestAnimationFrame(() => {
          frame = null;
          paint(pending);
          pending = "";
        });
      }
    });
  } finally {
    // The caller replaces the preview with the final answer or removes it.
    if (frame !== null) cancelAnimationFrame(frame);
  }
}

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
        if (event.error) throw new Error(event.error);
        if (event.done !== undefined) return event.done;
        onDelta(event.delta);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
