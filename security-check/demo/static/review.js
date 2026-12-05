const messages = document.querySelector("#messages");
const editor = document.querySelector("#code");
const stages = document.querySelector("#stages");
const draft = document.querySelector("#draft");
const draftPanel = document.querySelector("#current-pr");
const dialog = document.querySelector("#api-dialog");
const tabs = [...document.querySelectorAll("[data-view]")];

function show(view) {
  for (const tab of tabs) {
    const active = tab.dataset.view === view;
    tab.setAttribute("aria-pressed", String(active));
    document.getElementById(tab.dataset.view).hidden = !active;
  }
}

for (const tab of tabs) {
  tab.addEventListener("click", () => show(tab.dataset.view));
}
if (new URLSearchParams(location.search).has("run")) show("history");
document.querySelector("#run")?.addEventListener("change", (event) => event.target.form.requestSubmit());

function addMessage(author, text, user = false, code = false) {
  const message = document.createElement("article");
  message.className = user ? "message user" : "message";
  const name = document.createElement("strong");
  name.textContent = author;
  const content = document.createElement(code ? "pre" : "p");
  content.textContent = text;
  message.append(name, content);
  messages.append(message);
  messages.scrollTop = messages.scrollHeight;
}

async function post(path, payload) {
  const response = await fetch(path, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The request could not be completed.");
  return result;
}

document.querySelector("#review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = editor.files[0];
  if (!code) return;
  const submit = event.submitter;
  submit.disabled = true;
  addMessage("You", code.name, true);

  try {
    if (code.size > 1000000) throw new Error("Choose a patch under 1 MB.");
    const response = await fetch("/api/feature", {
      method: "POST", headers: {"X-Feature-Review": "1"}, body: new FormData(event.target)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Review failed.");
    const findings = result.findings.map(([line, message]) => "Line " + line + ": " + message).join("\n");
    addMessage("Review assistant", result.reply + (findings ? "\n" + findings : ""));
    stages.replaceChildren();
    for (const stage of result.stages) {
      const item = document.createElement("li");
      const name = document.createElement("strong");
      const status = document.createElement("span");
      const detail = document.createElement("p");
      name.textContent = stage.name;
      status.className = ["Failed", "Needs review", "On hold"].includes(stage.status) ? "status issue" : "status";
      status.textContent = stage.status;
      detail.textContent = stage.detail;
      item.append(name, status, detail);
      stages.append(item);
    }
    draft.textContent = result.draft || "";
    draftPanel.hidden = !result.draft;
    draftPanel.open = Boolean(result.draft);
    show("local-review");
  } catch (error) {
    addMessage("Review assistant", error.message);
    draftPanel.hidden = true;
    stages.replaceChildren();
  } finally {
    submit.disabled = false;
    editor.focus();
  }
});

document.querySelector("#download").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([draft.textContent], {type: "text/markdown;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "PR-review.md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

document.querySelector("#settings").addEventListener("click", () => dialog.showModal());
document.querySelector("#close-settings").addEventListener("click", () => dialog.close());
document.querySelector("#api-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const key = document.querySelector("#api-key").value.trim();
  const topic = document.querySelector("#topic");
  const errorMessage = document.querySelector("#api-error");
  const submit = event.submitter;
  errorMessage.textContent = "";
  submit.disabled = true;
  try {
    const result = await post("/api/teacher", {key, topic: topic.value});
    addMessage("You", topic.selectedOptions[0].textContent, true);
    addMessage("OpenAI general advice", result.reply);
    dialog.close();
  } catch (error) {
    errorMessage.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});
