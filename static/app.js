// ── Config ─────────────────────────────────────────────────────────────────
marked.setOptions({ breaks: true, gfm: true });

// The assistant's avatar shows the church's configured bot name, not a generic
// "AI" — declared up here because the message renderers below reference it.
const BOT_INITIAL = ((window.BOT_NAME || "Wesley").trim()[0] || "W").toUpperCase();

// ── State ──────────────────────────────────────────────────────────────────
let currentConversationId = null;

// ── DOM refs ───────────────────────────────────────────────────────────────
const messagesEl       = document.getElementById("messages");
const inputField       = document.getElementById("inputField");
const sendBtn          = document.getElementById("sendBtn");
const newChatBtn       = document.getElementById("newChatBtn");
const refreshBtn       = document.getElementById("refreshBtn");
const sidebar          = document.getElementById("sidebar");
const backdrop         = document.getElementById("sidebarBackdrop");
const hamburgerBtn     = document.getElementById("hamburgerBtn");
const mobileNewChatBtn = document.getElementById("mobileNewChatBtn");
const convList         = document.getElementById("convList");

// ── Utilities ──────────────────────────────────────────────────────────────
function esc(str) {
  return String(str)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function renderMd(text) {
  return DOMPurify.sanitize(marked.parse(text));
}

function scrollBottom() {
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function hideGreeting() {
  const g = document.getElementById("greeting");
  if (g) g.remove();
}

// ── Append helpers ─────────────────────────────────────────────────────────
function appendUserMsg(text) {
  hideGreeting();
  const row = document.createElement("div");
  row.className = "msg-row user";
  row.innerHTML = `
    <div class="msg-body">
      <div class="msg-bubble user">${esc(text)}</div>
    </div>`;
  messagesEl.appendChild(row);
  scrollBottom();
}

function appendAssistantMsg(text, sources, targetRow) {
  // When streaming, the row already holds the text being read — fill it in
  // place rather than swapping in a new node.
  const row = targetRow || document.createElement("div");
  row.className = "msg-row assistant";

  const sourcesHtml = sources && sources.length
    ? `<div class="msg-source-block"><span class="msg-source-label">Sources</span><div class="msg-sources">${
        sources.map(s => {
          const detail = s.location ? ` · ${esc(s.location)}` : "";
          const content = `<span class="chip-dot"></span>${esc(s.title)}${detail}`;
          return s.url
            ? `<a class="source-chip" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer" title="Open ${esc(s.title)}">${content}</a>`
            : `<span class="source-chip" title="${esc(s.title)}${detail}">${content}</span>`;
        }).join("")
      }</div></div>`
    : "";

  row.innerHTML = `
    <div class="msg-avatar assistant">${BOT_INITIAL}</div>
    <div class="msg-body">
      <div class="msg-bubble assistant">
        <div class="assistant-text">${renderMd(text)}</div>
      </div>
      ${sourcesHtml}
    </div>`;
  if (!targetRow) messagesEl.appendChild(row);
  scrollBottom();
}

// Start an empty assistant row that streamed text is written into.
function beginAssistantStream() {
  const row = document.createElement("div");
  row.className = "msg-row assistant";
  row.innerHTML = `
    <div class="msg-avatar assistant">${BOT_INITIAL}</div>
    <div class="msg-body">
      <div class="msg-bubble assistant">
        <div class="assistant-text"></div>
      </div>
    </div>`;
  messagesEl.appendChild(row);
  scrollBottom();
  return row;
}

function showTyping() {
  const row = document.createElement("div");
  row.className = "msg-row assistant";
  row.id = "typingRow";
  row.innerHTML = `
    <div class="msg-avatar assistant">${BOT_INITIAL}</div>
    <div class="msg-body">
      <div class="typing"><span></span><span></span><span></span></div>
    </div>`;
  messagesEl.appendChild(row);
  scrollBottom();
}

function removeTyping() { document.getElementById("typingRow")?.remove(); }

function appendError(msg) {
  const row = document.createElement("div");
  row.className = "error-row";
  row.innerHTML = `
    <div class="error-bubble">
      <span class="error-icon"><svg class="ico"><use href="#i-alert"></use></svg></span>
      <span>${esc(msg)}</span>
    </div>`;
  messagesEl.appendChild(row);
  scrollBottom();
}

// ── Send message ───────────────────────────────────────────────────────────
async function sendMessage() {
  const text = inputField.value.trim();
  if (!text || sendBtn.disabled) return;

  inputField.value = "";
  inputField.style.height = "auto";
  sendBtn.disabled = true;

  appendUserMsg(text);
  showTyping();
  closeSidebar();

  let streamRow = null;
  let textEl = null;
  let accumulated = "";
  let finished = false;

  const fail = (msg) => {
    removeTyping();
    if (streamRow && streamRow.parentNode) streamRow.parentNode.removeChild(streamRow);
    appendError(msg || "Something went wrong. Please try again.");
  };

  const handleEvent = (payload) => {
    if (payload.type === "delta") {
      if (!streamRow) {
        removeTyping();
        streamRow = beginAssistantStream();
        textEl = streamRow.querySelector(".assistant-text");
      }
      accumulated += payload.text || "";
      textEl.innerHTML = renderMd(accumulated);
      scrollBottom();
    } else if (payload.type === "done") {
      finished = true;
      removeTyping();
      if (!streamRow) streamRow = beginAssistantStream();
      appendAssistantMsg(accumulated, payload.sources, streamRow);
      currentConversationId = payload.conversation_id;
      loadConversations();
    } else if (payload.type === "error") {
      finished = true;
      fail(payload.error);
    }
  };

  try {
    const res = await fetch("/api/chat/stream", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ question: text, conversation_id: currentConversationId }),
    });

    if (res.status === 401) { removeTyping(); window.location.href = "/login"; return; }

    // Rejections (rate limit, lapsed billing, bad input) come back as JSON.
    if (!res.ok || !res.body) {
      const err = await res.json().catch(() => ({}));
      fail(err.error);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();
      for (const part of parts) {
        const line = part.replace(/^data: /, "").trim();
        if (!line) continue;
        try { handleEvent(JSON.parse(line)); } catch {}
      }
    }
    if (!finished) fail("The connection ended before the answer finished.");
  } catch {
    if (!finished) fail("Network error — please try again.");
  } finally {
    sendBtn.disabled = !inputField.value.trim();
    inputField.focus();
  }
}

// ── Conversations sidebar ──────────────────────────────────────────────────
async function loadConversations() {
  try {
    const res = await fetch("/api/conversations");
    if (!res.ok) return;
    const data = await res.json();
    renderConvList(data.conversations);
  } catch {
    // silently ignore — sidebar is non-critical
  }
}

function renderConvList(conversations) {
  if (!convList) return;
  if (!conversations.length) {
    convList.innerHTML = '<div class="doc-empty">No conversations yet.</div>';
    return;
  }
  convList.innerHTML = conversations.map(c => `
    <button class="conv-item${c.id === currentConversationId ? " active" : ""}"
            data-id="${c.id}" title="${esc(c.title)}">
      <span class="conv-title">${esc(c.title)}</span>
    </button>
  `).join("");

  convList.querySelectorAll(".conv-item").forEach(btn => {
    btn.addEventListener("click", () => loadConversation(parseInt(btn.dataset.id)));
  });
}

async function loadConversation(convId) {
  try {
    const res = await fetch(`/api/conversations/${convId}/messages`);
    if (!res.ok) return;
    const data = await res.json();

    currentConversationId = convId;

    // Clear chat and render all messages
    messagesEl.innerHTML = "";
    data.messages.forEach(m => {
      if (m.role === "user") {
        appendUserMsg(m.content);
      } else {
        appendAssistantMsg(m.content, m.sources || []);
      }
    });

    // Refresh sidebar to update active state
    loadConversations();
    closeSidebar();
    inputField.focus();
  } catch {
    appendError("Could not load conversation.");
  }
}

// ── Suggestion icons paired with the 4 default starter questions ───────────
const SUG_ICONS = ["clipboard", "pen", "calendar", "heart"];

// ── New chat ───────────────────────────────────────────────────────────────
function newChat() {
  const botName    = window.BOT_NAME       || "Wesley";
  const welcomeMsg = window.WELCOME_MESSAGE || "How can I help you today?";
  const starters   = (window.STARTER_QUESTIONS && window.STARTER_QUESTIONS.length)
    ? window.STARTER_QUESTIONS
    : ["What is our volunteer policy?", "Help me draft a Sunday bulletin",
       "What events are coming up?", "Write a prayer for our newsletter"];
  const initial    = (botName.trim().charAt(0) || "W").toUpperCase();

  const sugsHTML = starters.slice(0, 4).map((q, i) =>
    `<button class="suggestion-btn"><span class="sug-icon"><svg class="ico"><use href="#i-${SUG_ICONS[i] || "message"}"></use></svg></span><span>${esc(q)}</span></button>`
  ).join("");

  currentConversationId = null;
  messagesEl.innerHTML = `
    <div class="greeting" id="greeting">
      <div class="greeting-glow"></div>
      <div class="greeting-icon">
        <div class="greeting-initial-avatar">${esc(initial)}</div>
      </div>
      <h1 class="greeting-title">${esc(welcomeMsg)}</h1>
      <p class="greeting-sub">I can answer questions, find information in your church documents, help draft communications, assist with planning, and more.</p>
      <div class="suggestions">${sugsHTML}</div>
    </div>`;
  bindSuggestions();
  loadConversations();
  inputField.focus();
}

// ── Input auto-resize ──────────────────────────────────────────────────────
inputField.addEventListener("input", () => {
  inputField.style.height = "auto";
  inputField.style.height = Math.min(inputField.scrollHeight, 180) + "px";
  sendBtn.disabled = !inputField.value.trim();
});

inputField.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});

// ── Suggestion buttons ─────────────────────────────────────────────────────
function bindSuggestions() {
  document.querySelectorAll(".suggestion-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      inputField.value = btn.querySelector("span:last-child").textContent.trim();
      inputField.dispatchEvent(new Event("input"));
      sendMessage();
    });
  });
}

// ── Sidebar toggle (mobile) ────────────────────────────────────────────────
function openSidebar() {
  sidebar.classList.add("open");
  backdrop.classList.add("visible");
  document.body.style.overflow = "hidden";
}
function closeSidebar() {
  sidebar.classList.remove("open");
  backdrop.classList.remove("visible");
  document.body.style.overflow = "";
}

// ── Event listeners ────────────────────────────────────────────────────────
sendBtn.addEventListener("click", sendMessage);
newChatBtn.addEventListener("click", newChat);
mobileNewChatBtn.addEventListener("click", () => { newChat(); closeSidebar(); });
refreshBtn.addEventListener("click", () => window.location.reload());
hamburgerBtn.addEventListener("click", openSidebar);
backdrop.addEventListener("click", closeSidebar);

// ── Init ───────────────────────────────────────────────────────────────────
bindSuggestions();
loadConversations();
inputField.focus();

// A question typed into the "Ask Wesley" bar on another page. It travels in sessionStorage, never in
// the URL, so a link from elsewhere cannot make a signed-in person send something.
const pendingQuestion = sessionStorage.getItem("wesley.ask");
if (pendingQuestion) {
  sessionStorage.removeItem("wesley.ask");
  inputField.value = pendingQuestion;
  inputField.dispatchEvent(new Event("input"));
  sendMessage();
}
