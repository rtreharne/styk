// While a question is being written, check until it is ready and then open it.
// Inside another site's frame, tell the server, so that it uses the frame's own sign-in (web/frame.py).
// "var", because more than one of these scripts declares it on the same page.
var framed = window.top === window ? {} : { "X-STYK-Frame": "1" };
const waiting = document.querySelector("[data-waiting]");
if (waiting) {
  // The page moves on by itself, so the button would only invite extra clicks.
  document.querySelector("[data-next] button").hidden = true;
  setTimeout(() => {
    waiting.querySelector("[data-waiting-text]").textContent =
      "Still working. It can take a minute or two, so stay on this page.";
  }, 30000);
  const check = async () => {
    try {
      const reply = await fetch(waiting.dataset.waiting, { headers: { Accept: "application/json", ...framed } });
      // Locked by the creator meanwhile: the page itself says so.
      if (reply.status === 409) return location.reload();
      if (reply.ok && !(await reply.json()).waiting) return document.querySelector("[data-next]").requestSubmit();
    } catch {
      // Offline for a moment: try again.
    }
    setTimeout(check, 2000);
  };
  setTimeout(check, 2000);
}
