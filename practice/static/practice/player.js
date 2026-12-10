// Plays the lecture inside the page, from the moment its link points to. Panopto's own player does
// the playing and the signing in. Without this script the link opens Panopto in a new tab, and it
// stays on offer under the player for anyone the player will not sign in.
(function () {
  var playing = null; // Only one at a time.

  function close() {
    if (!playing) return;
    playing.frame.remove(); // Which also stops the sound.
    playing.under.remove();
    playing.button.replaceChildren.apply(playing.button, playing.face());
    playing = null;
  }

  document.querySelectorAll("a[data-embed]").forEach(function (link) {
    var box = link.closest("[data-lecture-box]");
    var button = document.createElement("button");
    button.type = "button";
    button.className = link.className;
    // The link's own words, without the warning that it opens a new tab.
    var words = Array.prototype.filter.call(link.childNodes, function (node) {
      return !(node.classList && node.classList.contains("unseen"));
    }).map(function (node) { return node.cloneNode(true); });
    function face() {
      return words.map(function (node) { return node.cloneNode(true); });
    }
    button.append.apply(button, face());
    link.replaceWith(button);

    var under = document.createElement("p");
    under.className = "small instead";
    under.append("Trouble signing in? ", link);
    link.className = "";
    link.textContent = "Open in Panopto";
    var warning = document.createElement("span");
    warning.className = "unseen";
    warning.textContent = ", in a new tab";
    link.append(warning);

    button.addEventListener("click", function () {
      var mine = playing && playing.button === button;
      close();
      if (mine) return;
      var frame = document.createElement("iframe");
      frame.className = "player";
      frame.title = "Lecture recording, from " + link.dataset.at;
      frame.setAttribute("data-player", "");
      frame.setAttribute("allow", "autoplay; fullscreen");
      // Everything the player and its sign-in window need, and no way to move this page.
      frame.setAttribute("sandbox", "allow-scripts allow-same-origin allow-forms allow-popups "
        + "allow-popups-to-escape-sandbox allow-presentation allow-storage-access-by-user-activation");
      frame.src = link.dataset.embed;
      box.append(frame, under);
      button.textContent = "Close the video";
      playing = { button: button, frame: frame, under: under, face: face };
    });
  });
})();
