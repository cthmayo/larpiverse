// Chat thread: send without reloading, poll for new messages, read receipts, composer UX.
// Real-time is polling (Vercel serverless has no websockets): ~4s while active, backing off when quiet.
(() => {
  const chat = document.getElementById("chat");
  if (!chat) return;
  const scroller = document.getElementById("chat-scroll");
  const list = document.getElementById("chat-list");
  const form = document.getElementById("composer");
  const input = document.getElementById("composer-text");
  const count = document.getElementById("composer-count");
  const seenEl = document.getElementById("seen");
  const pill = document.getElementById("new-pill");
  const errorEl = document.getElementById("chat-error");
  const olderBtn = document.getElementById("load-older");
  const sendBtn = form.querySelector(".send-btn");
  const isTouch = window.matchMedia("(pointer: coarse)").matches;

  let convId = chat.dataset.convId;
  let lastId = parseInt(chat.dataset.lastId || "0", 10);
  let lastDay = chat.dataset.lastDay || "";
  let firstId = chat.dataset.firstId;
  let sending = false;

  // ---------- scrolling ----------
  const nearBottom = () => scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
  const toBottom = (smooth) => scroller.scrollTo({ top: scroller.scrollHeight, behavior: smooth ? "smooth" : "auto" });
  toBottom(false);
  pill.addEventListener("click", () => { toBottom(true); pill.hidden = true; });
  scroller.addEventListener("scroll", () => { if (nearBottom()) pill.hidden = true; }, { passive: true });

  function appendHTML(html) {
    // Insert bubbles, skipping any we already have (e.g. our own message also returned by a poll).
    const tpl = document.createElement("template");
    tpl.innerHTML = html.trim();
    let added = 0;
    tpl.content.querySelectorAll("li").forEach((li) => {
      if (li.classList.contains("msg") && document.getElementById(li.id)) return;
      if (li.classList.contains("day-sep") && list.querySelector(`.day-sep[data-day="${li.dataset.day}"]`)) return;
      list.appendChild(li);
      if (li.classList.contains("msg")) added++;
    });
    const empty = list.querySelector(".chat-empty");
    if (empty && added) empty.remove();
    return added;
  }

  function setSeen(seen) { seenEl.hidden = !seen; }

  function setBadge(n) {
    document.querySelectorAll("[data-unread-badge]").forEach((b) => {
      b.hidden = !n; b.textContent = n > 9 ? "9+" : String(n);
    });
  }

  // ---------- composer ----------
  function autoGrow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
    const max = parseInt(input.getAttribute("maxlength"), 10);
    const left = max - input.value.length;
    count.hidden = left > 100;
    count.textContent = `${input.value.length}/${max}`;
  }
  input.addEventListener("input", autoGrow);
  input.addEventListener("keydown", (e) => {
    // Desktop: Enter sends, Shift+Enter = newline. Phones: Enter is a newline; use the send button.
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && !isTouch) {
      e.preventDefault();
      form.requestSubmit();
    }
  });

  function showError(msg) {
    errorEl.textContent = msg; errorEl.hidden = !msg;
  }

  form.addEventListener("submit", async (e) => {
    const text = input.value.trim();
    if (!text) { e.preventDefault(); return; }
    if (!convId) return;              // first message to someone: normal POST, server redirects to the new thread
    e.preventDefault();
    if (sending) return;
    sending = true; sendBtn.disabled = true; showError("");

    // Optimistic "translating…" bubble while the LLM rewrites the message.
    const pending = document.createElement("li");
    pending.className = "msg mine pending";
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    const t = document.createElement("div");
    t.className = "bubble-text"; t.textContent = text;
    const note = document.createElement("div");
    note.className = "bubble-note"; note.textContent = chat.dataset.translating;
    bubble.append(t, note); pending.appendChild(bubble);
    list.appendChild(pending);
    list.querySelector(".chat-empty")?.remove();
    input.value = ""; autoGrow(); toBottom(true);
    const knownMine = new Set([...list.querySelectorAll(".msg.mine[data-id]")].map((li) => li.dataset.id));

    try {
      let res, data = {};
      try {
        res = await fetch(form.action, {
          method: "POST",
          headers: { "X-Requested-With": "fetch" },
          body: new URLSearchParams({ body: text, last_day: lastDay }),
        });
        data = await res.json().catch(() => ({}));
      } catch (_) {
        res = null;                   // network dropped (e.g. phone switched networks mid-send)
      }
      if (res && res.ok && data.html) {
        pending.remove();
        appendHTML(data.html);
        lastDay = data.day || lastDay; // (lastId is left alone: the poll fetches anything in between, and dedupes ours)
        setSeen(false);                // a new message hasn't been seen yet
        toBottom(true);
        return;
      }
      if (res && res.status === 429) throw new Error(data.error || chat.dataset.slowDown);
      if (res && res.status >= 400 && res.status < 500 && data.error) throw new Error(data.error);
      // The server may have saved the message and then failed/timed out before answering.
      // Check before telling the user it failed, so they don't re-send a duplicate.
      if (await confirmSent(text, knownMine)) {
        pending.remove(); setSeen(false); toBottom(true);
        return;
      }
      throw new Error(`Couldn't send${res ? ` (${res.status})` : " (connection lost)"}. Try again.`);
    } catch (err) {
      pending.remove();
      input.value = text; autoGrow(); // give the text back so nothing is lost
      showError(err.message);
    } finally {
      sending = false; sendBtn.disabled = false; input.focus();
    }
  });

  // Did a send that "failed" actually get saved? Fetch new messages and look for a new bubble of
  // mine with exactly this text (ignoring ones that were already on screen before sending).
  async function confirmSent(text, knownMine) {
    if (!convId) return false;
    const isOurs = () => [...list.querySelectorAll(".msg.mine[data-id]")]
      .some((li) => !knownMine.has(li.dataset.id) && li.dataset.original === text);
    for (let attempt = 0; attempt < 3; attempt++) {
      if (isOurs()) return true;      // a poll may already have brought it in
      try {
        const res = await fetch(`/messages/${convId}/poll?after=${lastId}&last_day=${encodeURIComponent(lastDay)}`,
                                { headers: { "X-Requested-With": "fetch" } });
        if (res.ok) {
          const data = await res.json();
          if (data.html) appendHTML(data.html);
          lastId = data.last_id; lastDay = data.last_day || lastDay;
          if (isOurs()) return true;
        }
      } catch (_) { /* still offline */ }
      await new Promise((r) => setTimeout(r, 1500));
    }
    return false;
  }

  // ---------- load older ----------
  olderBtn?.addEventListener("click", async () => {
    olderBtn.disabled = true;
    const before = list.querySelector(".msg")?.dataset.id || firstId;
    const res = await fetch(`/messages/${convId}?before=${before}`, { headers: { "X-Requested-With": "fetch" } });
    if (!res.ok) { olderBtn.disabled = false; return; }
    const data = await res.json();
    const oldHeight = scroller.scrollHeight;
    const tpl = document.createElement("template");
    tpl.innerHTML = data.html.trim();
    // The first visible day separator may now be duplicated: drop ours if the batch ends on the same day.
    const firstSep = list.querySelector(".day-sep");
    const batchDays = [...tpl.content.querySelectorAll(".day-sep")].map((d) => d.dataset.day);
    if (firstSep && batchDays.includes(firstSep.dataset.day)) firstSep.remove();
    list.prepend(tpl.content);
    scroller.scrollTop += scroller.scrollHeight - oldHeight; // keep the view where it was
    if (!data.has_older) olderBtn.remove(); else olderBtn.disabled = false;
  });

  // ---------- polling ----------
  if (!convId) return;
  let quietSince = Date.now(), timer = null;

  async function poll() {
    timer = null;
    if (document.hidden) return;      // resumes on visibilitychange
    try {
      const res = await fetch(`/messages/${convId}/poll?after=${lastId}&last_day=${encodeURIComponent(lastDay)}`,
                              { headers: { "X-Requested-With": "fetch" } });
      if (res.ok) {
        const data = await res.json();
        const stick = nearBottom();
        if (data.html) {
          const added = appendHTML(data.html);
          if (added) {
            quietSince = Date.now();
            if (stick) toBottom(true); else pill.hidden = false;
          }
        }
        lastId = data.last_id; lastDay = data.last_day || lastDay;
        setSeen(data.seen);
        setBadge(data.unread_total);
      }
    } catch (_) { /* offline: try again later */ }
    schedule();
  }

  function schedule() {
    clearTimeout(timer);
    const quiet = Date.now() - quietSince;
    timer = setTimeout(poll, quiet > 60000 ? 15000 : 4000);
  }

  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) { quietSince = Date.now(); poll(); }
  });
  schedule();
})();
