// Image uploads (profile photo, post image): shrink the picture in the browser first (phone photos
// are often >4 MB, and Vercel rejects request bodies over 4.5 MB), then send the WHOLE form (title,
// body... included). The server re-validates, strips metadata and resizes again.
(() => {
  document.querySelectorAll("[data-photo-form]").forEach((form) => {
    const field = form.dataset.fileField || "photo";
    const input = form.querySelector(`input[type=file][name="${field}"]`);
    const button = form.querySelector("button");
    if (!input) return;
    form.addEventListener("submit", async (e) => {
      const file = input.files && input.files[0];
      if (!file || !window.createImageBitmap || !window.fetch) return;  // no image / no JS help: plain post
      e.preventDefault();
      if (button) { button.disabled = true; button.textContent = button.dataset.busy || form.dataset.translating || "Uploading…"; }
      try {
        const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
        const scale = Math.min(1, 1024 / Math.max(bmp.width, bmp.height));
        const canvas = document.createElement("canvas");
        canvas.width = Math.round(bmp.width * scale);
        canvas.height = Math.round(bmp.height * scale);
        canvas.getContext("2d").drawImage(bmp, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise((ok) => canvas.toBlob(ok, "image/jpeg", 0.9));
        const data = new FormData(form);
        data.set(field, blob, "image.jpg");
        const res = await fetch(form.action, { method: "POST", body: data });
        if (res.redirected) { location.href = res.url; return; }
        document.open(); document.write(await res.text()); document.close();  // e.g. a form error page
      } catch (err) {
        form.submit();  // couldn't shrink (old browser / odd format): let the server try
      }
    });
  });
})();
