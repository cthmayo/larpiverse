// Voting, "translating…" button state, and long-press English tooltips. No framework.

// ---- Voting ----
document.addEventListener("click", async (e) => {
  const btn = e.target.closest("button.vote");
  if (!btn || btn.disabled) return;
  const box = btn.closest(".votebox");
  const value = parseInt(btn.dataset.value, 10);
  try {
    const res = await fetch("/vote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type: box.dataset.type, id: parseInt(box.dataset.id, 10), value }),
    });
    if (res.status === 401) { window.location = "/login"; return; }
    if (!res.ok) return;
    const data = await res.json();
    box.querySelector(".score").textContent = data.score;
    box.querySelector(".up").classList.toggle("active", data.my_vote === 1);
    box.querySelector(".down").classList.toggle("active", data.my_vote === -1);
  } catch (err) {
    console.error(err);
  }
});

// ---- Live character counters (e.g. the bio box): <textarea data-counter="id-of-counter"> ----
document.querySelectorAll("textarea[data-counter]").forEach((ta) => {
  const out = document.getElementById(ta.dataset.counter);
  if (!out) return;
  const update = () => {
    const max = parseInt(ta.getAttribute("maxlength"), 10);
    out.textContent = `${ta.value.length}/${max}`;
    out.classList.toggle("near-limit", ta.value.length > max * 0.9);
  };
  ta.addEventListener("input", update);
  update();
});

// ---- Unread-messages badge in the top bar: refresh every 30s (chat pages refresh it via dm.js) ----
(() => {
  const badges = document.querySelectorAll("[data-unread-badge]");
  if (!badges.length || document.getElementById("chat")) return;
  async function refresh() {
    if (document.hidden) return;
    try {
      const res = await fetch("/messages/unread", { headers: { "X-Requested-With": "fetch" } });
      if (!res.ok) return;
      const { count, notifications } = await res.json();
      badges.forEach((b) => { b.hidden = !count; b.textContent = count > 9 ? "9+" : String(count); });
      document.querySelectorAll("[data-notify-badge]").forEach((b) => {
        b.hidden = !notifications; b.textContent = notifications > 9 ? "9+" : String(notifications || 0);
      });
    } catch (_) { /* offline */ }
  }
  setInterval(refresh, 30000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();

// ---- Account search in the Friends panel: live top-k results as you type ----
document.querySelectorAll("[data-user-search]").forEach((form) => {
  const input = form.querySelector("input[name=q]");
  const out = form.parentElement.querySelector("[data-user-results]");
  let timer = null, seq = 0;
  async function run() {
    const q = input.value.trim();
    const mine = ++seq;
    if (!q) { out.innerHTML = ""; return; }
    try {
      const params = new URLSearchParams({ q, next: location.pathname });
      const res = await fetch("/users/search?" + params, { headers: { "X-Requested-With": "fetch" } });
      if (!res.ok || mine !== seq) return;          // a newer keystroke won
      out.innerHTML = (await res.json()).html;      // server-rendered and escaped
    } catch (_) { /* offline */ }
  }
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(run, 200); });
  form.addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); run(); });
});

// ---- Mobile ☰ menu: close when tapping anywhere else ----
document.addEventListener("click", (e) => {
  document.querySelectorAll("details.menu[open]").forEach((m) => {
    if (!m.contains(e.target)) m.removeAttribute("open");
  });
});

// ---- Submit buttons show a themed "translating…" while the LLM works ----
document.querySelectorAll("form.translating-form").forEach((form) => {
  form.addEventListener("submit", () => {
    const b = form.querySelector("button");
    if (b) { b.disabled = true; b.textContent = form.dataset.translating || "Translating across worlds…"; }
  });
});

// ---- Long-press a themed word (touch screens) to see the English ----
(() => {
  const HOLD_MS = 450, MOVE_TOLERANCE = 10, SHOW_MS = 1800;
  let timer = null, startX = 0, startY = 0, target = null, suppressClick = false, tip = null, hideTimer = null;

  function hideTip() {
    if (tip) { tip.remove(); tip = null; }
    clearTimeout(hideTimer);
  }

  function showTip(el) {
    hideTip();
    tip = document.createElement("div");
    tip.className = "ui-tip";
    tip.setAttribute("role", "tooltip");
    tip.textContent = el.dataset.en;
    document.body.appendChild(tip);
    const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect();
    let left = r.left + r.width / 2 - t.width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - t.width - 8));
    let top = r.top - t.height - 8;
    if (top < 8) top = r.bottom + 8;
    tip.style.left = `${left}px`;
    tip.style.top = `${top}px`;
    if (navigator.vibrate) navigator.vibrate(10);
  }

  function cancel() {
    clearTimeout(timer);
    timer = null;
    if (target) target.classList.remove("ui-pressing");
    target = null;
  }

  document.addEventListener("touchstart", (e) => {
    const el = e.target.closest(".ui[data-en]");
    if (!el || e.touches.length !== 1) return;
    cancel();
    target = el;
    startX = e.touches[0].clientX;
    startY = e.touches[0].clientY;
    el.classList.add("ui-pressing");
    timer = setTimeout(() => {
      timer = null;
      suppressClick = true;  // the tap that ends this press must not follow the link / press the button
      showTip(el);
    }, HOLD_MS);
  }, { passive: true });

  document.addEventListener("touchmove", (e) => {
    if (!timer) return;
    const t = e.touches[0];
    if (Math.abs(t.clientX - startX) > MOVE_TOLERANCE || Math.abs(t.clientY - startY) > MOVE_TOLERANCE) cancel();
  }, { passive: true });

  document.addEventListener("touchend", (e) => {
    const wasLongPress = suppressClick;
    cancel();
    if (wasLongPress) {
      e.preventDefault();  // stops the synthetic click on most browsers…
      hideTimer = setTimeout(hideTip, SHOW_MS);
      setTimeout(() => { suppressClick = false; }, 400);  // never swallow a later, genuine tap
    }
  });
  document.addEventListener("touchcancel", cancel);

  // …and this catches it everywhere else.
  document.addEventListener("click", (e) => {
    if (suppressClick) {
      suppressClick = false;
      e.preventDefault();
      e.stopImmediatePropagation();
    }
  }, true);

  // Long-press would otherwise open the browser's own context menu on links.
  document.addEventListener("contextmenu", (e) => {
    if (e.target.closest(".ui[data-en]") && (timer || tip)) e.preventDefault();
  });

  window.addEventListener("scroll", hideTip, { passive: true });
})();
