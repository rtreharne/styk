// Tabs on the course page. Without this script every section is shown, one after another.
// The address names the tab (#sharing), so a reload or a redirect comes back to the same one,
// and a link to anything inside a tab (#block-12, #week-2) opens that tab first.
(function () {
  var root = document.querySelector("[data-tabs]");
  if (!root) return;
  var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
  var panels = Array.prototype.slice.call(root.querySelectorAll('[role="tabpanel"]'));

  function show(tab, focus) {
    tabs.forEach(function (other) {
      var on = other === tab;
      other.setAttribute("aria-selected", on ? "true" : "false");
      other.tabIndex = on ? 0 : -1;
    });
    panels.forEach(function (panel) {
      panel.classList.toggle("inactive", panel.id !== tab.getAttribute("aria-controls"));
    });
    if (focus) tab.focus();
  }

  function fromAddress() {
    var target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    var panel = target && target.closest('[role="tabpanel"]');
    if (!panel || !root.contains(panel)) return;
    show(document.getElementById("tab-" + panel.id));
    if (target !== panel) target.scrollIntoView();
  }

  tabs.forEach(function (tab, index) {
    tab.addEventListener("click", function () {
      show(tab);
      history.replaceState(null, "", "#" + tab.getAttribute("aria-controls"));
    });
    tab.addEventListener("keydown", function (event) {
      var to = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[event.key];
      if (to === undefined) return;
      event.preventDefault();
      var next = tabs[(to + tabs.length) % tabs.length];
      show(next, true);
      history.replaceState(null, "", "#" + next.getAttribute("aria-controls"));
    });
  });

  // "Add the first one" and the like: links to a tab itself.
  root.addEventListener("click", function (event) {
    var link = event.target.closest("[data-tab-link]");
    if (!link) return;
    event.preventDefault();
    var tab = document.getElementById("tab-" + link.getAttribute("href").slice(1));
    show(tab, true);
    history.replaceState(null, "", link.getAttribute("href"));
  });

  window.addEventListener("hashchange", fromAddress);
  fromAddress();
})();
