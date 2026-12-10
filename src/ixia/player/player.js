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
  const slides = [];    // {el, content, kind, x, y, w, h}
  let current = -1;
  let pan = 0;          // how far the camera has moved down a slide too tall for the screen (canvas units)
  let cam = null;       // the camera the screen shows now: {s, cx, cy}
  let ready = false;    // nothing is scaled before the fonts are in and the diagrams are drawn
  let typed = "";       // digits typed to jump to a slide
  let typedTimer = 0;

  const MARGIN_X = 0.04, MARGIN_Y = 0.05;  // of the screen, on each side
  const FADE_MS = 250, FLY_MS = 1100, FLY_FAR_MS = 1500, PAN_MS = 250;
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

  data.slides.forEach(function (spec, i) {
    const slide = el("section", "slide " + spec.kind);
    slide.setAttribute("aria-label", "Slide " + (i + 1));
    slide.dataset.ref = spec.ref;
    let content;
    if (spec.kind === "page") {
      content = el("iframe");
      content.dataset.src = spec.src;  // loaded when the slide is first shown
      content.title = spec.ref;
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
    slide.appendChild(content);
    deck.appendChild(slide);
    slides.push({ el: slide, content: content, kind: spec.kind, live: !!spec.live, zoom: spec.zoom || 1, x: 0, y: 0, w: 1, h: 1 });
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
      if (s.kind === "page") {
        // A page has no size of its own: it gets the screen's, so it is shown unscaled; with a zoom it is
        // laid out that much smaller and so shown that much larger.
        s.content.style.width = a.w / s.zoom + "px";
        s.content.style.height = a.h / s.zoom + "px";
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

  // The scale that fills the screen with slide s, within the limits for text.
  function fitScale(s) {
    const a = avail();
    let scale = Math.min(a.w / s.w, a.h / s.h);
    if (s.kind === "text") {
      // The limits are on the body text: a share of the screen height.
      const min = (data.scale.min / 100) * window.innerHeight / base;
      const max = (data.scale.max / 100) * window.innerHeight / base;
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
    const inPage = pageHasKeys();
    counter.classList.toggle("typing", typed !== "" || inPage);
    counter.textContent = typed !== "" ? "go to " + typed
      : inPage ? "the page has the keys · Esc: back to the slides"
      : (current + 1) + " / " + slides.length;
  }

  // After a click in an embedded page, the keys go to the page, not to the slides.
  function pageHasKeys() {
    return document.activeElement !== null && document.activeElement.tagName === "IFRAME";
  }

  function takeKeysBack() {
    if (pageHasKeys()) document.activeElement.blur();
    window.focus();
  }

  // A copied page loads when the slide before it is shown, so it is ready, and then stays. A live page loads
  // only when its own slide is shown and is unloaded once the slide is left: a browser opens at most six
  // connections to one server, and an app that keeps a few streams open (Vivarium: three) would starve
  // the next one.
  function loadPages(i) {
    [slides[i], slides[i + 1]].forEach(function (p) {
      if (p && p.kind === "page" && !p.loaded && (!p.live || p === slides[i])) {
        p.content.src = p.content.dataset.src;
        p.loaded = true;
      }
    });
    slides.forEach(function (p, k) {
      if (!p.live || !p.loaded || k === i) return;
      setTimeout(function () {  // after the transition, which still shows it
        if (current === k || !p.loaded) return;
        p.content.src = "about:blank";
        p.loaded = false;
      }, FLY_FAR_MS + 100);
    });
  }

  function show(i) {
    i = Math.max(0, Math.min(slides.length - 1, i));
    if (i === current) return;
    const previous = current;
    if (previous >= 0) slides[previous].el.classList.remove("current");
    current = i;
    pan = 0;
    const s = slides[i];
    s.el.classList.add("current");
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

  function scrollOrStep(direction) {
    if (overflowing()) {
      const limit = direction > 0 ? maxPan(slides[current]) : 0;
      if (Math.abs(pan - limit) > 0.5) {
        panTo(pan + direction * 0.4 * avail().h / fitScale(slides[current]), true);
        return;
      }
    }
    show(current + direction);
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
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const key = e.key;
    if (/^[0-9]$/.test(key)) {
      typed += key;
      clearTimeout(typedTimer);
      typedTimer = setTimeout(endTyping, 2500);
      updateChrome();
    } else if (key === "Enter" && typed !== "") {
      const n = parseInt(typed, 10);
      endTyping();
      show(n - 1);
    } else if (key === "Escape" && typed !== "") {
      endTyping();
    } else if (key === "ArrowRight" || key === "PageDown" || key === " " || key === "n") {
      show(current + 1);
    } else if (key === "ArrowLeft" || key === "PageUp" || key === "Backspace" || key === "p") {
      show(current - 1);
    } else if (key === "ArrowDown") {
      scrollOrStep(1);
    } else if (key === "ArrowUp") {
      scrollOrStep(-1);
    } else if (key === "Home") {
      show(0);
    } else if (key === "End") {
      show(slides.length - 1);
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

  deck.addEventListener("click", function (e) {
    if (e.target.closest("a, button, input, select, textarea, summary")) return;
    if (String(window.getSelection())) return;  // selecting text
    if (slides[current].kind === "page") {  // a click beside a page only takes the keys back
      takeKeysBack();
      updateChrome();
      return;
    }
    if (e.clientX < window.innerWidth * 0.2) show(current - 1);
    else show(current + 1);
  });

  // Keys an embedded page hands back (see KEY_BRIDGE in assets.py).
  window.addEventListener("message", function (e) {
    const s = slides[current];
    if (s.kind !== "page" || e.source !== s.content.contentWindow || !e.data || e.data.ixia !== "key") return;
    takeKeysBack();
    if (e.data.key === "PageDown") show(current + 1);
    else if (e.data.key === "PageUp") show(current - 1);
    updateChrome();
  });
  // Focus moving into a page shows up as the window losing focus.
  window.addEventListener("blur", function () { setTimeout(updateChrome, 0); });
  window.addEventListener("focus", updateChrome);

  window.addEventListener("hashchange", function () { show(fromHash()); });
  let resizeTimer = 0;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(relayout, 50);
  });

  // ---- Start ----

  document.title = data.title;
  show(fromHash());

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
