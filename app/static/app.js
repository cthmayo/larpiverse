// Voting + "translating…" button state. No framework.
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

document.querySelectorAll("form.translating-form").forEach((form) => {
  form.addEventListener("submit", () => {
    const b = form.querySelector("button");
    if (b) { b.disabled = true; b.textContent = "Translating across worlds…"; }
  });
});
