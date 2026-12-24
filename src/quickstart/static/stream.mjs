// A network chunk can end in the middle of a character or a JSON line.
export async function readReply(body, onDelta) {
  let pending = "";
  for await (const chunk of body.pipeThrough(new TextDecoderStream())) {
    const lines = (pending + chunk).split("\n");
    pending = lines.pop();
    for (const line of lines) {
      const event = JSON.parse(line);
      if (event.error) throw new Error(event.error);
      if (event.done !== undefined) return event.done;
      onDelta(event.delta);
    }
  }
  throw new Error("Connection lost. Reload to check your conversation.");
}
