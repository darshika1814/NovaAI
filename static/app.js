const $ = (id) => document.getElementById(id);
let signup = false;
let currentId = null; // null = a new chat that has not been saved yet

async function api(path, method = "GET", body) {
  const res = await fetch("/api/" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    const d = data?.detail;
    const err = new Error(Array.isArray(d) ? d.map((e) => `${e.loc.at(-1)}: ${e.msg}`).join(", ") : d || "Something went wrong");
    err.status = res.status;
    throw err;
  }
  return data;
}

// Chat text is untrusted. User messages use textContent. Model replies are parsed as Markdown,
// then sanitised by DOMPurify before they touch the page (never raw innerHTML).
const FORBIDDEN_TAGS = ["img", "picture", "source", "video", "audio", "iframe", "style", "form", "input",
  "button", "select", "textarea", "svg", "math"];
if (window.DOMPurify) {
  DOMPurify.addHook("afterSanitizeAttributes", (node) => {
    if (node.tagName === "A") {
      node.setAttribute("target", "_blank");
      node.setAttribute("rel", "noopener noreferrer");
    }
  });
}

function plain(el, text) {
  el.classList.add("plain");
  el.textContent = text;
}

function renderMarkdown(el, text) {
  if (!window.marked || !window.DOMPurify) return plain(el, text);
  let html;
  try {
    html = DOMPurify.sanitize(marked.parse(text, { gfm: true, breaks: false }), {
      USE_PROFILES: { html: true },
      FORBID_TAGS: FORBIDDEN_TAGS,
      FORBID_ATTR: ["style"],
    });
  } catch {
    return plain(el, text);
  }
  el.classList.remove("plain");
  el.classList.add("md");
  el.innerHTML = html;
  el.querySelectorAll("table").forEach((t) => {
    const wrap = document.createElement("div");
    wrap.className = "tablewrap";
    t.replaceWith(wrap);
    wrap.append(t);
  });
  el.querySelectorAll("pre").forEach(decorateCode);
}

