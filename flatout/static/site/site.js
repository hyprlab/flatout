/* The public site. No dependencies, no build step.
 *
 * Sections, in order: the theme switch, the header that trims as the page
 * scrolls, the hero screenshot's tilt, scroll reveals, the screenshot
 * lightbox, the install dialog, copy buttons, the distro tabs, and the
 * footer's other projects. Each guards on the elements it needs.
 *
 * The editor's preview patches each change into the page instead of
 * reloading it (editor.js). For that it gets the page as the server sent it,
 * before anything here changed it (FlatoutSite.pristine), and it hands every
 * part it puts in to FlatoutSite.enhance, which runs on it what each block
 * below registered with on().
 */
(function () {
  "use strict";

  var enhancers = [];
  // Runs fn on every element matching selector now, and on those in any part
  // the editor's preview puts in later.
  function on(selector, fn) {
    var run = function (root) {
      if (root.matches && root.matches(selector)) fn(root);
      Array.prototype.forEach.call(root.querySelectorAll(selector), fn);
    };
    enhancers.push(run);
    run(document);
  }
  window.FlatoutSite = {
    on: on,
    enhance: function (root) { enhancers.forEach(function (run) { run(root); }); },
    pristine: document.body.classList.contains("is-preview") ? document.documentElement.cloneNode(true) : null
  };

  /* ————— Theme switch ————— */
  // The head script already set data-theme. The button flips it and
  // remembers the choice; every <picture data-theme-swap> follows the mode in
  // use rather than the system's. Without a saved choice, the site's own
  // mode applies if it has one, else the system's, whose changes flow
  // through. A site fixed to one mode without the switch stays in it.
  (function () {
    var html = document.documentElement;
    if (html.hasAttribute("data-theme-fixed")) {
      swapPictures(html.getAttribute("data-theme"));
      return;
    }
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    var fallback = html.getAttribute("data-theme-default");
    function saved() {
      try { var t = localStorage.getItem("site-theme"); return (t === "dark" || t === "light") ? t : null; }
      catch (e) { return null; }
    }
    function apply(t) {
      html.setAttribute("data-theme", t);
      swapPictures(t);
      document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
        var label = t === "dark" ? "Switch to light mode" : "Switch to dark mode";
        b.setAttribute("aria-label", label);
        b.title = label;
      });
    }
    apply(saved() || fallback || (mq.matches ? "dark" : "light"));
    document.querySelectorAll("[data-theme-toggle]").forEach(function (b) {
      b.addEventListener("click", function () {
        var next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
        try { localStorage.setItem("site-theme", next); } catch (e) {}
        apply(next);
      });
    });
    mq.addEventListener("change", function (e) { if (!saved() && !fallback) apply(e.matches ? "dark" : "light"); });
  })();

  function swapPictures(theme, root) {
    (root || document).querySelectorAll("picture[data-theme-swap] source").forEach(function (src) {
      src.media = theme === "dark" ? "all" : "not all";
    });
  }
  enhancers.push(function (root) {
    var theme = document.documentElement.getAttribute("data-theme");
    if (theme) swapPictures(theme, root);
  });

  /* ————— The header's menu on tablets and phones ————— */
  // The burger opens the links under the bar; Escape, a click outside, a
  // chosen link or a window wide enough for the bar closes it.
  (function () {
    var nav = document.querySelector("header.nav"), toggle = nav && nav.querySelector("[data-nav-toggle]");
    if (!toggle) return;
    var menu = document.getElementById("nav-menu"), wide = window.matchMedia("(min-width: 961px)");
    function set(open) {
      nav.classList.toggle("is-menu-open", open);
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", open ? "Close the menu" : "Menu");
    }
    toggle.addEventListener("click", function () { set(!nav.classList.contains("is-menu-open")); });
    menu.addEventListener("click", function (e) { if (e.target.closest("a")) set(false); });
    document.addEventListener("click", function (e) {
      if (nav.classList.contains("is-menu-open") && !nav.contains(e.target)) set(false);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && nav.classList.contains("is-menu-open")) { set(false); toggle.focus(); }
    });
    wide.addEventListener("change", function (e) { if (e.matches) set(false); });
  })();

  /* ————— The header over the hero ————— */
  // Trims from its full height to a slim bar over the first 140px of scroll.
  // The stylesheet reads --nav-p (0 at the top, 1 once trimmed).
  (function () {
    var nav = document.querySelector(".nav--hero");
    if (!nav) return;
    var RANGE = 140, ticking = false;
    function update() {
      ticking = false;
      var p = Math.min(1, Math.max(0, window.scrollY / RANGE));
      nav.style.setProperty("--nav-p", p.toFixed(3));
    }
    window.addEventListener("scroll", function () {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(update);
    }, { passive: true });
    update();
  })();

  /* ————— The hero screenshot's tilt (hero "tilt") ————— */
  // Leans back on arrival, stands upright as it is scrolled up the screen,
  // and keeps going, tipping gently forward until it leaves the top, so it
  // is never still while the page moves. Driven by the untransformed stage
  // box, so the tilt never feeds back into its own measurement.
  (function () {
    var stage = document.querySelector(".hero .shot__stage[data-tilt]");
    var img = stage && stage.querySelector(".shot__img");
    if (!stage || !img) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    var MAX_TILT = 8;           // degrees, leaning away where the window rests on arrival
    var FORWARD_TILT = 6;       // degrees, tipped toward the reader as it leaves the top
    var FLAT_AT = 0.25;         // upright once its top edge has climbed to 25% of the screen
    var ticking = false;

    function clamp(t) { return t < 0 ? 0 : t > 1 ? 1 : t; }
    // Slow at the start, so the window holds most of its lean while it
    // comes into view, where the lean can be seen.
    function smooth(t) { return t * t * (3 - 2 * t); }
    function update() {
      ticking = false;
      var vh = window.innerHeight || document.documentElement.clientHeight;
      var box = stage.getBoundingClientRect();
      var top = box.top;
      // Where the top edge sits before any scrolling: its place in the page,
      // or the bottom of the screen if the page pushes it below the fold.
      var rest = Math.min(top + window.scrollY, vh);
      var flat = vh * FLAT_AT;
      var gone = -box.height;   // its foot has left the top of the screen
      var tilt;
      if (top > flat && rest > flat) {
        // Leaning back, coming upright. Part of the easing is linear, in the
        // proportion that makes the turn arrive at flat at the same rate the
        // forward tip then carries on at: no pause at upright.
        var t = clamp((rest - top) / (rest - flat));
        var k = clamp((FORWARD_TILT * (rest - flat)) / (MAX_TILT * (flat - gone)));
        tilt = MAX_TILT * (1 - ((1 - k) * smooth(t) + k * t));
      } else {
        tilt = -FORWARD_TILT * clamp((flat - top) / (flat - gone));
      }
      img.style.setProperty("--shot-tilt", tilt.toFixed(2) + "deg");
      img.style.setProperty("--shot-pivot", tilt > 0 ? "100%" : "0%");
    }
    function schedule() {
      if (ticking) return;
      ticking = true;
      window.requestAnimationFrame(update);
    }
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    if (img.complete) update(); else img.addEventListener("load", update);
    update();
  })();

  /* ————— Scroll reveals ————— */
  // Blocks fade in and rise as they enter the screen, staggered left to right
  // and then row by row. Scrolling back up, a block fades away once it drops
  // into the bottom tenth of the screen and is re-armed. Nothing is hidden
  // until this runs, so without scripts everything is visible.
  (function () {
    if (!("IntersectionObserver" in window)) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var targets = Array.prototype.slice.call(document.querySelectorAll(".reveal-me"));
    if (!targets.length) return;
    var COL_STEP = 90, ROW_STEP = 110;
    // The editor's preview reloads on every saved change: what is on screen
    // when it loads appears at once, so editing doesn't replay the fade;
    // what the editor scrolls to fades in as it does on the site.
    var preview = document.body.classList.contains("is-preview");
    var settled = false;

    var show = new IntersectionObserver(function (entries) {
      if (preview && !settled) {
        settled = true;
        entries.forEach(function (e) {
          if (!e.isIntersecting) return;
          e.target.classList.add("reveal--now", "is-in");
          requestAnimationFrame(function () {
            requestAnimationFrame(function () { e.target.classList.remove("reveal--now"); });
          });
        });
        return;
      }
      settled = true;
      var batch = entries.filter(function (e) { return e.isIntersecting && !e.target.classList.contains("is-in"); })
        .map(function (e) {
          var r = e.target.getBoundingClientRect();
          return { el: e.target, top: Math.round(r.top), left: Math.round(r.left) };
        })
        .sort(function (a, b) { return a.top - b.top || a.left - b.left; });
      var row = -1, col = 0, lastTop = null;
      batch.forEach(function (item) {
        if (lastTop === null || Math.abs(item.top - lastTop) > 8) { row += 1; col = 0; lastTop = item.top; }
        else { col += 1; }
        item.el.style.setProperty("--reveal-delay", (col * COL_STEP + row * ROW_STEP) + "ms");
        item.el.classList.add("is-in");
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });

    var hide = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting || e.boundingClientRect.top <= 0) return;
        e.target.classList.remove("is-in");
      });
    }, { rootMargin: "0px 0px -10% 0px", threshold: 0 });

    targets.forEach(function (el) {
      el.classList.add("reveal");
      show.observe(el);
      hide.observe(el);
    });
  })();

  /* ————— Screenshot lightbox ————— */
  // Any [data-zoom] image opens full size; a click on it (or the magnifier)
  // toggles 1:1, where the stage scrolls so small print is readable.
  (function () {
    var box = document.getElementById("lightbox");
    if (!box) return;
    var stage = box.querySelector(".lightbox__stage");
    var img = box.querySelector(".lightbox__img");
    var caption = box.querySelector(".lightbox__caption");
    var zoomBtn = box.querySelector("[data-lightbox-zoom]");
    var lastFocus = null, drag = null, dragged = false;

    function zoomed() { return box.classList.contains("is-zoomed"); }
    function measure() {
      var fits = img.naturalWidth && img.naturalWidth > img.clientWidth + 8;
      box.classList.toggle("is-zoomable", !!fits);
    }
    function setZoom(on, originX, originY) {
      if (on && !box.classList.contains("is-zoomable")) return;
      if (on) box.style.setProperty("--lightbox-zoom-w", img.naturalWidth + "px");
      box.classList.toggle("is-zoomed", on);
      zoomBtn.setAttribute("aria-label", on ? "Zoom out" : "Zoom in");
      if (!on) { stage.scrollTop = 0; stage.scrollLeft = 0; return; }
      var rx = typeof originX === "number" ? originX : .5;
      var ry = typeof originY === "number" ? originY : .5;
      requestAnimationFrame(function () {
        stage.scrollLeft = img.offsetLeft + rx * img.offsetWidth - stage.clientWidth / 2;
        stage.scrollTop = img.offsetTop + ry * img.offsetHeight - stage.clientHeight / 2;
      });
    }
    function open(el) {
      lastFocus = document.activeElement;
      var fig = el.closest("figure");
      var cap = fig && fig.querySelector("figcaption");
      var text = cap ? cap.textContent.replace(/\s+/g, " ").trim() : "";
      box.classList.remove("is-zoomed", "is-zoomable");
      img.src = el.currentSrc || el.src;
      img.alt = el.alt || "";
      caption.firstElementChild.textContent = text;
      caption.hidden = !text;
      box.classList.toggle("has-caption", !!text);
      box.hidden = false;
      document.body.style.overflow = "hidden";
      stage.scrollTop = 0; stage.scrollLeft = 0;
      if (img.complete) measure();
      box.focus();
    }
    function close() {
      box.hidden = true;
      box.classList.remove("is-zoomed", "is-zoomable", "is-panning", "has-caption");
      document.body.style.overflow = "";
      img.removeAttribute("src");
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    }
    on("[data-zoom]", function (el) {
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      if (!el.title) el.title = "Click to view full size";
      el.addEventListener("click", function () { open(el); });
      el.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(el); }
      });
    });
    img.addEventListener("load", measure);
    window.addEventListener("resize", function () { if (!box.hidden && !zoomed()) measure(); });
    img.addEventListener("click", function (e) {
      if (dragged) { dragged = false; return; }
      var r = img.getBoundingClientRect();
      setZoom(!zoomed(), (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
    });
    zoomBtn.addEventListener("click", function () { setZoom(!zoomed()); });
    img.addEventListener("pointerdown", function (e) {
      if (e.pointerType !== "mouse" || !zoomed()) return;
      drag = { x: e.clientX, y: e.clientY, left: stage.scrollLeft, top: stage.scrollTop };
      dragged = false;
      img.setPointerCapture(e.pointerId);
      box.classList.add("is-panning");
      e.preventDefault();
    });
    img.addEventListener("pointermove", function (e) {
      if (!drag) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) > 3 || Math.abs(dy) > 3) dragged = true;
      stage.scrollLeft = drag.left - dx;
      stage.scrollTop = drag.top - dy;
    });
    ["pointerup", "pointercancel"].forEach(function (type) {
      img.addEventListener(type, function () {
        if (!drag) return;
        drag = null;
        box.classList.remove("is-panning");
      });
    });
    stage.addEventListener("click", function (e) { if (e.target === stage) close(); });
    box.querySelectorAll("[data-lightbox-close]").forEach(function (el) { el.addEventListener("click", close); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !box.hidden) close(); });
  })();

  /* ————— Install dialogs ————— */
  // One per channel: #install-modal for the release, #install-modal-beta for
  // the beta section's button (data-install-open="beta"). Each keeps its own
  // picker; /#install and /#install-beta open them.
  document.querySelectorAll(".modal[data-install-channel]").forEach(function (modal) {
    var channel = modal.getAttribute("data-install-channel");
    // The links that open it; /#install opens the beta's while there is
    // only a beta (Renderer.install_channel).
    var hashes = (modal.getAttribute("data-install-hashes") || "").split(" ").filter(Boolean);
    var sfx = channel === "beta" ? "-beta" : "";
    var dialog = modal.querySelector(".modal__scroll");
    var lastFocus = null;

    function open(e) {
      if (e) e.preventDefault();
      lastFocus = document.activeElement;
      modal.hidden = false;
      document.body.style.overflow = "hidden";
      dialog.focus();
    }
    function close() {
      modal.hidden = true;
      document.body.style.overflow = "";
      if (lastFocus && lastFocus.focus) lastFocus.focus();
      if (hashes.indexOf(location.hash) >= 0) history.replaceState(null, "", location.pathname + location.search);
    }
    on("[data-install-open]", function (el) {
      if ((el.getAttribute("data-install-open") === "beta") === (channel === "beta")) el.addEventListener("click", open);
    });
    modal.querySelectorAll("[data-install-close]").forEach(function (el) { el.addEventListener("click", close); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !modal.hidden) close(); });
    // A link to /#install (or /#install-beta) opens it straight away.
    if (hashes.indexOf(location.hash) >= 0) open();

    // The format list: only the chosen format's instructions show. Every
    // file has a button per machine, so nothing here needs the machine.
    var methodInputs = modal.querySelectorAll('input[name="install-method' + sfx + '"]');
    function render() {
      var method = "";
      methodInputs.forEach(function (el) { if (el.checked) method = el.value; });
      if (!method) return;
      modal.querySelectorAll(".how").forEach(function (sec) {
        sec.hidden = sec.getAttribute("data-method") !== method;
      });
    }
    methodInputs.forEach(function (el) { el.addEventListener("change", render); });
    // A visitor on a Mac starts on the Mac app. An iPad says Macintosh too,
    // but has a touch screen.
    var onMac = /Macintosh|Mac OS X/.test(navigator.userAgent) && !(navigator.maxTouchPoints > 1);
    // A Windows visitor starts on the Windows app; a phone never says Windows NT.
    var onWindows = /Windows NT/.test(navigator.userAgent);
    methodInputs.forEach(function (el) {
      if ((onMac && el.value === "macos") || (onWindows && el.value === "windows")) el.checked = true;
    });
    render();
  });

  /* ————— Copy buttons ————— */
  on("[data-copy]", function (btn) {
    btn.addEventListener("click", function () {
      var target = document.querySelector(btn.getAttribute("data-copy"));
      if (!target) return;
      var text = target.textContent.trim();
      var label = btn.querySelector(".code-copy__label");
      function done() {
        btn.classList.add("is-copied");
        if (label) label.textContent = "Copied!";
        setTimeout(function () {
          btn.classList.remove("is-copied");
          if (label) label.textContent = "Copy";
        }, 2000);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done).catch(function () { fallback(text, done); });
      } else {
        fallback(text, done);
      }
    });
  });
  function fallback(text, done) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); done(); } catch (err) {}
    document.body.removeChild(ta);
  }

  /* ————— Distro tabs ————— */
  // Click, or the left and right arrow keys, per group of tabs.
  on("[data-tabs]", function (group) {
    var tabs = Array.prototype.slice.call(group.querySelectorAll(".ostab"));
    function select(tab) {
      tabs.forEach(function (t) {
        var on = t === tab;
        t.classList.toggle("is-active", on);
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        var panel = document.getElementById(t.getAttribute("aria-controls"));
        if (panel) { panel.classList.toggle("is-active", on); panel.hidden = !on; }
      });
    }
    tabs.forEach(function (tab, i) {
      tab.addEventListener("click", function () { select(tab); });
      tab.addEventListener("keydown", function (e) {
        var dir = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!dir) return;
        e.preventDefault();
        var next = tabs[(i + dir + tabs.length) % tabs.length];
        next.focus();
        select(next);
      });
    });
  });

  /* ————— Other projects ————— */
  // The footer's button grows into a panel of the maker's other projects.
  // A mouse opens it by resting on it and closes it by leaving; a tap, a
  // click or Enter opens it until a second press, Escape, or a press or
  // focus elsewhere. It grows from whichever side of the button has room.
  on("[data-projects]", function (box) {
    var toggle = box.querySelector(".projects__toggle");
    var panel = box.querySelector(".projects__panel");
    var timer = null, viaHover = false;
    function isOpen() { return box.classList.contains("is-open"); }
    function set(open, hover) {
      clearTimeout(timer);
      viaHover = open && !!hover;
      if (open === isOpen()) return;
      if (open) {
        box.style.setProperty("--tw", toggle.offsetWidth + "px");
        box.style.setProperty("--th", toggle.offsetHeight + "px");
        var home = box.querySelector(".projects__home");
        if (home) box.style.setProperty("--hw", home.offsetWidth + "px");
        // Within the footer's content box: it grows leftward when it fits
        // there, else rightward when it fits that way, else toward the
        // side with more room, and is never wider than that side.
        box.style.removeProperty("--pmax");
        box.classList.remove("projects--start", "projects--stacked");
        var r = toggle.getBoundingClientRect();
        var frame = box.closest(".container") || document.documentElement;
        var fr = frame.getBoundingClientRect(), cs = getComputedStyle(frame);
        var left = r.right - (fr.left + parseFloat(cs.paddingLeft || 0));
        var right = fr.right - parseFloat(cs.paddingRight || 0) - r.left;
        var want = panel.offsetWidth;
        var start = want > left && (want <= right || right > left);
        box.classList.toggle("projects--start", start);
        var most = Math.max(start ? right : left, r.width);
        box.style.setProperty("--pmax", most + "px");
        // The homepage link takes a row of its own, above the button's, where
        // the two don't fit side by side (the 28px is the stylesheet's).
        var stacked = !!home && toggle.offsetWidth + home.offsetWidth + 28 > most;
        box.classList.toggle("projects--stacked", stacked);
        // As tall as the window has room for, below the header: a longer list
        // scrolls inside. What isn't list is the button's row and the padding.
        var bar = document.querySelector("header.nav");
        var room = r.bottom - Math.max(0, bar ? bar.getBoundingClientRect().bottom : 0);
        box.style.setProperty("--proom", Math.max(room - r.height * (stacked ? 2 : 1) - 36, 200) + "px");
      }
      box.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    }
    box.addEventListener("pointerenter", function (e) {
      if (e.pointerType !== "mouse" || isOpen()) return;
      clearTimeout(timer);
      timer = setTimeout(function () { set(true, true); }, 70);
    });
    box.addEventListener("pointerleave", function (e) {
      if (e.pointerType !== "mouse") return;
      clearTimeout(timer);
      if (isOpen() && viaHover) timer = setTimeout(function () { set(false); }, 240);
    });
    toggle.addEventListener("click", function () {
      // A click on a panel the pointer opened keeps it open after leaving.
      if (isOpen() && viaHover) { viaHover = false; return; }
      set(!isOpen());
    });
    document.addEventListener("pointerdown", function (e) {
      if (isOpen() && !box.contains(e.target)) set(false);
    });
    box.addEventListener("focusout", function (e) {
      if (isOpen() && e.relatedTarget && !box.contains(e.relatedTarget)) set(false);
    });
    box.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && isOpen()) { set(false); toggle.focus(); }
    });
  });
})();

