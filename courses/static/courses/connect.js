// Hands the pass to the frame that opened this window, and to nothing from another site.
(function () {
  var held = document.querySelector("[data-send]");
  if (!held || !window.opener) return;
  window.opener.postMessage({ stykPass: held.dataset.send }, location.origin);
  window.close();
})();
