"use strict";
const messages = JSON.parse(document.body.dataset.messages);
const notice = document.querySelector("#notice");
function report(message, error = false) {
  notice.textContent = message;
  notice.classList.toggle("error", error);
  notice.hidden = false;
  notice.scrollIntoView({block: "nearest"});
}
async function api(path, options) {
  let res;
  try {
    res = await fetch(path, options);
  } catch {
    throw new Error(messages.network);
  }
  if (!res.ok) {
    const labels = {409: messages.conflict, 422: messages.invalid,
      413: messages.too_large, 404: messages.not_found};
    throw new Error(labels[res.status] || messages.error);
  }
  return res.status === 204 ? null : res.json();
}
const json = (method, data) => ({
  method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
});
async function withButton(button, action) {
  if (button.disabled) return;
  button.disabled = true;
  try { await action(); }
  catch (error) { report(error.message || messages.error, true); }
  finally { button.disabled = false; }
}
document.querySelectorAll("[data-language]").forEach(button => {
  button.addEventListener("click", () => {
    const url = new URL(window.location.href);
    url.searchParams.set("lang", button.dataset.language);
    const dirtyForm = document.querySelector("#product-form");
    if (dirtyForm && dirtyForm.dataset.dirty === "true" && !window.confirm(document.body.dataset.lang === "hi" ? "बिना सेव किए भाषा बदलें?" : "Switch language without saving changes?")) return;
    window.location.assign(url.href);
  });
});
const productForm = document.querySelector("#product-form");
if (productForm) {
  productForm.addEventListener("input", () => productForm.dataset.dirty = "true");
  productForm.addEventListener("submit", event => {
    event.preventDefault();
    withButton(productForm.querySelector("button[type=submit]"), async () => {
      const fields = new FormData(productForm);
      const photo = fields.get("photo");
      fields.delete("photo");
      const data = Object.fromEntries(fields);
      data.minimum_stock = Number(data.minimum_stock);
      data.target_stock = Number(data.target_stock);
      data.supplier_id = data.supplier_id ? Number(data.supplier_id) : null;
      if (data.target_stock < data.minimum_stock) throw new Error(messages.invalid);
      if (photo && photo.size > 5 * 1024 * 1024) throw new Error(messages.too_large);
      const id = productForm.dataset.id;
      const saved = await api(id ? "/api/products/" + id : "/api/products", json(id ? "PATCH" : "POST", data));
      if (!id && photo && photo.size) {
        try {
          const upload = new FormData();
          upload.append("photo", photo);
          await api("/api/products/" + saved.id + "/photo", {method: "POST", body: upload});
        } catch {
          // Product was saved; move to edit page so retrying never creates a duplicate.
          sessionStorage.setItem("kirana_photo_failed", "1");
          window.location.assign("/products/" + saved.id + "/edit");
          return;
        }
      }
      window.location.assign("/");
    });
  });
}
if (sessionStorage.getItem("kirana_photo_failed")) {
  sessionStorage.removeItem("kirana_photo_failed");
  report(messages.photo_failed, true);
}
const photoForm = document.querySelector("#photo-form");
if (photoForm) photoForm.addEventListener("submit", event => {
  event.preventDefault();
  withButton(photoForm.querySelector("button"), async () => {
    const body = new FormData(photoForm);
    if (body.get("photo").size > 5 * 1024 * 1024) throw new Error(messages.too_large);
    await api("/api/products/" + photoForm.dataset.id + "/photo", {method: "POST", body});
    window.location.reload();
  });
});
document.querySelectorAll("form[data-api]").forEach(form => {
  form.addEventListener("submit", event => {
    event.preventDefault();
    withButton(form.querySelector("button"), async () => {
      await api(form.dataset.api, json(form.dataset.method, Object.fromEntries(new FormData(form))));
      window.location.reload();
    });
  });
});
document.querySelectorAll("[data-action]").forEach(button => {
  button.addEventListener("click", () => {
    const {action, id} = button.dataset;
    const base = "/api/products/" + id;
    if (action === "archive" && !confirm(messages.archive_confirm)) return;
    if (action === "remove-photo" && !confirm(messages.remove_confirm)) return;
    withButton(button, async () => {
      if (action === "archive") await api(base, {method: "DELETE"});
      if (action === "restore") await api(base + "/restore", {method: "POST"});
      if (action === "remove-photo") await api(base + "/photo", {method: "DELETE"});
      window.location.reload();
    });
  });
});
