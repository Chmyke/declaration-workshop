// Rights of Minds: event animations, no dependency.
// Each helper toggles a class whose animation lives in site.css (durations in tokens.css),
// so reduced motion is handled in CSS alone. Exposed as window.rom for templates and htmx.
(function () {
  "use strict";

  // Run `done` when the animation of the element (or of its `pseudo` element) ends,
  // or at once if there is none to wait for.
  function afterAnimation(el, pseudo, done) {
    var style = window.getComputedStyle(el, pseudo);
    if (style.animationName === "none" || window.getComputedStyle(el).display === "none") {
      done();
      return;
    }
    el.addEventListener("animationend", function onEnd(event) {
      if (event.target !== el) {
        return;
      }
      el.removeEventListener("animationend", onEnd);
      done();
    });
  }

  // Replay a one-shot animation class on an element. A newer call on the same element
  // supersedes an older one, whose completion is then ignored.
  function play(el, className, done, pseudo) {
    var run = (el.romRun = (el.romRun || 0) + 1);
    el.classList.remove(className);
    void el.offsetWidth; // restart the animation if it was already running
    el.classList.add(className);
    afterAnimation(el, pseudo || null, function () {
      if (el.romRun !== run) {
        return;
      }
      el.classList.remove(className);
      if (done) {
        done();
      }
    });
  }

  // A new element appears: a contribution, a version, an entry of the journal.
  function arrive(el) {
    if (el) {
      play(el, "is-arriving");
    }
  }

  // A counter changes: the old value leaves upward, the new one comes in.
  // `el.romTo` holds the target of a roll in flight, so a newer call compares against it.
  function roll(el, to) {
    if (!el) {
      return;
    }
    var next = String(to);
    var shown = el.romTo !== undefined ? el.romTo : el.textContent;
    if (shown === next) {
      return;
    }
    el.romTo = next;
    play(el, "is-rolling-out", function () {
      el.textContent = el.romTo;
      play(el, "is-rolling-in", function () {
        el.romTo = undefined;
      });
    });
  }

  // Draw the eye to something that just changed in place, then fade back.
  function flash(el) {
    if (el) {
      play(el, "is-flashing", null, "::after");
    }
  }

  window.rom = { arrive: arrive, roll: roll, flash: flash };

  // What moved since the member's previous visit (marked data-new by the server) arrives
  // once, when the page loads; the "new" badge itself needs no script.
  Array.prototype.forEach.call(document.querySelectorAll("[data-new]"), arrive);

  // Content swapped in by htmx: a counter marked data-roll-from="<previous value>" shows
  // that value, then rolls to the value the server rendered.
  document.addEventListener("htmx:load", function (event) {
    var root = event.detail.elt;
    var counters = Array.prototype.slice.call(root.querySelectorAll("[data-roll-from]"));
    if (root.hasAttribute && root.hasAttribute("data-roll-from")) {
      counters.push(root);
    }
    counters.forEach(function (el) {
      var to = el.textContent;
      el.textContent = el.getAttribute("data-roll-from");
      el.removeAttribute("data-roll-from");
      roll(el, to);
    });
  });
})();
