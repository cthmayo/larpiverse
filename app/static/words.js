// Word game: grid + keyboard. The server holds the answer and scores every guess.
(() => {
  const root = document.getElementById("words");
  if (!root) return;
  const board = JSON.parse(root.dataset.board);
  const grid = document.getElementById("words-grid");
  const toast = document.getElementById("words-toast");
  const end = document.getElementById("words-end");
  const endMsg = document.getElementById("words-end-msg");
  const kb = document.getElementById("words-kb");
  const LABEL = { hit: "correct spot", near: "in the word, wrong spot", miss: "not in the word" };
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let row = board.rows.length;   // index of the row being typed
  let current = "";
  let busy = false;
  let status = board.status;

  // ---------- build grid ----------
  const tiles = [];
  for (let r = 0; r < board.max_guesses; r++) {
    const rowEl = document.createElement("div");
    rowEl.className = "words-row";
    rowEl.setAttribute("role", "row");
    const rowTiles = [];
    for (let c = 0; c < board.length; c++) {
      const t = document.createElement("div");
      t.className = "tile";
      t.setAttribute("role", "gridcell");
      rowEl.appendChild(t);
      rowTiles.push(t);
    }
    grid.appendChild(rowEl);
    tiles.push(rowTiles);
  }
  board.rows.forEach((r, i) => paintRow(i, r.word, r.result, false));
  paintKeys(board.keys);
  if (status !== "playing") showEnd(status, board.answer, false);

  function paintRow(i, word, result, animate) {
    [...word].forEach((ch, c) => {
      const t = tiles[i][c];
      t.textContent = ch.toUpperCase();
      const apply = () => {
        t.classList.add("filled", result[c]);
        t.setAttribute("aria-label", `${ch.toUpperCase()}, ${LABEL[result[c]]}`);
      };
      if (animate && !reduceMotion) {
        setTimeout(() => { t.classList.add("flip"); setTimeout(apply, 180); }, c * 260);
      } else apply();
    });
  }

  function paintKeys(keys) {
    Object.entries(keys || {}).forEach(([ch, res]) => {
      const k = kb.querySelector(`[data-key="${ch}"]`);
      if (!k) return;
      k.classList.remove("hit", "near", "miss");
      k.classList.add(res);
    });
  }

  function renderTyping() {
    if (row >= board.max_guesses) return;
    tiles[row].forEach((t, c) => {
      t.textContent = (current[c] || "").toUpperCase();
      t.classList.toggle("typed", c < current.length);
    });
  }

  let toastTimer = null;
  function say(msg, ms = 1800) {
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    if (ms) toastTimer = setTimeout(() => toast.classList.remove("show"), ms);
  }

  function shake() {
    const el = grid.children[row];
    el.classList.remove("shake"); void el.offsetWidth; el.classList.add("shake");
  }

  function showEnd(st, answer, delay) {
    const show = () => {
      endMsg.textContent = st === "won"
        ? root.dataset.msgWin
        : `${root.dataset.msgLose} ${root.dataset.msgAnswer} ${answer.toUpperCase()}`;
      end.hidden = false;
      kb.classList.add("done");
      end.querySelector("button")?.focus();
    };
    delay ? setTimeout(show, board.length * 260 + 400) : show();
  }

  // ---------- input ----------
  async function submit() {
    if (busy || status !== "playing") return;
    if (current.length !== board.length) { shake(); say(root.dataset.msgShort); return; }
    busy = true;
    try {
      const res = await fetch("/words/guess", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
        body: JSON.stringify({ guess: current }),
      });
      const data = await res.json().catch(() => ({}));
      if (!data.ok) { shake(); say(data.error || "…"); return; }
      paintRow(row, current, data.result, true);
      setTimeout(() => paintKeys(data.keys), reduceMotion ? 0 : board.length * 260 + 200);
      board.rows.push({ word: current, result: data.result });
      row += 1; current = ""; status = data.status;
      if (status !== "playing") {
        showEnd(status, data.answer, !reduceMotion);
        if (data.coins_earned || data.coins_capped) {  // $LARPIV reward for a won round
          const el = document.getElementById("words-coins");
          el.textContent = data.coins_earned ? root.dataset.msgCoins.replace("{n}", data.coins_earned) : root.dataset.msgCapped;
          setTimeout(() => {
            el.hidden = false;
            document.querySelectorAll("[data-coin-balance]").forEach((b) => { b.textContent = data.balance; });
          }, reduceMotion ? 0 : board.length * 260 + 500);
        }
        if (data.streak !== undefined) {  // logged-in players see their streak
          const el = document.getElementById("words-streak");
          el.textContent = root.dataset.msgStreak.replace("{n}", data.streak).replace("{b}", data.best_streak);
          setTimeout(() => { el.hidden = false; }, reduceMotion ? 0 : board.length * 260 + 400);
        }
      }
    } catch (_) {
      say("…"); shake();
    } finally {
      busy = false;
    }
  }

  function press(key) {
    if (status !== "playing" || busy) return;
    if (key === "enter") return submit();
    if (key === "back") { current = current.slice(0, -1); return renderTyping(); }
    if (/^[a-z]$/.test(key) && current.length < board.length) { current += key; renderTyping(); }
  }

  kb.addEventListener("click", (e) => {
    const k = e.target.closest(".kb-key");
    if (k) { press(k.dataset.key); k.blur(); }
  });
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest("input, textarea")) return;
    if (e.key === "Enter") { e.preventDefault(); press("enter"); }
    else if (e.key === "Backspace") { e.preventDefault(); press("back"); }
    else if (/^[a-zA-Z]$/.test(e.key)) press(e.key.toLowerCase());
  });

  // ---------- share ----------
  document.getElementById("words-share").addEventListener("click", async () => {
    const sym = { hit: "🟢", near: "🟡", miss: "⚫" };
    const score = status === "won" ? board.rows.length : "X";
    const text = `LARPiverse · ${root.dataset.shareTitle} ${score}/${board.max_guesses}\n` +
                 board.rows.map((r) => r.result.map((x) => sym[x]).join("")).join("\n");
    try { await navigator.clipboard.writeText(text); }
    catch (_) {
      const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta);
      ta.select(); document.execCommand("copy"); ta.remove();
    }
    say(root.dataset.msgCopied);
  });

  renderTyping();
})();
