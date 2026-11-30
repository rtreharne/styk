// Swipe right for the previous question and left to come forward. The squares do the same without touch.
(function () {
  var nav = document.querySelector(".history");
  if (!nav) return;

  // A carousel: as many squares as fit, stepped through with the arrows or a swipe along them.
  var carousel = nav.querySelector(".carousel");
  var items = carousel.querySelectorAll("li");
  var earlier = carousel.querySelector(".earlier");
  var later = carousel.querySelector(".later");
  var here = -1;
  items.forEach(function (item, i) { if (item.querySelector("[aria-current]")) here = i; });
  var size = items.length, first = 0;

  function show(from) {
    first = Math.max(0, Math.min(from, items.length - size));
    items.forEach(function (item, i) { item.hidden = i < first || i >= first + size; });
    // Not `disabled`, which would drop keyboard focus on reaching an end.
    earlier.setAttribute("aria-disabled", String(first === 0));
    later.setAttribute("aria-disabled", String(first + size >= items.length));
  }
  function fit() {
    // 1.5rem a square, and the two arrows.
    var square = 1.5 * parseFloat(getComputedStyle(document.documentElement).fontSize);
    size = Math.max(1, Math.floor(carousel.clientWidth / square) - 2);
    earlier.hidden = later.hidden = items.length <= size;
    // With more than fit, the squares are spread to the full width of the question.
    carousel.classList.toggle("full", items.length > size);
    // Start with the question being viewed in the middle, or else with the newest.
    show(here < 0 ? items.length : here - Math.floor(size / 2));
  }
  earlier.addEventListener("click", function () { show(first - size); });
  later.addEventListener("click", function () { show(first + size); });
  window.addEventListener("resize", fit);
  fit();

  var from = null;
  carousel.addEventListener("touchstart", function (event) { from = event.touches[0].clientX; }, { passive: true });
  carousel.addEventListener("touchend", function (event) {
    var dx = from === null ? 0 : event.changedTouches[0].clientX - from;
    from = null;
    if (Math.abs(dx) > 40) show(dx > 0 ? first - size : first + size);
  }, { passive: true });

  // Not where a sideways drag already means something: fields, or anything that scrolls across.
  function taken(element) {
    for (; element && element !== document.body; element = element.parentElement) {
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(element.tagName) || element === carousel) return true;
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
    var url = dx > 0 ? nav.dataset.previous : nav.dataset.next;
    if (url) location.assign(url);
  }, { passive: true });
})();
