// Adds a Copy button beside the share link. Without it the field can still be selected by hand.
for (const button of document.querySelectorAll("[data-copy]")) {
  if (!navigator.clipboard) continue;
  button.hidden = false;
  button.addEventListener("click", async () => {
    const status = button.parentElement.querySelector("[data-copied]");
    try {
      await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).value);
      status.textContent = "Copied";
    } catch {
      status.textContent = "Select it and copy it";
    }
  });
}

// A block's Share menu on the course page holds what it copies in the button itself. One listener
// for them all, as rows are swapped in place (blocks.js, lock.js).
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy-text]");
  if (!button) return;
  const menu = button.closest(".menu");
  const status = menu.querySelector("[data-copied]");
  menu.querySelector("textarea")?.remove();
  try {
    await navigator.clipboard.writeText(button.dataset.copyText);
    status.textContent = "Copied";
  } catch {
    // No clipboard here: show it, selected, to be copied by hand.
    const box = document.createElement("textarea");
    box.readOnly = true;
    box.rows = 3;
    box.value = button.dataset.copyText;
    box.setAttribute("aria-label", "To copy");
    menu.append(box);
    box.select();
    status.textContent = "Select it and copy it";
  }
});

// An open Share menu closes on a click elsewhere, or with Escape.
document.addEventListener("click", (event) => {
  for (const menu of document.querySelectorAll("details.send[open]")) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});
document.addEventListener("keydown", (event) => {
  const menu = event.key === "Escape" && document.querySelector("details.send[open]");
  if (!menu) return;
  menu.open = false;
  menu.querySelector("summary").focus();
});
