// While a block is being drafted, check every few seconds and swap in just its row once it is done,
// so that nothing typed or chosen elsewhere on the page is lost.
(function () {
  var news = document.querySelector("[data-block-news]");
  if (!news || !document.querySelector("li[data-drafting]")) return;
  async function check() {
    try {
      var reply = await fetch(location.pathname, { cache: "no-store" });
      if (reply.ok) {
        var fresh = new DOMParser().parseFromString(await reply.text(), "text/html");
        document.querySelectorAll("li[data-drafting]").forEach(function (row) {
          var now = fresh.getElementById(row.id);
          if (!now || now.hasAttribute("data-drafting")) return;
          row.replaceWith(document.adoptNode(now));
          news.textContent = "Drafting has finished for " + now.querySelector("a").textContent;
        });
        // A closed week sums up its rows, so keep that in step.
        document.querySelectorAll("[data-week-note]").forEach(function (note) {
          var now = fresh.getElementById(note.id);
          if (now) note.textContent = now.textContent;
        });
      }
    } catch {
      // Offline for a moment: try again.
    }
    if (document.querySelector("li[data-drafting]")) setTimeout(check, 3000);
  }
  setTimeout(check, 3000);
})();