/* ————— Documentation and code (docs.py) ————— */
(function () {
  "use strict";

  /* Code blocks: a copy button on each, and light coloring for the
     language the block names. Hand-written on purpose: no library, and only
     comments, strings, numbers, keywords and keys, which is what helps when
     reading commands and config files. */
  var KEYWORDS = {
    shell: "if then else elif fi for in do done case esac while until function return export local sudo cd echo set",
    yaml: "true false null yes no on off",
    json: "true false null",
    toml: "true false",
    python: "def class return if elif else for while in import from as with try except finally raise pass None True False and or not lambda yield async await",
    rust: "fn let mut pub use mod struct enum impl trait for in if else match return self Self crate super async await where loop while const static true false",
    javascript: "var let const function return if else for while in of new this class import from export default async await true false null undefined",
    ini: "true false"
  };
  var ALIASES = { sh: "shell", bash: "shell", console: "shell", zsh: "shell", yml: "yaml", py: "python",
                  rs: "rust", js: "javascript", ts: "javascript", conf: "ini", env: "ini", dockerfile: "shell" };
  function escapeHtml(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function color(code, lang) {
    lang = ALIASES[lang] || lang;
    var words = (KEYWORDS[lang] || "").split(" ").filter(Boolean);
    var hash = lang === "shell" || lang === "yaml" || lang === "python" || lang === "toml" || lang === "ini";
    var slash = lang === "rust" || lang === "javascript" || lang === "json";
    // Every alternative is a group, so the group that matched says what it is;
    // one a language doesn't have can never match.
    var NEVER = "(\\b\\B)";
    var parts = [
      // A # starts a comment only at a line's start or after a space, not in an address.
      hash ? "((?:^|(?<=\\s))#[^\\n]*)" : NEVER,
      slash ? "(//[^\\n]*)" : NEVER,
      "(\"(?:[^\"\\\\\\n]|\\\\.)*\"|'(?:[^'\\\\\\n]|\\\\.)*')",
      "(\\b\\d+(?:\\.\\d+)*\\b)",
      lang === "yaml" ? "(^[ \\t-]*[A-Za-z_][\\w.-]*(?=:))" : NEVER,
      words.length ? "(\\b(?:" + words.join("|") + ")\\b)" : NEVER
    ];
    var re = new RegExp(parts.join("|"), "gm");
    var out = "", last = 0, m;
    while ((m = re.exec(code))) {
      if (m[0] === "") { re.lastIndex++; continue; }
      out += escapeHtml(code.slice(last, m.index));
      var cls = m[1] || m[2] ? "c" : m[3] ? "s" : m[4] ? "n" : m[5] ? "p" : "k";
      out += '<span class="tok-' + cls + '">' + escapeHtml(m[0]) + "</span>";
      last = re.lastIndex;
    }
    return out + escapeHtml(code.slice(last));
  }
  var on = window.FlatoutSite.on;
  on("pre > code[class*='language-']", function (code) {
    var lang = (code.className.match(/language-([\w+#-]+)/) || [])[1];
    if (lang && lang !== "text" && lang !== "plain") code.innerHTML = color(code.textContent, lang.toLowerCase());
  });
  on(".prose pre", function (pre) {
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "code-btn";
    btn.textContent = "Copy";
    btn.addEventListener("click", function () {
      var text = (pre.querySelector("code") || pre).textContent.replace(/\n$/, "");
      function done() {
        btn.textContent = "Copied!";
        btn.classList.add("is-copied");
        setTimeout(function () { btn.textContent = "Copy"; btn.classList.remove("is-copied"); }, 2000);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () {});
    });
    pre.appendChild(btn);
  });

  var docs = document.querySelector("[data-docs]");
  if (!docs) return;

  /* The sidebar as a drawer on phones. */
  var side = document.querySelector("[data-docs-side]");
  var scrim = document.querySelector("[data-docs-scrim]");
  var menuBtn = document.querySelector("[data-docs-menu]");
  function drawer(open) {
    side.classList.toggle("is-open", open);
    scrim.hidden = !open;
    if (menuBtn) menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
  }
  if (menuBtn) menuBtn.addEventListener("click", function () { drawer(!side.classList.contains("is-open")); });
  scrim.addEventListener("click", function () { drawer(false); });

  /* On this page: the heading being read is marked. */
  var links = Array.prototype.slice.call(document.querySelectorAll("[data-toc-link]"));
  if (links.length && "IntersectionObserver" in window) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var visible = {};
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { visible[e.target.id] = e.isIntersecting; });
      var current = null;
      links.some(function (a) {
        var id = a.getAttribute("href").slice(1);
        if (visible[id]) { current = a; return true; }
        return false;
      });
      if (current) links.forEach(function (a) { a.classList.toggle("is-active", a === current); });
    }, { rootMargin: "0px 0px -70% 0px" });
    Object.keys(byId).forEach(function (id) {
      var h = document.getElementById(id);
      if (h) observer.observe(h);
    });
  }

  /* Search: the index is fetched the first time it opens. */
  var dialog = document.getElementById("docs-search");
  var input = dialog.querySelector("[data-docs-search-input]");
  var list = dialog.querySelector("[data-docs-search-results]");
  var empty = dialog.querySelector("[data-docs-search-empty]");
  var index = null, hits = [], chosen = 0, opener = null;

  function load() {
    if (index) return Promise.resolve(index);
    return fetch(docs.getAttribute("data-search-url"), { credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (data) { index = data; return data; });
  }
  function terms(q) { return q.toLowerCase().split(/\s+/).filter(Boolean); }
  function score(item, words) {
    var total = 0, title = item.title.toLowerCase(), text = (item.summary + " " + item.text).toLowerCase();
    for (var i = 0; i < words.length; i++) {
      var w = words[i], s = 0;
      if (title.indexOf(w) !== -1) s += 10;
      item.headings.forEach(function (h) { if (h.text.toLowerCase().indexOf(w) !== -1) s += 4; });
      if (text.indexOf(w) !== -1) s += 1;
      if (!s) return 0;
      total += s;
    }
    return total;
  }
  function anchorFor(item, words) {
    var h = item.headings.filter(function (h) {
      var t = h.text.toLowerCase();
      return words.some(function (w) { return t.indexOf(w) !== -1; });
    })[0];
    return h ? { url: item.url + "#" + h.id, where: h.text } : { url: item.url, where: "" };
  }
  function snippet(item, words) {
    var text = item.text, lower = text.toLowerCase(), at = -1;
    words.some(function (w) { at = lower.indexOf(w); return at !== -1; });
    if (at === -1) return item.summary;
    var start = Math.max(0, at - 50);
    return (start ? "…" : "") + text.slice(start, at + 110) + "…";
  }
  function mark(text, words) {
    var out = escapeHtml(text);
    words.forEach(function (w) {
      var safe = escapeHtml(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      out = out.replace(new RegExp("(" + safe + ")", "gi"), "<mark>$1</mark>");
    });
    return out;
  }
  function render() {
    var words = terms(input.value);
    list.innerHTML = "";
    hits = !words.length || !index ? [] : index
      .map(function (item) { return { item: item, score: score(item, words) }; })
      .filter(function (h) { return h.score > 0; })
      .sort(function (a, b) { return b.score - a.score; })
      .slice(0, 12);
    empty.hidden = !words.length || hits.length > 0;
    hits.forEach(function (h, i) {
      var target = anchorFor(h.item, words);
      var li = document.createElement("li");
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", i === chosen ? "true" : "false");
      li.innerHTML = '<a href="' + escapeHtml(target.url) + '">' +
        '<span class="docs-search__hit-where">' + escapeHtml(h.item.category + (target.where ? " › " + target.where : "")) + "</span>" +
        '<span class="docs-search__hit-title">' + mark(h.item.title, words) + "</span>" +
        '<span class="docs-search__hit-text">' + mark(snippet(h.item, words), words) + "</span></a>";
      list.appendChild(li);
    });
  }
  function choose(i) {
    if (!hits.length) return;
    chosen = (i + hits.length) % hits.length;
    Array.prototype.forEach.call(list.children, function (li, n) {
      li.setAttribute("aria-selected", n === chosen ? "true" : "false");
      if (n === chosen) li.scrollIntoView({ block: "nearest" });
    });
  }
  function open() {
    opener = document.activeElement;
    drawer(false);
    dialog.hidden = false;
    input.value = "";
    chosen = 0;
    render();
    input.focus();
    load().then(render, function () {});
  }
  function close() {
    dialog.hidden = true;
    if (opener && opener.focus) opener.focus();
  }
  document.querySelectorAll("[data-docs-search]").forEach(function (b) { b.addEventListener("click", open); });
  dialog.querySelector("[data-docs-search-close]").addEventListener("click", close);
  input.addEventListener("input", function () { chosen = 0; render(); });
  input.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); choose(chosen + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); choose(chosen - 1); }
    else if (e.key === "Enter" && hits.length) {
      e.preventDefault();
      location.href = list.children[chosen].querySelector("a").getAttribute("href");
    }
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !dialog.hidden) { close(); return; }
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target || {}).tagName || "") || (e.target || {}).isContentEditable;
    if (dialog.hidden && !typing && (e.key === "/" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k"))) {
      e.preventDefault();
      open();
    }
  });

  /* ————— The cookie notice ————— */
  // Shown until the visitor answers. The answer, with the fingerprint of the
  // message it answered, is kept in localStorage "site-consent"; a changed
  // message asks again. <html data-consent="accepted|declined"> carries it,
  // and "site:consent" fires on window, for any script that needs to know.
  // The footer's link (data-consent-open) asks again.
  (function () {
    var box = document.querySelector("[data-consent-notice]");
    if (!box) return;
    var STORE = "site-consent", key = box.getAttribute("data-consent-key"), timer;
    function stored() {
      try {
        var v = JSON.parse(localStorage.getItem(STORE) || "null");
        return v && v.key === key && (v.choice === "accepted" || v.choice === "declined") ? v.choice : null;
      } catch (e) { return null; }
    }
    function apply(choice) {
      document.documentElement.setAttribute("data-consent", choice);
      try { window.dispatchEvent(new CustomEvent("site:consent", { detail: { choice: choice } })); } catch (e) {}
    }
    function show() {
      clearTimeout(timer);
      box.hidden = false;
      requestAnimationFrame(function () { requestAnimationFrame(function () { box.classList.add("is-shown"); }); });
    }
    function hide() {
      box.classList.remove("is-shown");
      timer = setTimeout(function () { box.hidden = true; }, 450);
    }
    var choice = stored();
    if (choice) apply(choice); else show();
    box.addEventListener("click", function (e) {
      var b = e.target.closest("[data-consent-answer]");
      if (!b) return;
      var c = b.getAttribute("data-consent-answer");
      try { localStorage.setItem(STORE, JSON.stringify({ choice: c, key: key, on: new Date().toISOString().slice(0, 10) })); } catch (err) {}
      apply(c);
      hide();
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-consent-open]"), function (link) {
      link.hidden = false;
      link.addEventListener("click", function () {
        show();
        var first = box.querySelector("button");
        if (first) first.focus({ preventScroll: true });
      });
    });
  })();

})();
