// Swipe right for the previous question and left to come forward. The links do the same without touch.
(function () {
  var nav = document.querySelector(".history");
  if (!nav) return;

  // Keep the current link in view when the chain is longer than the screen.
  var list = nav.querySelector(".chain");
  var here = list.querySelector("[aria-current]");
  list.scrollLeft = here
    ? here.offsetLeft - list.offsetLeft - list.clientWidth / 2
    : list.scrollWidth;

  // Not where a sideways drag already means something: fields, or anything that scrolls across.
  function taken(element) {
    for (; element && element !== document.body; element = element.parentElement) {
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(element.tagName)) return true;
      if (element.scrollWidth > element.clientWidth + 1 &&
          /auto|scroll/.test(getComputedStyle(element).overflowX)) return true;
    }
    return false;
  }

  var start = null;
  document.addEventListener("touchstart", function (event) {
    var zoomed = window.visualViewport && window.visualViewport.scale > 1.05;
    start = event.touches.length === 1 && !zoomed && !taken(event.target)
      ? { x: event.touches[0].clientX, y: event.touches[0].clientY, at: Date.now() }
      : null;
  }, { passive: true });
  document.addEventListener("touchcancel", function () { start = null; }, { passive: true });
  document.addEventListener("touchend", function (event) {
    if (!start || String(window.getSelection())) return;
    var dx = event.changedTouches[0].clientX - start.x;
    var dy = event.changedTouches[0].clientY - start.y;
    var quick = Date.now() - start.at < 800;
    start = null;
    if (!quick || Math.abs(dx) < 80 || Math.abs(dx) < 2 * Math.abs(dy)) return;
    var link = nav.querySelector(dx > 0 ? "[rel=prev]" : "[rel=next]");
    if (link) location.assign(link.href);
  }, { passive: true });
})();
