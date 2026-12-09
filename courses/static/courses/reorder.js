// Up and Down move a block or an objective where it stands: the page does not reload or jump, the
// item slides into its new place, and the new order is saved in the background. Without this script
// the buttons still work, by posting the form and reloading.
(function () {
  var still = window.matchMedia("(prefers-reduced-motion: reduce)");
  var queue = Promise.resolve();
  var news = document.createElement("p");
  news.className = "unseen";
  news.setAttribute("role", "status");
  document.body.appendChild(news);

  function kind(item) {
    return item.matches("section.objective") ? "section.objective" : "li";
  }
  function neighbour(item, step) {
    var other = step < 0 ? item.previousElementSibling : item.nextElementSibling;
    return other && other.matches(kind(item)) ? other : null;
  }
  function siblings(item) {
    return Array.prototype.filter.call(item.parentNode.children, function (el) {
      return el.matches(kind(item));
    });
  }
  function title(item) {
    var heading = item.querySelector("h3") || item.querySelector("a");
    return heading ? heading.textContent.trim() : "Item";
  }

  // Disabled ends, and the numbers some labels carry ("Move objective 2 up").
  function tidy(item) {
    var all = siblings(item);
    all.forEach(function (el, index) {
      var up = el.querySelector("button[name=direction][value=up]");
      var down = el.querySelector("button[name=direction][value=down]");
      if (up) up.disabled = index === 0;
      if (down) down.disabled = index === all.length - 1;
      el.querySelectorAll("[aria-label]").forEach(function (labelled) {
        var label = labelled.getAttribute("aria-label");
        if (/\bobjective \d+/.test(label)) {
          labelled.setAttribute("aria-label", label.replace(/\bobjective \d+/, "objective " + (index + 1)));
        }
      });
    });
    return all;
  }

  function slide(item, other, step) {
    var first = [item.getBoundingClientRect().top, other.getBoundingClientRect().top];
    if (step < 0) other.before(item); else other.after(item);
    if (still.matches || !item.animate) return;
    var last = [item.getBoundingClientRect().top, other.getBoundingClientRect().top];
    var timing = { duration: 260, easing: "cubic-bezier(0.2, 0, 0, 1)" };
    [[item, 0], [other, 1]].forEach(function (pair) {
      var shift = first[pair[1]] - last[pair[1]];
      if (shift) pair[0].animate([{ transform: "translateY(" + shift + "px)" }, { transform: "none" }], timing);
    });
  }

  function save(form, direction) {
    var data = new FormData(form);
    data.set("direction", direction);
    queue = queue.then(function () {
      return fetch(form.action, { method: "POST", body: data, headers: { "X-STYK-Move": "1" }, credentials: "same-origin" })
        .then(function (reply) { if (!reply.ok) throw new Error("not saved"); })
        .catch(function () {
          news.textContent = "The new order could not be saved. Showing the saved order.";
          setTimeout(function () { location.reload(); }, 1500);
        });
    });
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    var button = event.submitter;
    if (!/\/move\/$/.test(form.action) || !button || button.name !== "direction") return;
    var item = form.closest("li, section.objective");
    var step = button.value === "up" ? -1 : 1;
    var other = item && neighbour(item, step);
    if (!other || !window.fetch) return; // Let the form post as usual.
    event.preventDefault();
    slide(item, other, step);
    var all = tidy(item);
    // Moving a node drops focus, and the end it reached no longer has that button to press.
    var keep = button.disabled ? form.querySelector("button[name=direction]:not(:disabled)") : button;
    if (keep) keep.focus({ preventScroll: true });
    // The view stays where it is, unless the item has gone right off the screen.
    var where = item.getBoundingClientRect();
    if (where.bottom < 0 || where.top > window.innerHeight) {
      item.scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" });
    }
    item.classList.remove("moved");
    void item.offsetWidth;
    item.classList.add("moved");
    news.textContent = title(item) + " moved " + button.value + ", now " + (all.indexOf(item) + 1) + " of " + all.length + ".";
    save(form, button.value);
  });
})();
