// While a question is being written, check until it is ready and then open it.
const waiting = document.querySelector("[data-waiting]");
if (waiting) {
  const check = async () => {
    try {
      const reply = await fetch(waiting.dataset.waiting, { headers: { Accept: "application/json" } });
      if (reply.ok && !(await reply.json()).waiting) return document.querySelector("[data-next]").requestSubmit();
    } catch {
      // Offline for a moment: try again.
    }
    setTimeout(check, 2000);
  };
  setTimeout(check, 2000);
}
