import assert from "node:assert/strict";
import test from "node:test";
import { setImmediate as tick } from "node:timers/promises";

class Element {
  children = [];
  dataset = {};
  disabled = false;
  addEventListener(type, handler) { this[type] = handler; }
  focus() {}
  closest() { return this; }
  querySelectorAll() { return this.children.slice(); }
  append(child) {
    this.children.push(child);
    child.remove = () => this.children.splice(this.children.indexOf(child), 1);
  }
}

for (const failed of [false, true]) {
  test(`file controls and chat after second upload ${failed ? "fails" : "succeeds"}`, async (t) => {
    const selectors = ["form", "textarea", "#files", "#upload", "#attach", "#reset", "#messages", "#status"];
    const nodes = Object.fromEntries(selectors.map((key) => [key, new Element()]));
    const files = nodes["#files"];
    const upload = nodes["#upload"];
    const existing = new Element();
    existing.dataset.id = "existing";
    files.append(existing);
    const locked = new Element();
    locked.disabled = true;
    const controls = [nodes.textarea, upload, nodes["#attach"], nodes["#reset"], locked];
    const previous = new Map(["document", "confirm", "fetch"].map((key) =>
      [key, Object.getOwnPropertyDescriptor(globalThis, key)]));
    t.after(() => {
      for (const [key, descriptor] of previous) {
        if (descriptor) Object.defineProperty(globalThis, key, descriptor);
        else delete globalThis[key];
      }
    });
    globalThis.document = {
      querySelector: (selector) => nodes[selector],
      querySelectorAll: () => [...controls, ...files.children],
      createElement: () => new Element(),
    };
    let confirmations = 0;
    globalThis.confirm = () => { confirmations++; return true; };
    let finishUpload;
    const second = new Promise((resolve) => { finishUpload = resolve; });
    let uploads = 0;
    const requests = [];
    globalThis.fetch = async (url, options) => {
      if (url === "/upload") {
        if (++uploads === 2) return second;
        return Response.json({ success: true, id: "first", filename: "a.txt" });
      }
      requests.push([url, JSON.parse(options.body)]);
      return Response.json({ success: true, message: "ok" });
    };
    await import(`../src/quickstart/static/chat.js?failed=${failed}`);
    upload.files = ["a.txt", "b.txt"].map((name) => new File(["data"], name));
    upload.change();
    await tick();
    assert.equal(uploads, 2);
    const first = files.children[1];
    const click = () => { if (!first.disabled) files.click({ target: first }); };
    assert.ok(first.disabled && existing.disabled);
    click();
    assert.equal(confirmations, 0);
    assert.deepEqual(requests, []);

    // A different component adds a disabled control during the pending upload.
    const unrelated = new Element();
    unrelated.disabled = true;
    controls.push(unrelated);
    finishUpload(failed
      ? Response.json({ success: false, message: "upload failed" }, { status: 400 })
      : Response.json({ success: true, id: "second", filename: "b.txt" }));
    await tick();
    assert.equal(nodes["#status"].textContent, failed ? "upload failed" : "");
    assert.ok(files.children.every((button) => !button.disabled));
    assert.ok(unrelated.disabled, "leave controls added elsewhere disabled");
    assert.ok(locked.disabled, "preserve existing disabled state");
    click();
    await tick();
    assert.equal(confirmations, 1);
    assert.ok(!files.children.includes(first));
    nodes.textarea.value = "hello";
    nodes.form.submit({ preventDefault() {} });
    await tick();
    assert.deepEqual(requests, [
      ["/delete_files", { fileId: "first" }],
      ["/chat", { message: "hello", file_ids: failed ? ["existing"] : ["existing", "second"] }],
    ]);
    assert.ok(locked.disabled && unrelated.disabled);
  });
}