function decorateCode(pre) {
  const code = pre.querySelector("code");
  if (!code) return;
  const match = /language-([\w+#-]+)/.exec(code.className);
  let lang = match ? match[1].toLowerCase() : "";
  code.className = "";
  if (window.hljs && lang && hljs.getLanguage(lang)) {
    code.className = "language-" + lang;
    hljs.highlightElement(code);
  }
  const box = document.createElement("div");
  box.className = "codeblock";
  const head = document.createElement("div");
  head.className = "codehead";
  const label = document.createElement("span");
  label.textContent = lang || "code";
  const copy = document.createElement("button");
  copy.className = "copy";
  copy.type = "button";
  copy.textContent = "Copy";
  copy.onclick = async () => {
    let done = true;
    try {
      await navigator.clipboard.writeText(code.textContent);
    } catch {
      done = false; // clipboard blocked: select the text so Ctrl+C works
      const range = document.createRange();
      range.selectNodeContents(code);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
    }
    copy.textContent = done ? "Copied" : "Press Ctrl+C";
    setTimeout(() => (copy.textContent = "Copy"), 1500);
  };
  head.append(label, copy);
  pre.replaceWith(box);
  box.append(head, pre);
}

function bubble(role, text) {
  const el = document.createElement("div");
  el.className = "msg " + role;
  if (role === "model") renderMarkdown(el, text);
  else el.textContent = text;
  $("log").append(el);
  el.scrollIntoView({ block: "nearest" });
  return el;
}

function setBusy(on) {
  document.querySelectorAll("#send, #new-chat, #logout, .convo button").forEach((b) => (b.disabled = on));
}

function showAuth() {
  $("chat").hidden = true;
  $("auth").hidden = false;
  $("log").replaceChildren();
  $("convos").replaceChildren();
  $("input").value = "";
  currentId = null;
}

function renderList(list) {
  const nav = $("convos");
  nav.replaceChildren();
  if (!list.length) {
    const p = document.createElement("p");
    p.className = "empty";
    p.textContent = "No chats yet";
    nav.append(p);
  }
  for (const c of list) {
    const row = document.createElement("div");
    row.className = "convo" + (c.id === currentId ? " active" : "");
    const open = document.createElement("button");
    open.className = "open";
    open.textContent = c.title;
    open.title = c.title;
    open.onclick = () => openChat(c.id, c.title);
    const del = document.createElement("button");
    del.className = "del";
    del.textContent = "✕";
    del.setAttribute("aria-label", "Delete chat " + c.title);
    del.onclick = () => removeChat(c.id);
    row.append(open, del);
    nav.append(row);
  }
}

async function refreshList() {
  renderList(await api("conversations"));
}

function newChat() {
  currentId = null;
  $("title").textContent = "New chat";
  $("log").replaceChildren();
  $("chat-error").textContent = "";
  $("chat").classList.remove("open");
  document.querySelectorAll(".convo.active").forEach((r) => r.classList.remove("active"));
  $("input").focus();
}

async function openChat(id, title) {
  $("chat-error").textContent = "";
  $("chat").classList.remove("open");
  try {
    const msgs = await api(`conversations/${id}/messages`);
    currentId = id;
    $("title").textContent = title;
    $("log").replaceChildren();
    msgs.forEach((m) => bubble(m.role, m.content));
    $("log").scrollTop = $("log").scrollHeight;
    await refreshList();
  } catch (err) {
    if (err.status === 401) return showAuth();
    $("chat-error").textContent = err.message;
    refreshList().catch(() => {});
  }
}

async function removeChat(id) {
  if (!confirm("Delete this chat?")) return;
  try {
    await api(`conversations/${id}`, "DELETE");
    if (id === currentId) newChat();
    await refreshList();
  } catch (err) {
    if (err.status === 401) return showAuth();
    $("chat-error").textContent = err.message;
  }
}

async function showChat(user) {
  $("auth").hidden = true;
  $("chat").hidden = false;
  $("who").textContent = user.name;
  $("auth-form").reset();
  newChat();
  await refreshList();
}

$("toggle").onclick = () => {
  signup = !signup;
  $("name").hidden = !signup;
  $("name").required = signup;
  if (signup) $("password").minLength = 8;
  else $("password").removeAttribute("minlength");
  $("password").autocomplete = signup ? "new-password" : "current-password";
  $("auth-title").textContent = signup ? "Create your account" : "Log in to start chatting";
  $("auth-form").querySelector("button").textContent = signup ? "Sign up" : "Log in";
  $("toggle").textContent = signup ? "Have an account? Log in" : "New here? Create an account";
  $("auth-error").textContent = "";
};

$("auth-form").onsubmit = async (e) => {
  e.preventDefault();
  $("auth-error").textContent = "";
  const body = { email: $("email").value, password: $("password").value };
  if (signup) body.name = $("name").value;
  try {
    await showChat(await api(signup ? "signup" : "login", "POST", body));
  } catch (err) {
    $("auth-error").textContent = err.message;
  }
};

$("chat-form").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("input").value.trim();
  if (!text || $("send").disabled) return;
  $("chat-error").textContent = "";
  setBusy(true);
  $("input").value = "";
  const sentIn = currentId;
  const mine = bubble("user", text);
  const wait = bubble("model", "Thinking…");
  try {
    const data = await api("chat", "POST", { message: text, conversation_id: sentIn });
    renderMarkdown(wait, data.reply);
    currentId = data.conversation_id;
    $("title").textContent = data.title;
    wait.scrollIntoView({ block: "start" });
    await refreshList();
  } catch (err) {
    mine.remove();
    wait.remove();
    if (err.status === 401) return showAuth();
    if (err.status === 404) {
      newChat();
      refreshList().catch(() => {});
    }
    $("input").value = text;
    $("chat-error").textContent = err.message;
  } finally {
    setBusy(false);
  }
};

$("input").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("chat-form").requestSubmit();
  }
};

$("new-chat").onclick = newChat;
$("menu").onclick = () => $("chat").classList.add("open");
$("scrim").onclick = () => $("chat").classList.remove("open");

$("logout").onclick = async () => {
  try {
    await api("logout", "POST");
    showAuth();
  } catch (err) {
    $("chat-error").textContent = err.message;
  }
};

api("me").then(showChat).catch(showAuth);
