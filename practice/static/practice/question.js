// Tell the server when something is copied, cut, pasted or dropped, and when an open question is left.
// Nothing is blocked: keyboard and assistive technology work as usual. The server keeps the record.
const form = document.querySelector("[data-question]");
if (form) {
  const token = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const notice = document.querySelector("[data-notice]");
  const why = notice.querySelector("[data-why]");
  const words = { left: "you left the question", clipboard: "something was copied, cut, pasted or dropped" };
  let submitting = false;

  const record = (reason) => {
    // Submitting also unloads the page, and is not leaving.
    if (submitting) return;
    const body = new FormData();
    body.append("csrfmiddlewaretoken", token);
    body.append("reason", reason);
    // keepalive lets the request finish while the page is closing.
    fetch(form.dataset.question, { method: "POST", body, keepalive: true }).catch(() => {});
    if (notice.hidden) {
      why.textContent = words[reason];
      notice.hidden = false;
    }
  };

  form.addEventListener("submit", () => { submitting = true; });
  // Leaving the page only matters while the server says so.
  if ("away" in form.dataset) {
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") record("left"); });
    window.addEventListener("blur", () => record("left"));
    window.addEventListener("pagehide", () => record("left"));
  }
  for (const type of ["copy", "cut", "paste", "drop"]) document.addEventListener(type, () => record("clipboard"));
  // A page restored by the Back button may be out of date.
  window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
}
