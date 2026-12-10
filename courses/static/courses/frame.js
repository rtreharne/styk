// Sign-in happens in a window of its own, because Google and GitHub will not show theirs inside
// another site's page. That window hands back a short-lived pass, which this page trades for a
// cookie kept only for the surrounding site.
(function () {
  var button = document.querySelector("[data-connect]");
  var form = document.querySelector("[data-pass]");
  var news = document.querySelector("[data-news]");
  var popup = null;
  button.hidden = false;
  button.addEventListener("click", function () {
    // Opened by itself rather than in a frame: the ordinary way in will do.
    if (window.top === window) return location.assign(button.dataset.join);
    popup = window.open(button.dataset.connect, "styk-sign-in", "width=480,height=720");
    news.textContent = popup ? "Finish signing in in the new window."
      : "Your browser blocked the sign-in window. Use the link under this box instead.";
  });
  window.addEventListener("message", function (event) {
    if (event.origin !== location.origin || event.source !== popup || !event.data || !event.data.stykPass) return;
    form.elements.pass.value = event.data.stykPass;
    form.submit();
  });
})();
