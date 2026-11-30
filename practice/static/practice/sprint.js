// Show the time left and send whatever is chosen when it runs out. The server keeps the real clock.
(function () {
  var clock = document.querySelector("[data-clock]");
  var form = document.querySelector("[data-sprint]");
  if (!clock || !form) return;
  var bar = clock.querySelector("progress");
  var shown = clock.querySelector("[data-seconds]");
  var warn = clock.querySelector("[data-warn]");
  var end = Date.now() + Number(clock.dataset.remaining) * 1000;
  var sent = false;
  form.addEventListener("submit", function () { sent = true; });
  function tick() {
    if (sent) return;
    var left = Math.max(0, (end - Date.now()) / 1000);
    var whole = Math.ceil(left);
    bar.value = left;
    shown.textContent = whole;
    clock.classList.toggle("low", whole <= 5);
    // Said twice only, so a screen reader is not interrupted every second.
    if ((whole === 10 || whole === 5) && warn.textContent.indexOf(whole + " ") !== 0) warn.textContent = whole + " seconds left";
    if (left <= 0) {
      sent = true;
      // Not requestSubmit: nothing chosen must still be sent.
      form.submit();
      return;
    }
    setTimeout(tick, 100);
  }
  tick();
  // A page brought back by the Back button has an old clock.
  window.addEventListener("pageshow", function (event) { if (event.persisted) location.reload(); });
})();
