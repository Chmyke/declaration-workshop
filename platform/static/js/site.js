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
  //
  // The server renders all of it visible (without script, nothing moves and nothing hides).
  // A motion started now would run before the page's first paint and be mostly over when
  // the reader first sees it; so what arrives is held at its start state (is-held), that
  // state is painted, and the motion starts on the frame after.
  function afterFirstPaint(run) {
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(run);
    });
  }

  function hold(els) {
    els.forEach(function (el) {
      el.classList.add("is-held");
    });
  }

  function release(el) {
    el.classList.remove("is-held");
  }

  function all(selector) {
    return Array.prototype.slice.call(document.querySelectorAll(selector));
  }

  var arriving = all("[data-new], [data-arrive]");
  var cascading = all("[data-cascade]");
  var flashing = all("[data-flash]");
  var inserted = [];
  cascading.forEach(function (container) {
    inserted = inserted.concat(Array.prototype.slice.call(container.querySelectorAll(".diff-ins")));
  });
  hold(arriving.concat(inserted));
  afterFirstPaint(function () {
    // play() adds the animation class before release() takes the hold away: no frame
    // shows the element between its held and its starting state.
    arriving.forEach(function (el) {
      arrive(el);
      release(el);
    });
    cascading.forEach(cascade);
    inserted.forEach(release);
    flashing.forEach(flash);
  });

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

  // An htmx request refused for want of a session (expired, or signed out in another tab)
  // would otherwise change nothing on screen: reload, so the page shows the signed-out state.
  document.addEventListener("htmx:responseError", function (event) {
    var status = event.detail.xhr.status;
    if (status === 401 || status === 403) {
      window.location.reload();
    }
  });
})();
