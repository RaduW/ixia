// Ixia player: shows window.IXIA.slides one at a time, each scaled to fill the screen.
(function () {
  "use strict";

  const data = window.IXIA;
  const deck = document.getElementById("deck");
  const counter = document.getElementById("counter");
  const slides = [];
  let current = -1;
  let ready = false;    // nothing is scaled before the fonts are in and the diagrams are drawn
  let typed = "";       // digits typed to jump to a slide
  let typedTimer = 0;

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
    const frame = el("div", "frame");
    slide.appendChild(frame);
    if (spec.kind === "page") {
      const iframe = el("iframe");
      iframe.dataset.src = spec.src;  // loaded when the slide is first shown
      iframe.title = spec.ref;
      frame.appendChild(iframe);
    } else {
      const content = el("div", "content");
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
        if (!img.complete) img.addEventListener("load", function () { layout(slide); });
      });
      frame.appendChild(content);
    }
    deck.appendChild(slide);
    slides.push(slide);
  });

  // ---- Scaling ----

  const base = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--base")) || 20;

  function layout(slide) {
    const content = slide.querySelector(".content");
    if (!content || !ready) return;  // a page lays itself out
    const frame = content.parentNode;
    const style = getComputedStyle(slide);
    const availW = slide.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    const availH = slide.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
    const w = content.offsetWidth;
    const h = content.offsetHeight;
    if (!w || !h) return;

    let scale = Math.min(availW / w, availH / h);
    if (slide.classList.contains("text")) {
      // The limits are on the body text: a share of the screen height.
      const min = (data.scale.min / 100) * window.innerHeight / base;
      const max = (data.scale.max / 100) * window.innerHeight / base;
      scale = Math.min(Math.max(scale, min), max);
    }
    content.style.transform = "scale(" + scale + ")";
    frame.style.width = w * scale + "px";
    frame.style.height = h * scale + "px";
    slide.classList.toggle("overflows", w * scale > availW + 1 || h * scale > availH + 1);
    if (slide === slides[current]) updateChrome();
  }

  function layoutAll() { slides.forEach(layout); }

  // ---- Showing a slide ----

  function updateChrome() {
    const slide = slides[current];
    const overflows = slide.classList.contains("overflows") &&
      slide.scrollTop + slide.clientHeight < slide.scrollHeight - 2;
    document.body.classList.toggle("overflows", overflows);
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

  function show(i) {
    i = Math.max(0, Math.min(slides.length - 1, i));
    if (i === current) return;
    if (current >= 0) slides[current].classList.remove("current");
    current = i;
    const slide = slides[i];
    const iframe = slide.querySelector("iframe");
    if (iframe && !iframe.getAttribute("src")) iframe.src = iframe.dataset.src;
    slide.scrollTop = 0;
    slide.classList.add("current");
    takeKeysBack();
    if (location.hash !== "#" + (i + 1)) history.replaceState(null, "", "#" + (i + 1));
    updateChrome();
  }

  function fromHash() {
    const n = parseInt(location.hash.slice(1), 10);
    return Number.isFinite(n) ? n - 1 : 0;
  }

  // ---- Keys and clicks ----

  function scrollOrStep(direction) {
    const slide = slides[current];
    if (slide.classList.contains("overflows")) {
      const atEnd = direction > 0
        ? slide.scrollTop + slide.clientHeight >= slide.scrollHeight - 2
        : slide.scrollTop <= 0;
      if (!atEnd) {
        slide.scrollBy({ top: direction * slide.clientHeight * 0.4, behavior: "smooth" });
        return;
      }
    }
    show(current + direction);
  }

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
    if (slides[current].classList.contains("page")) {  // a click beside a page only takes the keys back
      takeKeysBack();
      updateChrome();
      return;
    }
    if (e.clientX < window.innerWidth * 0.2) show(current - 1);
    else show(current + 1);
  });

  // Keys an embedded page hands back (see KEY_BRIDGE in assets.py).
  window.addEventListener("message", function (e) {
    const iframe = slides[current].querySelector("iframe");
    if (!iframe || e.source !== iframe.contentWindow || !e.data || e.data.ixia !== "key") return;
    takeKeysBack();
    if (e.data.key === "PageDown") show(current + 1);
    else if (e.data.key === "PageUp") show(current - 1);
    updateChrome();
  });
  // Focus moving into a page shows up as the window losing focus.
  window.addEventListener("blur", function () { setTimeout(updateChrome, 0); });
  window.addEventListener("focus", updateChrome);

  deck.addEventListener("scroll", updateChrome, true);
  window.addEventListener("hashchange", function () { show(fromHash()); });
  let resizeTimer = 0;
  window.addEventListener("resize", function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(layoutAll, 50);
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
      layoutAll();
      document.body.classList.add("ready");
    });
})();
