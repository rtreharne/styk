// Offer "Save" only once a number has changed. Without script it is always there.
(function () {
  document.querySelectorAll("form.needs").forEach(function (form) {
    var save = form.querySelector("button[type=submit]");
    var selects = form.querySelectorAll("select");
    function update() {
      save.hidden = Array.prototype.every.call(selects, function (select) {
        // The choice the page arrived with; the first, if none was marked.
        var was = Array.prototype.findIndex.call(select.options, function (o) { return o.defaultSelected; });
        return select.selectedIndex === Math.max(was, 0);
      });
    }
    form.addEventListener("input", update);
    update();
  });
  // Escape puts away an open explanation.
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.activeElement.classList.contains("help")) document.activeElement.blur();
  });
})();
