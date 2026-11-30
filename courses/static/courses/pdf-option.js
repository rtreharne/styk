// Offer to send a whole PDF only once there is a PDF to send. Without script it is always offered.
(function () {
  document.querySelectorAll("[data-pdf-only]").forEach(function (option) {
    var form = option.closest("form");
    var box = option.querySelector("input");
    function update() {
      var file = form.querySelector("input[type=file]").files[0];
      var url = form.querySelector("[name=url]");
      var address = url ? url.value.trim().split(/[?#]/)[0] : "";
      var pdf = file ? /\.pdf$/i.test(file.name) : /\.pdf$/i.test(address);
      option.hidden = !pdf;
      // A tick that cannot be seen must not be sent.
      if (!pdf) box.checked = false;
    }
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    update();
  });
})();
