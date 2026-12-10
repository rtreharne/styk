// The alignment bar. Asks the server how close the answer is after a pause in typing.
// The server decides everything; this only paces the requests and shows the result.
// Inside another site's frame, tell the server, so that it uses the frame's own sign-in (web/frame.py).
// "var", because more than one of these scripts declares it on the same page.
var framed = window.top === window ? {} : { "X-STYK-Frame": "1" };
const box = document.querySelector("textarea[data-check]");
if (box) {
  const PAUSE = 1200; // after the last keystroke
  const GAP = 3000; // between requests
  const SHORTEST = 12;
  const panel = document.querySelector("[data-alignment]");
  const bar = panel.querySelector("progress");
  const label = panel.querySelector("[data-alignment-text]");
  const token = box.form.querySelector("[name=csrfmiddlewaretoken]").value;
  const words = ["Not there yet.", "Some way to go.", "Getting close.", "Aligned. You can submit."];
  const squash = (text) => text.replace(/\s+/g, " ").trim();
  let timer, lastSent = "", lastAt = 0, busy = false, submitting = false;
  panel.hidden = false;

  // Only change the text when it differs, so screen readers are not told twice.
  const say = (text) => { if (label.textContent !== text) label.textContent = text; };
  const later = (delay) => { clearTimeout(timer); timer = setTimeout(check, delay); };

  async function check() {
    const text = squash(box.value);
    if (submitting || text === lastSent) return;
    if (text.length < SHORTEST) { bar.value = 0; return say("Keep writing."); }
    if (busy || Date.now() - lastAt < GAP) return later(GAP - (Date.now() - lastAt) + 100);
    busy = true;
    lastAt = Date.now();
    const body = new FormData();
    body.append("csrfmiddlewaretoken", token);
    body.append("answer", box.value);
    try {
      const reply = await fetch(box.dataset.check, { method: "POST", body, headers: framed, signal: AbortSignal.timeout(20000) });
      const result = reply.ok ? await reply.json() : { state: "unavailable" };
      if (result.state === "wait") return later(GAP);
      lastSent = text;
      // An answer that has moved on since it was sent is not what this result describes.
      if (squash(box.value) !== text) return later(PAUSE);
      if (result.state === "aligned" || result.state === "not_yet") {
        bar.value = result.level;
        say(words[result.level]);
      } else if (result.state === "paused") {
        say("Live checking has stopped for this question. You can still submit.");
      } else if (result.state === "unavailable") {
        lastSent = "";
        say("The live check is unavailable. Your text is safe and you can still submit.");
      }
    } catch {
      say("The live check is unavailable. Your text is safe and you can still submit.");
    } finally {
      busy = false;
    }
  }

  box.addEventListener("input", () => {
    // Say nothing stale: an edited answer is unchecked until the next result.
    if (squash(box.value) !== lastSent && bar.value) { bar.value = 0; say("Checking when you pause."); }
    later(PAUSE);
  });
  box.form.addEventListener("submit", () => {
    submitting = true;
    clearTimeout(timer);
    const button = box.form.querySelector("[data-submit]");
    button.textContent = "Marking…";
    // Disabled after the form has been read, so the click is not lost.
    setTimeout(() => { button.disabled = true; }, 0);
  });
  if (box.value) later(PAUSE);
}
