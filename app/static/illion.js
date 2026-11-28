// -illion rarity game: prompt, 25s timer, reveal, and the mascot that travels with your score.
// The server owns the prompts, answers, scoring and the clock; this only displays them.
(() => {
  const root = document.getElementById("illion");
  if (!root) return;
  let game = JSON.parse(root.dataset.game);
  const TIERS = JSON.parse(root.dataset.tiers);
  const MSG = JSON.parse(root.dataset.msg);
  const $ = (id) => document.getElementById(id);
  const play = $("ill-play"), reveal = $("ill-reveal"), end = $("ill-end");
  const input = $("ill-input"), bar = $("ill-timer-bar"), track = $("ill-track");
  const EMOJI = { c: "⚪", u: "🟢", r: "🔵", d: "🟣", o: "🌟", "": "⚫" };
  let timer = null, deadline = 0, busy = false, pending = null;

  function moveMascot(score) {
    track.style.setProperty("--p", Math.min(1, score / game.max));
    $("ill-score").textContent = score;
  }

  function showPrompt() {
    reveal.hidden = true;
    play.hidden = false;
    $("ill-no-echo").textContent = "";
    $("ill-step").textContent = `${game.step + 1} / ${game.total}`;
    $("ill-prompt").textContent = game.prompt;
    input.value = "";
    input.disabled = false;
    input.focus({ preventScroll: true });
    startTimer(game.seconds_left);
  }

  function startTimer(seconds) {
    clearInterval(timer);
    deadline = Date.now() + seconds * 1000;
    const tick = () => {
      const left = Math.max(0, deadline - Date.now());
      bar.style.width = `${(100 * left) / (game.time_limit * 1000)}%`;
      bar.classList.toggle("low", left < 6000);
      if (left <= 0) { clearInterval(timer); submit(input.value, true); }
    };
    tick();
    timer = setInterval(tick, 100);
  }

  async function submit(answer, fromTimer) {
    if (busy) return;
    busy = true;
    clearInterval(timer);
    input.disabled = true;
    try {
      const r = await fetch("/illion/answer", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
        body: JSON.stringify({ step: game.step, answer: fromTimer && !answer.trim() ? "" : answer }),
      });
      const data = await r.json();
      if (!data.ok) { toast(data.error); if (r.status === 409) location.reload(); return; }
      if (data.retry) { noEcho(); return; }
      game = data.state;
      showReveal(data, fromTimer);
    } catch (e) {
      toast("⚠️");
      input.disabled = false;
      startTimer(Math.max(3, (deadline - Date.now()) / 1000));
    } finally {
      busy = false;
    }
  }

  // Wrong answer while time remains: shake the box, say "no echo", let them try again.
  function noEcho() {
    const form = $("ill-form"), msg = $("ill-no-echo");
    msg.textContent = MSG.no_echo;
    msg.classList.remove("show"); form.classList.remove("shake");
    void form.offsetWidth;  // restart the animations
    msg.classList.add("show"); form.classList.add("shake");
    input.disabled = false;
    input.select();
    input.focus({ preventScroll: true });
    const left = (deadline - Date.now()) / 1000;
    if (left > 0) startTimer(left); else submit("", true);
  }

  function showReveal(data, fromTimer) {
    play.hidden = true;
    reveal.hidden = false;
    const v = $("ill-verdict");
    v.className = "ill-verdict tier-" + (data.tier || "x");
    if (data.outcome === "ok") v.textContent = `${data.canonical}: ${TIERS[data.tier]} +${data.points}`;
    else if (data.outcome === "skipped" && fromTimer) v.textContent = MSG.timeout;
    else v.textContent = MSG[data.outcome] || MSG.invalid;
    const ul = $("ill-others");
    ul.replaceChildren(...data.examples.map((e) => {
      const li = document.createElement("li");
      li.className = "tier-" + e.tier;
      li.textContent = `${e.answer} · ${TIERS[e.tier]}`;
      return li;
    }));
    moveMascot(game.score);
    if (data.coins_earned) pending = MSG.coins.replace("{n}", data.coins_earned);
    else if (data.coins_capped) pending = MSG.capped;
    $("ill-next").focus({ preventScroll: true });
  }

  function next() {
    if (game.status === "playing") showPrompt();
    else showEnd();
  }

  function showEnd() {
    clearInterval(timer);
    play.hidden = true;
    reveal.hidden = true;
    end.hidden = false;
    $("ill-history").replaceChildren(...game.history.map((h) => {
      const li = document.createElement("li");
      li.className = "tier-" + (h.tier || "x");
      const p = document.createElement("span"); p.className = "meta"; p.textContent = h.prompt;
      const a = document.createElement("strong");
      a.textContent = h.points ? `${h.answer} · ${TIERS[h.tier]} +${h.points}` : (h.answer || "—") + " · 0";
      li.append(p, a);
      return li;
    }));
    if (pending) { const c = $("ill-coins"); c.textContent = pending; c.hidden = false; }
  }

  function toast(text) {
    const t = $("ill-toast");
    t.textContent = text;
    t.classList.add("show");
    setTimeout(() => t.classList.remove("show"), 2200);
  }

  $("ill-form").addEventListener("submit", (e) => { e.preventDefault(); if (input.value.trim()) submit(input.value, false); });
  $("ill-skip").addEventListener("click", () => submit("", false));
  $("ill-next").addEventListener("click", next);
  $("ill-share").addEventListener("click", async () => {
    const line = game.history.map((h) => EMOJI[h.tier || ""]).join("");
    const text = `${root.dataset.shareTitle} ${root.dataset.mascot} ${game.score} ${root.dataset.unit}\n${line}\n${location.origin}/illion`;
    try {
      if (navigator.share && matchMedia("(pointer: coarse)").matches) await navigator.share({ text });
      else { await navigator.clipboard.writeText(text); toast(MSG.copied); }
    } catch (e) { /* cancelled */ }
  });

  moveMascot(game.score);
  if (game.status === "playing") showPrompt();
  else showEnd();
})();
