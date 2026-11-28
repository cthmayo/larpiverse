// Reels: endless snap-scrolling YouTube Shorts for the viewer's world.
// Only the on-screen slide has a live YouTube player; others show a thumbnail (fast + light).
(() => {
  const wrap = document.getElementById("reels");
  const feed = document.getElementById("reel-feed");
  if (!wrap || !feed) return;
  const status = document.getElementById("reel-status");
  const soundBtn = document.getElementById("reel-sound");

  let loading = false, muted = true, active = null;
  let seen = [];
  try { seen = JSON.parse(sessionStorage.getItem("reels-seen") || "[]"); } catch (_) { seen = []; }
  const remember = (id) => {
    if (seen.includes(id)) return;
    seen.push(id); seen = seen.slice(-400);
    try { sessionStorage.setItem("reels-seen", JSON.stringify(seen)); } catch (_) { /* private mode */ }
  };

  const slides = () => [...feed.querySelectorAll(".reel")];

  // ---- Stats: reels watched + distance scrolled, reported in small batches (logged-in only) ----
  const loggedIn = wrap.dataset.loggedIn === "yes";
  let pendingWatched = 0, pendingPx = 0, lastTop = feed.scrollTop;
  const watchedHere = new Set();
  feed.addEventListener("scroll", () => {
    pendingPx += Math.abs(feed.scrollTop - lastTop);
    lastTop = feed.scrollTop;
  }, { passive: true });
  function flushStats(useBeacon) {
    if (!loggedIn || (!pendingWatched && pendingPx < 1)) return;
    const body = JSON.stringify({ watched: pendingWatched, px: Math.round(pendingPx) });
    pendingWatched = 0; pendingPx = 0;
    if (useBeacon && navigator.sendBeacon) {
      navigator.sendBeacon("/reels/stats", new Blob([body], { type: "application/json" }));
    } else {
      fetch("/reels/stats", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
                              body, keepalive: true }).catch(() => {});
    }
  }
  setInterval(() => flushStats(false), 15000);
  document.addEventListener("visibilitychange", () => { if (document.hidden) flushStats(true); });
  window.addEventListener("pagehide", () => flushStats(true));

  function ytCommand(iframe, func) {
    iframe?.contentWindow?.postMessage(JSON.stringify({ event: "command", func, args: [] }), "*");
  }

  function activate(slide) {
    if (active === slide || slide.dataset.gone) return;
    if (active) deactivate(active);
    active = slide;
    const id = slide.dataset.vid;
    remember(id);
    if (!watchedHere.has(id)) { watchedHere.add(id); pendingWatched += 1; }
    const frame = slide.querySelector(".reel-frame");
    const iframe = document.createElement("iframe");
    iframe.src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}?autoplay=1&mute=1&playsinline=1` +
                 `&loop=1&playlist=${encodeURIComponent(id)}&controls=1&rel=0&modestbranding=1&enablejsapi=1`;
    iframe.title = slide.querySelector(".reel-title")?.textContent || "Video";
    iframe.allow = "autoplay; encrypted-media; picture-in-picture";
    iframe.allowFullscreen = true;
    iframe.addEventListener("load", () => {
      // Ask the player to send us its events (we only care about errors, e.g. a video that was
      // deleted or had embedding turned off after it entered the pool).
      iframe.contentWindow?.postMessage(JSON.stringify({ event: "listening", id: id, channel: "widget" }), "*");
      if (!muted) setTimeout(() => ytCommand(iframe, "unMute"), 400);
    });
    frame.querySelector(".reel-thumb").hidden = true;
    frame.appendChild(iframe);
    // Load more when we're 3 from the end.
    if (slides().indexOf(slide) >= slides().length - 3) loadMore();
  }

  function deactivate(slide) {
    slide.querySelector("iframe")?.remove();
    const thumb = slide.querySelector(".reel-thumb");
    if (thumb) thumb.hidden = false;
  }

  // A broken video (YouTube error 100/101/150 = removed / not embeddable): skip it automatically.
  window.addEventListener("message", (e) => {
    if (!/youtube(-nocookie)?\.com$/.test(new URL(e.origin).hostname)) return;
    let data;
    try { data = typeof e.data === "string" ? JSON.parse(e.data) : e.data; } catch (_) { return; }
    if (data?.event !== "onError" || !active) return;
    const slide = active;
    if (slide.querySelector("iframe")?.contentWindow !== e.source) return;
    deactivate(slide);
    slide.dataset.gone = "1";
    slide.querySelector(".reel-frame").innerHTML = `<p class="reel-gone">${wrap.dataset.unavailable}</p>`;
    setTimeout(() => slide.nextElementSibling?.scrollIntoView({ behavior: "smooth" }), 700);
  });

  const observer = new IntersectionObserver((entries) => {
    entries.forEach((e) => { if (e.isIntersecting && e.intersectionRatio >= 0.6) activate(e.target); });
  }, { root: feed, threshold: [0.6] });

  async function loadMore() {
    if (loading) return;
    loading = true;
    try {
      const res = await fetch(`/reels/more?seen=${encodeURIComponent(seen.join(","))}`, { headers: { "X-Requested-With": "fetch" } });
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      if (!data.count) {
        if (!slides().length && status) status.textContent = wrap.dataset.empty;
        return;
      }
      status?.remove();
      const tpl = document.createElement("template");
      tpl.innerHTML = data.html.trim();
      const known = new Set(slides().map((s) => s.dataset.vid));
      tpl.content.querySelectorAll(".reel").forEach((s) => {
        if (known.has(s.dataset.vid)) return;  // no duplicates in one session
        feed.appendChild(s);
        observer.observe(s);
      });
    } catch (_) {
      if (!slides().length && status) status.textContent = wrap.dataset.error;
    } finally {
      loading = false;
    }
  }

  // Sound: browsers only allow autoplay muted; one tap turns sound on for this and later reels.
  soundBtn.addEventListener("click", () => {
    muted = !muted;
    soundBtn.setAttribute("aria-pressed", String(!muted));
    soundBtn.firstChild.textContent = muted ? "🔇 " : "🔊 ";
    ytCommand(active?.querySelector("iframe"), muted ? "mute" : "unMute");
  });

  // Keyboard: up/down (or j/k) moves one reel.
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea")) return;
    const list = slides(), i = list.indexOf(active);
    if (["ArrowDown", "j", "PageDown"].includes(e.key) && i < list.length - 1) { e.preventDefault(); list[i + 1].scrollIntoView({ behavior: "smooth" }); }
    if (["ArrowUp", "k", "PageUp"].includes(e.key) && i > 0) { e.preventDefault(); list[i - 1].scrollIntoView({ behavior: "smooth" }); }
  });

  // Report: hide this reel for everyone and move on.
  feed.addEventListener("click", async (e) => {
    const btn = e.target.closest(".reel-report");
    if (!btn) return;
    btn.disabled = true;
    const res = await fetch(`/reels/${btn.dataset.id}/report`, { method: "POST", headers: { "X-Requested-With": "fetch" } });
    if (!res.ok) { btn.disabled = false; return; }
    const slide = btn.closest(".reel");
    const next = slide.nextElementSibling;
    deactivate(slide);
    slide.dataset.gone = "1";
    slide.querySelector(".reel-frame").innerHTML = `<p class="reel-gone">${wrap.dataset.reported}</p>`;
    next?.scrollIntoView({ behavior: "smooth" });
  });

  loadMore();
})();
