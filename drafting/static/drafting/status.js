// While a draft is running, ask every few seconds and reload once it has finished.
const panel = document.querySelector("[data-drafting]");
if (panel) {
  const check = async () => {
    try {
      const reply = await fetch(panel.dataset.drafting, { headers: { Accept: "application/json" } });
      if (reply.ok && !(await reply.json()).drafting) return location.reload();
    } catch {
      // Offline for a moment: try again.
    }
    setTimeout(check, 3000);
  };
  setTimeout(check, 3000);
}
