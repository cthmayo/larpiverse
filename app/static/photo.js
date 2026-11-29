// Profile photo upload: shrink the picture in the browser first (phone photos are often >4 MB, and
// Vercel rejects request bodies over 4.5 MB). The server re-validates, strips metadata and crops.
(() => {
  const form = document.querySelector("[data-photo-form]");
  if (!form) return;
  const input = form.querySelector("input[type=file]");
  const button = form.querySelector("button");
  form.addEventListener("submit", async (e) => {
    const file = input.files && input.files[0];
    if (!file || !window.createImageBitmap) return;  // no JS help: plain upload
    e.preventDefault();
    button.disabled = true;
    button.textContent = button.dataset.busy || "Uploading…";
    try {
      const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
      const scale = Math.min(1, 1024 / Math.max(bmp.width, bmp.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(bmp.width * scale);
      canvas.height = Math.round(bmp.height * scale);
      canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((ok) => canvas.toBlob(ok, "image/jpeg", 0.9));
      const data = new FormData();
      data.append("photo", blob, "photo.jpg");
      const res = await fetch(form.action, { method: "POST", body: data });
      location.href = res.url || "/settings#photo";  // follows the server's redirect (with its message)
    } catch (err) {
      form.submit();  // couldn't shrink (old browser / odd format): let the server try
    }
  });
})();
