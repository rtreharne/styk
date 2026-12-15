// Lock and Unlock change a block or a week where it stands: the page does not reload, and open
// weeks stay open. The new state is fetched from the page itself. Without this script the buttons
// still work, by posting the form and reloading.
(function () {
  var news = document.querySelector("[data-block-news]");
  document.addEventListener("submit", async function (event) {
    var form = event.target;
    if (!form.matches("form[data-lock]") || !window.fetch) return;
    event.preventDefault();
    var button = form.querySelector("button");
    button.disabled = true;
    try {
      var reply = await fetch(form.action, { method: "POST", body: new FormData(form), headers: { "X-STYK-Lock": "1" }, credentials: "same-origin" });
      if (!reply.ok) throw new Error("not saved");
      var page = await fetch(location.pathname, { cache: "no-store" });
      var fresh = new DOMParser().parseFromString(await page.text(), "text/html");
      // Every row, lock button and week summary the change can touch.
      var area = form.closest(".week-row") || form.closest("li");
      var parts = [area].concat(Array.prototype.slice.call(area.querySelectorAll("li[id], form[data-lock][id], [data-week-note][id]")));
      var row = form.closest(".week-row");
      if (!row) {
        var week = form.closest("li").closest(".week-row");
        if (week) parts.push(week.querySelector(":scope > form[data-lock]"), week.querySelector("[data-week-note]"));
        var section = form.closest("li").closest(".section-row");
        if (section) parts.push(section.querySelector("[data-week-note]"));
      }
      parts.forEach(function (part) {
        if (!part || !part.id || part.classList.contains("week-row")) return;
        var now = fresh.getElementById(part.id);
        if (now) part.replaceWith(document.adoptNode(now));
      });
      var again = document.getElementById(form.id);
      if (again) again.querySelector("button").focus({ preventScroll: true });
      news.textContent = (again ? again.querySelector("button").getAttribute("aria-label").startsWith("Unlock") ? "Locked" : "Unlocked" : "Saved") + ".";
    } catch {
      news.textContent = "That could not be saved. Reloading.";
      setTimeout(function () { location.reload(); }, 1500);
    }
  });
})();
