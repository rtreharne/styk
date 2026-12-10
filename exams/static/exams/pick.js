// A week's box ticks or unticks all of its blocks, and shows when only some of them are ticked.
// Without this script the week is just a heading over its blocks.
document.querySelectorAll("[data-week]").forEach(function (week) {
  var all = week.querySelector("[data-all]");
  if (!all) return;
  var boxes = Array.prototype.slice.call(week.querySelectorAll("input[name=blocks]"));
  function show() {
    var ticked = boxes.filter(function (box) { return box.checked; }).length;
    all.checked = ticked === boxes.length;
    all.indeterminate = ticked > 0 && ticked < boxes.length;
  }
  all.addEventListener("change", function () {
    boxes.forEach(function (box) { box.checked = all.checked; });
  });
  // After the above, as the event rises.
  week.addEventListener("change", show);
  all.hidden = false;
  show();
});
