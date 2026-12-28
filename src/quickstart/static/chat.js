import { readReply } from "./stream.mjs";

const form = document.querySelector("form");
const input = document.querySelector("textarea");
const messages = document.querySelector("#messages");
const statusLine = document.querySelector("#status");
const upload = document.querySelector("#upload");
const files = document.querySelector("#files");

function scrollToEnd() {
  messages.scrollTop = messages.scrollHeight;
}

function addMessage(role, text) {
  const element = document.createElement("p");
  element.className = role;
  element.textContent = text;
  messages.append(element);
  scrollToEnd();
  return element;
}

async function post(path, data) {
  const options = { method: "POST" };
  if (data instanceof FormData) {
    options.body = data;
  } else if (data) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  const type = response.headers.get("Content-Type");
  if (response.ok && type?.includes("application/x-ndjson")) {
    return response.body;
  }
  const result = await response.json();
  if (result.expired) {
    clearMessages();
    files.querySelectorAll("button").forEach((button) => {
      if (result.expired.includes(button.dataset.id)) button.remove();
    });
  }
  if (!response.ok || !result.success) {
    throw new Error(result.message || "Request failed.");
  }
  return result;
}

async function run(label, action) {
  if (input.disabled) return;
  const controls = [];
  function disable(control) {
    if (control.disabled) return;
    control.disabled = true;
    controls.push(control);
  }
  document.querySelectorAll("button, textarea, input").forEach(disable);
  statusLine.textContent = label;
  try {
    await action(disable);
    statusLine.textContent = "";
  } catch (error) {
    statusLine.textContent = error.message;
  } finally {
    controls.forEach((control) => (control.disabled = false));
    input.focus();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  run("Thinking…", async () => {
    input.value = "";
    const question = addMessage("user", message);
    const reply = addMessage("assistant", "");
    try {
      if (files) {
        const buttons = files.querySelectorAll("button");
        const fileIds = Array.from(buttons, (button) => button.dataset.id);
        const result = await post("/chat", { message, file_ids: fileIds });
        reply.textContent = result.message;
      } else {
        const body = await post("/chat", { message });
        reply.textContent = await readReply(body, (delta) => {
          statusLine.textContent = "";
          reply.append(delta);
          scrollToEnd();
        });
      }
      scrollToEnd();
    } catch (error) {
      question.remove();
      reply.remove();
      input.value = message;
      throw error;
    }
  });
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});

function clearMessages() {
  messages.querySelectorAll("p.user, p.assistant").forEach((item) => item.remove());
}

document.querySelector("#reset").addEventListener("click", () => {
  run("Starting a new chat…", async () => {
    await post("/reset");
    clearMessages();
    input.value = "";
  });
});

if (upload) {
  document.querySelector("#attach").addEventListener("click", () => upload.click());
  upload.addEventListener("change", () => {
    const selected = Array.from(upload.files);
    upload.value = "";
    run("Uploading…", async (disable) => {
      for (const file of selected) {
        const data = new FormData();
        data.append("file", file);
        const result = await post("/upload", data);
        const button = document.createElement("button");
        // Keep new delete buttons disabled until the entire upload batch settles.
        disable(button);
        button.dataset.id = result.id;
        button.textContent = result.filename + " ×";
        button.title = "Delete file and start a new chat";
        files.append(button);
      }
    });
  });
  files.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button || !confirm("Delete this file and start a new chat?")) return;
    run("Deleting…", async () => {
      await post("/delete_files", { fileId: button.dataset.id });
      button.remove();
      clearMessages();
    });
  });
}

scrollToEnd();
input.focus();
