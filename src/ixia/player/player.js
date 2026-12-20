// Ixia player: shows window.IXIA.slides one at a time, each scaled to fill the screen.
//
// The slides lie on one wide canvas at their natural size, each to the right of the previous one, and a
// camera (a centre point on the canvas and a scale) decides what the screen shows. Showing a slide means
// pointing the camera at it: at once (transition "none"), with a crossfade ("fade"), or by flying the
// camera over the canvas ("canvas").
(function () {
  "use strict";

  const data = window.IXIA;
  const deck = document.getElementById("deck");
  const counter = document.getElementById("counter");
  const timerEl = document.getElementById("timer");
  const slides = [];    // {el, content, kind, parts, x, y, w, h}; a plain slide is its own one part
  let current = -1;
  let pan = 0;          // how far the camera has moved down a slide too tall for the screen (canvas units)
  let cam = null;       // the camera the screen shows now: {s, cx, cy}
  let ready = false;    // nothing is scaled before the fonts are in and the diagrams are drawn
  let typed = "";       // digits typed to jump to a slide
  let typedTimer = 0;

  const MARGIN_X = 0.04, MARGIN_Y = 0.05;  // of the screen, on each side
  const SPEED = data.transitionSpeed || 1;  // the deck's `transition: {speed: …}`: 2 is twice as fast
  const FADE_MS = 250 / SPEED, FLY_MS = 1100 / SPEED, FLY_FAR_MS = 1500 / SPEED, PAN_MS = 250 / SPEED;
  // fit "manual": the body text at zoom 1, a share of the screen height (to be tuned to suit a normal slide)
  const MANUAL_SIZE = 0.04;  // the same as the default scale.max: auto and manual agree at zoom 1
  const DECK_ZOOM = data.zoom || 1;  // the presentation's `zoom`: × every slide's and region's text zoom
  const SLACK = 3;  // px a region may overflow by without scrolling
  const GAP = 0.5;  // empty space between the pages of neighbouring slides, in pages
  const reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");

  function transition() {
    const t = data.transition || "fade";
    return t === "canvas" && reducedMotion && reducedMotion.matches ? "fade" : t;
  }

  // ---- Building the slides ----

  function el(tag, className, html) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (html !== undefined) node.innerHTML = html;
    return node;
  }

  // What a slide reference shows: the whole of a plain slide, or one region of a layout slide.
  function makePart(spec) {
    let content;
    if (spec.kind === "page") {
      content = el("iframe");
      content.dataset.src = spec.src;  // loaded when the slide is shown (see loadPages)
      content.title = spec.ref;
    } else if (spec.kind === "terminal") {
      content = el("div", "term-box");  // not "terminal": xterm.js uses that class itself
      content.dataset.terminal = spec.terminal;
    } else if (spec.kind === "empty") {
      content = el("div", "content");  // a region with only its style
    } else {
      content = el("div", "content");
      if (spec.kind === "image") {
        const img = el("img");
        img.src = spec.src;
        img.alt = spec.alt || "";
        if (spec.width && spec.height) { img.width = spec.width; img.height = spec.height; }
        content.appendChild(img);
      } else {
        content.innerHTML = spec.html;
      }
      content.querySelectorAll("img").forEach(function (img) {
        if (!img.complete) img.addEventListener("load", relayout);
      });
    }
    return {
      content: content, kind: spec.kind, live: !!spec.live, terminal: spec.terminal, zoom: spec.zoom || 1,
      loaded: false, session: null,
    };
  }

  data.slides.forEach(function (spec, i) {
    const slide = el("section", "slide " + spec.kind);
    slide.setAttribute("aria-label", "Slide " + (i + 1));
    slide.dataset.ref = spec.ref;
    let s;
    if (spec.kind === "layout") {
      // A CSS grid of named regions, each showing what a slide could show.
      const grid = el("div", "grid");
      const rows = spec.areas.length, columns = spec.areas[0].split(" ").length;
      grid.style.gridTemplateAreas = spec.areas.map(function (row) { return '"' + row + '"'; }).join(" ");
      grid.style.gridTemplateRows = spec.rows || "repeat(" + rows + ", minmax(0, 1fr))";
      grid.style.gridTemplateColumns = spec.columns || "repeat(" + columns + ", minmax(0, 1fr))";
      const parts = spec.regions.map(function (r) {
        const part = makePart(r);
        // fit: the region's own, or the slide's, or the deck's
        part.fit = r.fit || spec.fit || data.fit || "auto";
        // fitted text with a zoom: that much larger (or smaller) than the slide's other fitted text
        if (r.kind === "text" && r.zoom && part.fit === "auto") part.content.style.fontSize = "calc(var(--base) * " + r.zoom + ")";
        part.region = el("div", "region region-" + r.kind + (r.center ? " center" : ""));
        part.region.style.gridArea = r.name;
        if (r.step) part.region.dataset.ixiaStep = r.step;  // the region appears at this step
        if (r.style) part.region.style.cssText += ";" + r.style;  // the deck's CSS for this region's box
        part.region.appendChild(part.content);
        grid.appendChild(part.region);
        return part;
      });
      s = { content: grid, kind: "layout", parts: parts, zoom: spec.zoom || 1 };
    } else {
      s = makePart(spec);
      s.fit = spec.fit || data.fit || "auto";
      s.parts = [s];  // a plain slide is its own one part
    }
    slide.appendChild(s.content);
    deck.appendChild(slide);
    // Steps: what appears later carries its step number (from the build); the slide has spec.steps of them.
    s.steps = spec.steps || 0;
    s.stepped = Array.from(slide.querySelectorAll("[data-ixia-step]"));
    slides.push(Object.assign(s, { el: slide, x: 0, y: 0, w: 1, h: 1 }));
  });

  // ---- The canvas and the camera ----

  const base = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--base")) || 20;

  function avail() {
    return { w: window.innerWidth * (1 - 2 * MARGIN_X), h: window.innerHeight * (1 - 2 * MARGIN_Y) };
  }

  // Measure every slide and lay them out left to right, centred on one line. Each slide sits in the
  // middle of its page: the area the whole screen covers at the slide's own scale. Neighbouring pages are
  // GAP pages apart, so the canvas transition passes over empty space between slides.
  function layoutCanvas() {
    const a = avail();
    let x = 0, previousPage = 0;
    slides.forEach(function (s, i) {
      if (s.kind === "page" || s.kind === "terminal") {
        // A page or terminal has no size of its own: it gets the screen's, so it is shown unscaled; with a
        // zoom it is laid out that much smaller and so shown that much larger.
        s.content.style.width = a.w / s.zoom + "px";
        s.content.style.height = a.h / s.zoom + "px";
        if (s.session) s.session.fit();
      } else if (s.kind === "layout") {
        layoutRegions(s, a);
      }
      s.w = s.content.offsetWidth || 1;
      s.h = s.content.offsetHeight || 1;
      const page = Math.max(window.innerWidth / fitScale(s), s.w);
      if (i > 0) x += GAP * (previousPage + page) / 2;
      s.x = x + (page - s.w) / 2;
      s.y = -s.h / 2;
      x += page;
      previousPage = page;
    });
  }

  // A layout slide takes the slide area, unscaled (its camera scale is 1). Its text regions share one font
  // size: the largest within the deck's limits at which all of them fit; text that doesn't fit even at the
  // smallest size scrolls in its region. Pages and terminals fill their region (with a zoom, laid out
  // smaller and scaled up); images and diagrams are contained in theirs (CSS).
  // The space inside a region's padding (a style may give it some).
  function inner(region) {
    const cs = getComputedStyle(region);
    return {
      w: region.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight),
      h: region.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom),
    };
  }

  function layoutRegions(s, a) {
    s.content.style.width = a.w + "px";
    s.content.style.height = a.h + "px";
    s.content.style.gap = Math.round(a.h * 0.035) + "px " + Math.round(a.w * 0.045) + "px";  // rows, columns
    // Manual text: its zoom (× the slide's) sets its size; what doesn't fit scrolls in its region.
    s.parts.forEach(function (p) {
      if (p.kind === "text" && p.fit === "manual") p.content.style.fontSize = MANUAL_SIZE * window.innerHeight * DECK_ZOOM * s.zoom * p.zoom + "px";
    });
    // Fitted text shares one size: the largest at which all of it fits.
    const texts = s.parts.filter(function (p) { return p.kind === "text" && p.fit !== "manual"; });
    if (texts.length) {
      const fits = function (px) {
        s.content.style.setProperty("--base", px + "px");
        const g = s.content;
        if (g.scrollHeight > g.clientHeight + 1 || g.scrollWidth > g.clientWidth + 1) return false;
        // the text block itself, not the region's scroll size (a region in an `auto` row reports a little more),
        // within the region's padding (which, in em, changes with the size tried)
        return texts.every(function (p) {
          const room = inner(p.region);
          return p.content.offsetHeight <= room.h + 1 && p.content.scrollWidth <= room.w + 1;
        });
      };
      const z = DECK_ZOOM * s.zoom;
      let low = (data.scale.min / 100) * window.innerHeight * z, high = (data.scale.max / 100) * window.innerHeight * z;
      if (!fits(high)) {
        if (fits(low)) {
          for (let k = 0; k < 14; k++) {
            const mid = (low + high) / 2;
            if (fits(mid)) low = mid; else high = mid;
          }
        }
        fits(low);
      }
    }
    // A region that overflows by only a rounding's worth (a region in an `auto` row reports a little more)
    // shows no scrollbar: its overflow is hidden. One that really overflows scrolls.
    s.parts.forEach(function (p) {
      if (!p.region || p.kind === "page" || p.kind === "terminal") return;
      p.region.style.overflow = "";
      const extraY = p.region.scrollHeight - p.region.clientHeight, extraX = p.region.scrollWidth - p.region.clientWidth;
      if (extraY <= SLACK && extraX <= SLACK) p.region.style.overflow = "hidden";
    });
    s.parts.forEach(function (p) {
      if (p.kind !== "page" && p.kind !== "terminal") return;
      const room = inner(p.region), w = room.w, h = room.h;
      p.content.style.width = w / p.zoom + "px";
      p.content.style.height = h / p.zoom + "px";
      p.content.style.transform = p.zoom === 1 ? "" : "scale(" + p.zoom + ")";
      if (p.session) p.session.fit();
    });
  }

  // The scale that fills the screen with slide s, within the limits for text.
  function fitScale(s) {
    const a = avail();
    let scale = Math.min(a.w / s.w, a.h / s.h);
    if (s.kind === "text" && s.fit === "manual") {
      // No fitting: the slide's zoom sets its body text's size; what doesn't fit scrolls.
      scale = MANUAL_SIZE * window.innerHeight / base * DECK_ZOOM * s.zoom;
    } else if (s.kind === "text") {
      // The limits are on the body text: a share of the screen height; a slide's zoom scales them.
      const min = (data.scale.min / 100) * window.innerHeight / base * DECK_ZOOM * s.zoom;
      const max = (data.scale.max / 100) * window.innerHeight / base * DECK_ZOOM * s.zoom;
      scale = Math.min(Math.max(scale, min), max);
    }
    return scale;
  }

  // How far down the camera can move on slide s (0 if it fits the screen).
  function maxPan(s) {
    return Math.max(0, s.h - avail().h / fitScale(s));
  }

  function cameraFor(i, panBy) {
    const s = slides[i], a = avail(), scale = fitScale(s);
    const viewW = a.w / scale, viewH = a.h / scale;
    return {
      s: scale,
      // Centred if the slide fits; otherwise from its left edge, and from its top moved down by panBy.
      cx: s.w <= viewW ? s.x + s.w / 2 : s.x + viewW / 2,
      cy: s.h <= viewH ? s.y + s.h / 2 : s.y + viewH / 2 + Math.min(Math.max(panBy, 0), s.h - viewH),
    };
  }

  function place(s, c) {
    const tx = (s.x - c.cx) * c.s + window.innerWidth / 2;
    const ty = (s.y - c.cy) * c.s + window.innerHeight / 2;
    s.el.style.transform = "translate(" + tx + "px, " + ty + "px) scale(" + c.s + ")";
  }

  function inView(s, c) {
    const halfW = window.innerWidth / 2 / c.s, halfH = window.innerHeight / 2 / c.s;
    return s.x < c.cx + halfW && s.x + s.w > c.cx - halfW && s.y < c.cy + halfH && s.y + s.h > c.cy - halfH;
  }

  function setVisible(s, visible, opacity) {
    s.el.style.visibility = visible ? "visible" : "hidden";
    s.el.style.opacity = opacity === undefined ? "" : String(opacity);
  }

  // The resting state: only the current slide, under the camera.
  function settle() {
    cam = cameraFor(current, pan);
    slides.forEach(function (s, i) {
      setVisible(s, i === current);
      if (i === current) place(s, cam);
    });
    updateChrome();
  }

  function relayout() {
    if (!ready || current < 0) return;
    stopAnimation();
    layoutCanvas();
    pan = Math.min(pan, maxPan(slides[current]));
    settle();
  }

  // ---- Animation ----

  let frameId = 0;

  function stopAnimation() {
    if (frameId) cancelAnimationFrame(frameId);
    frameId = 0;
  }

  function easeInOut(t) {
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  function animate(ms, step, done) {
    stopAnimation();
    const start = performance.now();
    function frame(now) {
      const t = Math.min(1, (now - start) / ms);
      step(easeInOut(t));
      if (t < 1) frameId = requestAnimationFrame(frame);
      else { frameId = 0; done(); }
    }
    frameId = requestAnimationFrame(frame);
  }

  // A flight from camera a to camera b: the centre moves straight, and the scale goes straight from one
  // slide's to the other's (zooming in or out, never out and back in), evenly in log scale.
  function flight(a, b) {
    const la = Math.log(a.s), lb = Math.log(b.s);
    return function (t) {
      return {
        s: Math.exp(la + (lb - la) * t),
        cx: a.cx + (b.cx - a.cx) * t,
        cy: a.cy + (b.cy - a.cy) * t,
      };
    };
  }

  // ---- Showing a slide ----

  function overflowing() {
    const s = slides[current];
    return ready && s && maxPan(s) > 0.5;
  }

  function updateChrome() {
    if (current < 0) return;
    document.body.classList.toggle("overflows", overflowing() && pan < maxPan(slides[current]) - 0.5);
    const inPage = pageHasKeys(), inTerminal = terminalHasKeys();
    counter.classList.toggle("typing", typed !== "" || inPage || inTerminal);
    counter.textContent = typed !== "" ? "go to " + typed
      : inPage ? "the page has the keys · Esc: back to the slides"
      : inTerminal ? "the terminal has the keys · click beside it: back to the slides"
      : (current + 1) + " / " + slides.length + (slides[current].steps ? " · " + (step + 1) + "/" + (slides[current].steps + 1) : "");
  }

  // After a click in an embedded page, the keys go to the page, not to the slides.
  function pageHasKeys() {
    return document.activeElement !== null && document.activeElement.tagName === "IFRAME";
  }

  // After a click in a terminal, every key goes to it (Esc too: a shell, an editor or an agent needs it).
  function terminalHasKeys() {
    const a = document.activeElement;
    return a !== null && a.closest !== undefined && a.closest(".term-box") !== null;
  }

  function takeKeysBack() {
    if (pageHasKeys() || terminalHasKeys()) document.activeElement.blur();
    window.focus();
  }

  // A copied page loads when the slide before it is shown, so it is ready, and then stays. A live page loads
  // only when its own slide is shown and is unloaded once the slide is left: a browser opens at most six
  // connections to one server, and an app that keeps a few streams open (Vivarium: three) would starve
  // the next one.
  function loadPages(i) {
    [slides[i], slides[i + 1]].forEach(function (sl) {
      if (!sl) return;
      sl.parts.forEach(function (p) {
        if (p.kind === "page" && !p.loaded && (!p.live || sl === slides[i])) {
          p.content.src = p.content.dataset.src;
          p.loaded = true;
        }
      });
    });
    // A terminal is attached while its slide is shown, like a live page.
    slides[i].parts.forEach(function (p) {
      if (p.kind === "terminal" && !p.session) p.session = connectTerminal(p);
    });
    slides.forEach(function (sl, k) {
      if (k === i) return;
      sl.parts.forEach(function (p) {
        if (!(p.live && p.loaded) && !p.session) return;
        setTimeout(function () {  // after the transition, which still shows it
          if (current === k) return;
          if (p.live && p.loaded) {
            p.content.src = "about:blank";
            p.loaded = false;
          }
          if (p.session) {
            p.session.close();
            p.session = null;
          }
        }, FLY_FAR_MS + 100);
      });
    });
  }

  // ---- Terminals ----
  // A terminal slide shows a terminal of herdr-core, drawn by xterm.js: `ixia serve` runs `hc attach <name>`
  // for it and passes the bytes over a WebSocket (see serve.py). Opened from disk, the slide says so.

  const TERMINAL_THEME = {
    background: "#1d1f23", foreground: "#e6e6e6", cursor: "#e6e6e6", cursorAccent: "#1d1f23",
    selectionBackground: "#4a5568",
  };

  function terminalNote(s, text) {
    s.content.textContent = "";
    s.content.appendChild(el("p", "terminal-note")).textContent = text;
  }

  function connectTerminal(s) {
    const name = s.terminal;
    if (location.protocol !== "http:" && location.protocol !== "https:") {
      terminalNote(s, "The terminal “" + name + "” appears here when the deck is shown with `ixia serve`.");
      return null;
    }
    if (!window.Terminal || !window.FitAddon) {
      terminalNote(s, "xterm.js is missing from this presentation: build it again.");
      return null;
    }
    s.content.textContent = "";
    const font = getComputedStyle(document.documentElement).getPropertyValue("--font-terminal").trim();
    const term = new window.Terminal({
      fontFamily: font || "monospace", fontSize: 15, lineHeight: 1.1, cursorBlink: true,
      scrollback: 5000, theme: TERMINAL_THEME, allowProposedApi: false,
    });
    const fit = new window.FitAddon.FitAddon();
    term.loadAddon(fit);
    // PageDown and PageUp step even from inside the terminal (a presenter's clicker).
    term.attachCustomKeyEventHandler(function (e) { return e.key !== "PageDown" && e.key !== "PageUp"; });
    const screen = s.content.appendChild(el("div", "terminal-screen"));  // fitted to: no padding of its own
    term.open(screen);
    try { fit.fit(); } catch (err) { /* not laid out yet: fitted on the next layout */ }

    const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host +
      "/terminal/" + encodeURIComponent(name));
    ws.binaryType = "arraybuffer";
    let closed = false;
    const send = function (message) { if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(message)); };
    ws.onopen = function () { send({ resize: [term.cols, term.rows] }); };
    ws.onmessage = function (e) {
      if (typeof e.data !== "string") { term.write(new Uint8Array(e.data)); return; }
      const message = JSON.parse(e.data);
      if (message.error) {
        closed = true;  // the server ends the connection after an error: nothing more to say
        term.write("\r\n\x1b[31m" + message.error + "\x1b[0m\r\n");
      }
      else if ("exit" in message) term.write("\r\n\x1b[2m[detached from " + name + "; show the slide again to reattach]\x1b[0m\r\n");
    };
    ws.onclose = function () {
      if (!closed) term.write("\r\n\x1b[2m[the connection to ixia serve ended]\x1b[0m\r\n");
    };
    // Focus in/out reports (ESC [ I, ESC [ O) are not passed on: on focus `hc attach` asks the terminal
    // about itself again, and a key typed while those answers come back was lost.
    term.onData(function (data) {
      if (data === "\x1b[I" || data === "\x1b[O") return;
      send({ input: data });
    });
    term.onResize(function (size) { send({ resize: [size.cols, size.rows] }); });
    term.textarea && term.textarea.addEventListener("focus", function () { setTimeout(updateChrome, 0); });
    term.textarea && term.textarea.addEventListener("blur", function () { setTimeout(updateChrome, 0); });

    return {
      fit: function () { try { fit.fit(); } catch (err) { /* hidden */ } },
      focus: function () { term.focus(); },
      close: function () {
        closed = true;
        ws.close();
        term.dispose();
        s.content.textContent = "";
      },
    };
  }

  // ---- Steps ----
  // A slide with steps is built one click at a time: at step n, what is numbered above n is hidden (it keeps
  // its space, so nothing moves). A reload of the tab keeps the step, as it does the timer.

  let step = 0;
  const stepKey = "ixia-step:" + location.pathname;
  document.documentElement.style.setProperty("--step-ms", (transition() === "none" ? 0 : 200 / SPEED) + "ms");

  function setStep(n, reveal) {
    const s = slides[current];
    step = Math.max(0, Math.min(s.steps, n));
    s.stepped.forEach(function (node) { node.classList.toggle("later", Number(node.dataset.ixiaStep) > step); });
    sessionStorage.setItem(stepKey, JSON.stringify([current, step]));
    updateChrome();
    if (reveal && ready) bringIntoView(s);
  }

  // On a slide taller than the screen, what a step brings is panned into view.
  function bringIntoView(s) {
    if (maxPan(s) <= 0.5) return;
    const scale = fitScale(s), top = s.content.getBoundingClientRect().top, viewH = avail().h / scale;
    let bottom = 0;
    s.stepped.forEach(function (node) {
      if (Number(node.dataset.ixiaStep) === step) bottom = Math.max(bottom, (node.getBoundingClientRect().bottom - top) / scale);
    });
    if (bottom > pan + viewH) panTo(bottom - viewH + 0.03 * viewH, true);
  }

  // → space n PageDown and a click: the next step, or the next slide once this one is built.
  function next() {
    if (step < slides[current].steps) setStep(step + 1, true);
    else show(current + 1, "start");
  }

  // ← p Backspace PageUp: the previous step, or the previous slide, built.
  function prev() {
    if (step > 0) setStep(step - 1);
    else show(current - 1, "built");
  }

  // at: "start" (before its first step) or "built" (every step shown)
  function show(i, at) {
    i = Math.max(0, Math.min(slides.length - 1, i));
    if (i === current) {
      setStep(at === "built" ? slides[i].steps : 0);
      return;
    }
    const previous = current;
    if (previous >= 0) slides[previous].el.classList.remove("current");
    current = i;
    pan = 0;
    const s = slides[i];
    s.el.classList.add("current");
    setStep(at === "built" ? s.steps : at === undefined ? restoredStep(i) : 0);
    loadPages(i);
    takeKeysBack();
    if (location.hash !== "#" + (i + 1)) history.replaceState(null, "", "#" + (i + 1));
    if (!timerStart && previous >= 0 && i > 0) startTimer();
    updateTimer();
    updateChrome();
    if (!ready) return;

    const kind = previous < 0 || !cam ? "none" : transition();
    if (kind === "fade") {
      // The previous slide fades out where it is; this one fades in under its own camera.
      const out = slides[previous];
      const from = parseFloat(out.el.style.opacity || "1");
      stopAnimation();
      slides.forEach(function (o, j) { if (j !== previous) setVisible(o, false); });
      cam = cameraFor(i, 0);
      place(s, cam);
      setVisible(s, true, 0);
      animate(FADE_MS, function (t) {
        out.el.style.opacity = String(from * (1 - t));
        s.el.style.opacity = String(t);
      }, settle);
    } else if (kind === "canvas") {
      const path = flight(cam, cameraFor(i, 0));
      animate(Math.abs(i - previous) > 1 ? FLY_FAR_MS : FLY_MS, function (t) {
        cam = path(t);
        slides.forEach(function (o) {
          const visible = inView(o, cam);
          setVisible(o, visible);
          if (visible) place(o, cam);
        });
      }, settle);
    } else {
      stopAnimation();
      settle();
    }
  }

  // The step a reload of the tab left this slide at.
  function restoredStep(i) {
    try {
      const saved = JSON.parse(sessionStorage.getItem(stepKey) || "null");
      return saved && saved[0] === i ? saved[1] : 0;
    } catch (e) { return 0; }
  }

  function fromHash() {
    const n = parseInt(location.hash.slice(1), 10);
    return Number.isFinite(n) ? n - 1 : 0;
  }

  // ---- Moving down a slide too tall for the screen ----

  function panTo(target, animated) {
    const s = slides[current];
    target = Math.min(Math.max(target, 0), maxPan(s));
    if (!animated) {
      stopAnimation();
      pan = target;
      settle();
      return;
    }
    const from = pan;
    animate(PAN_MS, function (t) {
      pan = from + (target - from) * t;
      cam = cameraFor(current, pan);
      place(s, cam);
    }, settle);
  }

  // A region of a layout slide whose text doesn't fit: the one under the mouse, or else the first.
  let pointer = null;
  deck.addEventListener("mousemove", function (e) { pointer = { x: e.clientX, y: e.clientY }; });

  function overflowingRegion() {
    const s = slides[current];
    if (s.kind !== "layout") return null;
    const scrolls = function (r) { return r && r.scrollHeight - r.clientHeight > SLACK && r.style.overflow !== "hidden"; };
    const under = pointer && document.elementFromPoint(pointer.x, pointer.y);
    const hovered = under && under.closest(".slide.current .region");
    if (scrolls(hovered)) return hovered;
    const part = s.parts.find(function (p) { return p.region && p.kind !== "page" && p.kind !== "terminal" && scrolls(p.region); });
    return part ? part.region : null;
  }

  // ↓ ↑ scroll a slide that doesn't fit, or a region of a layout slide that doesn't; they never step or
  // change slides (→ ← n p do).
  function scroll(direction) {
    const region = overflowingRegion();
    if (region) {
      const smooth = !(reducedMotion && reducedMotion.matches) && transition() !== "none";
      region.scrollBy({ top: direction * 0.4 * region.clientHeight, behavior: smooth ? "smooth" : "auto" });
      return;
    }
    if (!overflowing()) return;
    panTo(pan + direction * 0.4 * avail().h / fitScale(slides[current]), true);
  }

  deck.addEventListener("wheel", function (e) {
    if (!overflowing()) return;
    e.preventDefault();
    panTo(pan + e.deltaY / fitScale(slides[current]), false);
  }, { passive: false });

  // ---- The timer ----
  // It starts the first time slide 2 is reached (the title slide doesn't count) and survives a reload of
  // the tab. The estimate of the time left: the time so far × the slides left ÷ the slides seen, where the
  // slides seen are those from slide 2 to the current one, and the slides left are those after it.

  const timerKey = "ixia-timer:" + location.pathname;
  let timerStart = Number(sessionStorage.getItem(timerKey)) || 0;

  function startTimer() {
    timerStart = Date.now();
    sessionStorage.setItem(timerKey, String(timerStart));
  }

  function clock(ms) {
    const total = Math.max(0, Math.round(ms / 1000));
    const h = Math.floor(total / 3600), m = Math.floor(total / 60) % 60, sec = total % 60;
    const mm = h ? String(m).padStart(2, "0") : String(m);
    return (h ? h + ":" : "") + mm + ":" + String(sec).padStart(2, "0");
  }

  function updateTimer() {
    if (!timerStart) { timerEl.textContent = ""; return; }
    const elapsed = Date.now() - timerStart;
    const position = current + 1;
    const seen = position - 1, left = slides.length - position;
    let text = clock(elapsed);
    if (seen > 0) text += "\u2003(" + clock(elapsed * left / seen) + ")";  // an em space, then the time left
    timerEl.textContent = text;
  }

  setInterval(updateTimer, 1000);

  // ---- Keys and clicks ----

  function endTyping() {
    typed = "";
    clearTimeout(typedTimer);
    updateChrome();
  }

  document.addEventListener("keydown", function (e) {
    if (terminalHasKeys()) {  // everything else is the terminal's (xterm.js has it already)
      if (e.key === "PageDown" || e.key === "PageUp") {
        takeKeysBack();
        if (e.key === "PageDown") next(); else prev();
        e.preventDefault();
      }
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const key = e.key;
    if (e.shiftKey && (key === "ArrowRight" || key === "ArrowLeft")) {  // a whole slide, skipping its steps
      if (key === "ArrowRight") show(current + 1, "start"); else show(current - 1, "built");
      e.preventDefault();
      return;
    }
    if (/^[0-9]$/.test(key)) {
      typed += key;
      clearTimeout(typedTimer);
      typedTimer = setTimeout(endTyping, 2500);
      updateChrome();
    } else if (key === "Enter" && typed !== "") {
      const n = parseInt(typed, 10);
      endTyping();
      show(n - 1, "built");
    } else if (key === "Escape" && typed !== "") {
      endTyping();
    } else if (key === "ArrowRight" || key === "PageDown" || key === " " || key === "n") {
      next();
    } else if (key === "ArrowLeft" || key === "PageUp" || key === "Backspace" || key === "p") {
      prev();
    } else if (key === "ArrowDown") {
      scroll(1);
    } else if (key === "ArrowUp") {
      scroll(-1);
    } else if (key === "Home") {
      show(0, "start");
    } else if (key === "End") {
      show(slides.length - 1, "built");
    } else if (key === "t") {
      if (current > 0) startTimer();
      else { timerStart = 0; sessionStorage.removeItem(timerKey); }
      updateTimer();
    } else if (key === "f") {
      if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen().catch(function () {});
    } else {
      return;
    }
    e.preventDefault();
  });

  // A press moves the focus before the click arrives, so who had the keys is noted on the press.
  let keysWereTaken = false;
  deck.addEventListener("pointerdown", function () { keysWereTaken = pageHasKeys() || terminalHasKeys(); }, true);

  deck.addEventListener("click", function (e) {
    if (e.target.closest("a, button, input, select, textarea, summary")) return;
    if (String(window.getSelection())) return;  // selecting text
    if (slides[current].kind === "page") {  // a click beside a page only takes the keys back
      takeKeysBack();
      updateChrome();
      return;
    }
    if (slides[current].kind === "terminal") {  // a click in the terminal gives it the keys; beside it, back
      if (e.target.closest(".slide.terminal")) {
        if (slides[current].session) slides[current].session.focus();
      } else {
        takeKeysBack();
      }
      updateChrome();
      return;
    }
    if (slides[current].kind === "layout") {
      // In a terminal region a click gives it the keys; when a page or terminal had them, a click beside
      // it takes them back; otherwise a click changes slides as usual.
      const box = e.target.closest(".term-box");
      const part = box && slides[current].parts.find(function (p) { return p.content === box; });
      if (part) {
        if (part.session) part.session.focus();
        updateChrome();
        return;
      }
      if (keysWereTaken) {
        takeKeysBack();
        updateChrome();
        return;
      }
    }
    if (e.clientX < window.innerWidth * 0.2) prev();
    else next();
  });

  // Keys an embedded page hands back (see KEY_BRIDGE in assets.py).
  window.addEventListener("message", function (e) {
    const page = slides[current].parts.find(function (p) {
      return p.kind === "page" && p.content.contentWindow === e.source;
    });
    if (!page || !e.data || e.data.ixia !== "key") return;
    takeKeysBack();
    if (e.data.key === "PageDown") next();
    else if (e.data.key === "PageUp") prev();
    updateChrome();
  });
  // Focus moving into a page shows up as the window losing focus.
  window.addEventListener("blur", function () { setTimeout(updateChrome, 0); });
  window.addEventListener("focus", updateChrome);

  window.addEventListener("hashchange", function () { show(fromHash(), "built"); });
  let resizeTimer = 0;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(relayout, 50);
  });

  // ---- Rebuilt by `ixia serve` ----
  // The server builds the deck again when a file of it changes, and says so here: the page loads the new
  // version (the address keeps the slide, sessionStorage the timer). A deck that doesn't build shows its
  // error over the last version until it builds again.

  function followRebuilds() {
    if (!data.reload || !/^https?:$/.test(location.protocol)) return;
    let banner = null, dropped = false;
    function say(text) {
      if (!banner) { banner = el("div", "rebuild-error"); document.body.appendChild(banner); }
      banner.textContent = text;
    }
    function connect() {
      const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/reload");
      ws.onopen = function () { if (dropped) location.reload(); };  // the server came back: maybe a new deck
      ws.onmessage = function (event) {
        let message;
        try { message = JSON.parse(event.data); } catch (e) { return; }
        if (message.reload) location.reload();
        else if (message.error) say("The deck doesn't build; still showing the last version.\n\n" + message.error);
      };
      ws.onclose = function () { dropped = true; setTimeout(connect, 1500); };
    }
    connect();
  }

  // ---- Start ----

  document.title = data.title;
  show(fromHash());
  followRebuilds();

  async function renderDiagrams() {
    const nodes = Array.from(document.querySelectorAll("pre.mermaid"));
    if (!nodes.length || !window.mermaid) return;
    const noMaxWidth = { useMaxWidth: false };
    const font = getComputedStyle(document.documentElement).getPropertyValue("--font-text").trim();
    window.mermaid.initialize({
      startOnLoad: false,
      theme: "default",
      fontFamily: font,
      themeVariables: { fontFamily: font },
      flowchart: noMaxWidth, sequence: noMaxWidth, class: noMaxWidth, state: noMaxWidth, er: noMaxWidth,
      gantt: noMaxWidth, journey: noMaxWidth, pie: noMaxWidth, mindmap: noMaxWidth, timeline: noMaxWidth,
      gitGraph: noMaxWidth, quadrantChart: noMaxWidth, xyChart: noMaxWidth, block: noMaxWidth,
      requirement: noMaxWidth, sankey: noMaxWidth, architecture: noMaxWidth, packet: noMaxWidth,
    });
    for (const node of nodes) {
      try {
        await window.mermaid.run({ nodes: [node] });
      } catch (err) {
        const slide = node.closest(".slide");
        node.replaceWith(el("pre", "error", "Mermaid diagram error in " + slide.dataset.ref + ":\n" +
          String(err && err.message || err).replace(/[<&]/g, function (c) { return c === "<" ? "&lt;" : "&amp;"; })));
      }
    }
  }

  // Diagrams measure their text, so the fonts come first, and both before any scaling: a slide scaled
  // too early makes Mermaid measure flowchart labels wrong.
  Promise.resolve(document.fonts && document.fonts.ready)
    .then(renderDiagrams)
    .catch(function (err) { console.error(err); })
    .then(function () {
      ready = true;
      relayout();
      document.body.classList.add("ready");
    });
})();
