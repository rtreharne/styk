// Tell the server when something is copied, cut, pasted or dropped, and when an open question is left.
// Nothing is blocked: keyboard and assistive technology work as usual. The server keeps the record.
// Inside another site's frame, tell the server, so that it uses the frame's own sign-in (web/frame.py).
// "var", because more than one of these scripts declares it on the same page.
var framed = window.top === window ? {} : { "X-STYK-Frame": "1" };
const form = document.querySelector("[data-question]");
if (form) {
  const token = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const notice = document.querySelector("[data-notice]");
  const why = notice.querySelector("[data-why]");
  const words = { left: "you left the question", clipboard: "something was copied, cut, pasted or dropped" };
  let submitting = false;
  // Looking something up in the lecture is invited, so it is not leaving the question.
  let watching = false;

  // A lecture played here takes the focus, and signs in with a window of its own: neither is leaving.
  const inPlayer = () => Boolean(document.activeElement && document.activeElement.matches("iframe[data-player]"));

  const record = (reason) => {
    // Submitting also unloads the page, and is not leaving.
    if (submitting || (reason === "left" && (watching || inPlayer()))) return;
    const body = new FormData();
    body.append("csrfmiddlewaretoken", token);
    body.append("reason", reason);
    // keepalive lets the request finish while the page is closing.
    fetch(form.dataset.question, { method: "POST", body, keepalive: true, headers: framed }).catch(() => {});
    if (notice.hidden) {
      why.textContent = words[reason];
      notice.hidden = false;
    }
  };

  form.addEventListener("submit", () => { submitting = true; });
  for (const link of document.querySelectorAll("[data-lecture]")) {
    link.addEventListener("click", () => { watching = true; });
  }
  window.addEventListener("focus", () => { watching = false; });
  // Leaving the page only matters while the server says so.
  if ("away" in form.dataset) {
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") record("left"); });
    // After a moment, by which time the player has the focus if that is where it went.
    window.addEventListener("blur", () => setTimeout(() => record("left")));
    window.addEventListener("pagehide", () => record("left"));
  }
  for (const type of ["copy", "cut", "paste", "drop"]) document.addEventListener(type, () => record("clipboard"));
  // A page restored by the Back button may be out of date.
  window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
}
