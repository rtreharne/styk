// Changes the colours in place, so nothing typed or chosen on the page is lost.
(function () {
  var box = document.querySelector(".modes");
  if (!box) return;
  var buttons = box.querySelectorAll("button");
  function show(mode) {
    document.documentElement.setAttribute("data-mode", mode);
    buttons.forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.value === mode));
    });
  }
  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      show(button.value);
      var secure = location.protocol === "https:" ? "; Secure" : "";
      document.cookie = "styk_mode=" + button.value + "; Path=/; Max-Age=31536000; SameSite=Lax" + secure;
    });
  });
  show(document.documentElement.getAttribute("data-mode"));
  box.hidden = false;
})();
