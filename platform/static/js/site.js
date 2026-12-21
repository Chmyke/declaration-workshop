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

  // Later insertions share the last step, so a long difference still settles quickly.
  var CASCADE_STEPS = 12;

  // A version replaced another: its inserted words appear one after the other.
  function cascade(container) {
    Array.prototype.forEach.call(container.querySelectorAll(".diff-ins"), function (el, i) {
      el.style.setProperty("--cascade-step", String(Math.min(i, CASCADE_STEPS)));
      play(el, "is-revealing");
    });
  }

  window.rom = { arrive: arrive, roll: roll, flash: flash, cascade: cascade };

  // The server marks what this page should show happening, once, as it loads: what moved
  // since the member's previous visit (data-new), what the member just posted
  // (data-arrive), a reformulation just accepted (data-flash), a version that replaced
  // another (data-cascade). The "new" badge itself needs no script.
  function each(selector, effect) {
    Array.prototype.forEach.call(document.querySelectorAll(selector), effect);
  }
  each("[data-new], [data-arrive]", arrive);
  each("[data-flash]", flash);
  each("[data-cascade]", cascade);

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
