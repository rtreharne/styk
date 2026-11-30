// Offer "Save" only once a number has changed. Without script it is always there.
(function () {
  document.querySelectorAll("form.needs").forEach(function (form) {
    var save = form.querySelector("button");
    var inputs = form.querySelectorAll("input[type=number]");
    function update() {
      save.hidden = Array.prototype.every.call(inputs, function (input) {
        return input.value === input.defaultValue;
      });
    }
    form.addEventListener("input", update);
    update();
  });
})();
