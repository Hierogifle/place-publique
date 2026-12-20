/* Zoomable image with the counted boxes and the counting zones drawn over it (camera page, live page, 3D station).

   FlowViewer.attach(element, {src, boxes, zonesKey, caption}) turns an empty element into the viewer; it returns
   {set({src, boxes}), destroy()}. Boxes are [x0, y0, x1, y1, confidence, zone] in fractions of the image, as stored
   with each measure, and [..., zone, label] for a class other than people (dashed, with its name and a legend); zones come from /api/zones/<key>, in fractions too. Both stay sharp at any zoom (an SVG layer
   over the image, its strokes do not scale). Wheel or +/- to zoom around the pointer, drag to move, double click to
   zoom in, Escape or the reset button to see the whole image. */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const zoneCache = {};
  const fmt = n => n.toLocaleString("fr-FR", {maximumFractionDigits: 2});

  async function zonesOf(key) {
    if (!key) return [];
    if (!zoneCache[key]) zoneCache[key] = fetch(`/api/zones/${encodeURIComponent(key)}`).then(r => r.ok ? r.json() : {zones: []}).then(d => d.zones).catch(() => []);
    return zoneCache[key];
  }

  function el(tag, attrs, parent) {
    const n = tag.startsWith("svg:") ? document.createElementNS(NS, tag.slice(4)) : document.createElement(tag);
    for (const k in attrs || {}) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }

  function attach(root, opts) {
    opts = opts || {};
    root.classList.add("fv-viewer");
    root.innerHTML = "";
    const frame = el("div", {class: "fv-frame", tabindex: "0", "aria-label": "Image analysée : molette ou + et - pour zoomer, glisser pour se déplacer"}, root);
    const stage = el("div", {class: "fv-stage"}, frame);
    const img = el("img", {alt: opts.alt || "Image analysée", draggable: "false"}, stage);
    const hint = el("div", {class: "fv-hint"}, frame); hint.textContent = "Cliquez sur l'image, puis molette pour zoomer"; hint.hidden = true;
    const svg = el("svg:svg", {class: "fv-layer", preserveAspectRatio: "none", "aria-hidden": "true"}, stage);
    const gZones = el("svg:g", {class: "fv-zones"}, svg), gBoxes = el("svg:g", {class: "fv-boxes"}, svg);
    const bar = el("div", {class: "fv-bar"}, root);
    const btn = (label, title, cls) => { const b = el("button", {type: "button", class: "fv-btn " + (cls || ""), title, "aria-label": title}, bar); b.textContent = label; return b; };
    const bIn = btn("+", "Zoomer"), bOut = btn("−", "Dézoomer"), bReset = btn("⤢", "Voir toute l'image");
    const bBoxes = btn("Cadres", "Montrer ou cacher les personnes comptées", "txt"), bZones = btn("Zones", "Montrer ou cacher les zones de comptage", "txt");
    const bFull = btn("⛶", "Plein écran");
    const key = el("span", {class: "fv-certainty", title: "Couleur du cadre : certitude du modèle, du rouge (peu sûr) au vert (sûr)"}, bar);
    key.innerHTML = "peu sûr <i></i> sûr";
    if (opts.overlay === false) key.hidden = true;
    const kinds = el("span", {class: "fv-kinds", title: "Autres classes que les personnes, encadrées en pointillés"}, bar);
    kinds.hidden = true;
    const info = el("span", {class: "fv-info"}, bar);
    let state = {k: 1, x: 0, y: 0}, boxes = [], showBoxes = opts.showBoxes !== false, showZones = !!opts.showZones, natural = null;
    bBoxes.setAttribute("aria-pressed", String(showBoxes)); bZones.setAttribute("aria-pressed", String(showZones));
    if (!opts.overlay && opts.overlay !== undefined) { bBoxes.hidden = bZones.hidden = true; }
    if (!opts.zonesKey) bZones.hidden = true;                 // a camera counted on its whole image has no zones

    function apply() {
      const r = frame.getBoundingClientRect();
      const maxX = r.width * (state.k - 1), maxY = r.height * (state.k - 1);
      state.x = Math.min(0, Math.max(-maxX, state.x)); state.y = Math.min(0, Math.max(-maxY, state.y));
      stage.style.transform = `translate(${state.x}px, ${state.y}px) scale(${state.k})`;
      info.textContent = state.k > 1.01 ? `× ${fmt(state.k)}` : "";
      frame.classList.toggle("zoomed", state.k > 1.01);
    }
    function zoomAt(f, cx, cy) {
      const r = frame.getBoundingClientRect(), k = Math.min(10, Math.max(1, state.k * f));
      const px = (cx ?? r.width / 2), py = (cy ?? r.height / 2);
      state.x = px - (px - state.x) * k / state.k; state.y = py - (py - state.y) * k / state.k; state.k = k; apply();
    }
    function reset() { state = {k: 1, x: 0, y: 0}; apply(); }

    function size() {
      natural = img.naturalWidth ? [img.naturalWidth, img.naturalHeight] : null;
      if (!natural) return;
      svg.setAttribute("viewBox", `0 0 ${natural[0]} ${natural[1]}`);
      frame.style.aspectRatio = `${natural[0]} / ${natural[1]}`;
      draw();
    }
    function draw() {
      gBoxes.innerHTML = "";
      if (!natural) return;
      const [W, H] = natural;
      gBoxes.style.display = showBoxes ? "" : "none";
      const other = {};
      for (const [x0, y0, x1, y1, c, z, label] of boxes) {
        const r = el("svg:rect", {x: x0 * W, y: y0 * H, width: (x1 - x0) * W, height: (y1 - y0) * H, "vector-effect": "non-scaling-stroke", stroke: certaintyColour(c)}, gBoxes);
        if (!label) continue;
        r.classList.add("other"); other[label] = (other[label] || 0) + 1;
        const t = el("svg:text", {x: x0 * W, y: y0 * H, class: "fv-klabel", fill: certaintyColour(c), "font-size": Math.round(W / 110), "stroke-width": W / 1200}, gBoxes); t.textContent = label;
      }
      const ks = Object.entries(other);
      kinds.hidden = !ks.length;
      kinds.innerHTML = ks.length ? '<i aria-hidden="true"></i>' + ks.map(([k, n]) => `${n} ${(n === 1 ? k : { animal: "animaux", bus: "bus" }[k] || k + "s").replace(/[&<>]/g, "")}`).join(" · ") : "";
      drawZones();
    }
    async function drawZones() {
      gZones.innerHTML = "";
      gZones.style.display = showZones ? "" : "none";
      if (!showZones || !natural || !opts.zonesKey) return;
      const [W, H] = natural, zones = await zonesOf(opts.zonesKey);
      gZones.innerHTML = "";
      for (const z of zones) {
        for (const part of z.parts) {
          const p = el("svg:polygon", {points: part.map(([x, y]) => `${x * W},${y * H}`).join(" "), class: z.status === "retirée" ? "off" : z.status === "tendance" ? "trend" : "", "vector-effect": "non-scaling-stroke"}, gZones);
          const t = el("svg:title", {}, p); t.textContent = `${z.id.split("-").pop()} · ${z.name}${z.status !== "comptée" ? ` (${z.status})` : ""}`;
        }
        const big = z.parts.reduce((a, b) => (b.length > a.length ? b : a), z.parts[0]);
        const cx = big.reduce((s, p) => s + p[0], 0) / big.length, cy = big.reduce((s, p) => s + p[1], 0) / big.length;
        const lab = el("svg:text", {x: cx * W, y: cy * H, class: "fv-zlabel"}, gZones); lab.textContent = z.id.split("-").pop();
      }
    }

    img.addEventListener("load", size);
    // the wheel zooms once the image is clicked (or with Ctrl): before that, it scrolls the page as usual
    frame.addEventListener("wheel", e => {
      if (!e.ctrlKey && document.activeElement !== frame && state.k <= 1.01) { hint.hidden = false; clearTimeout(hint.t); hint.t = setTimeout(() => { hint.hidden = true; }, 1600); return; }
      e.preventDefault(); const r = frame.getBoundingClientRect(); zoomAt(e.deltaY < 0 ? 1.25 : 0.8, e.clientX - r.left, e.clientY - r.top);
    }, {passive: false});
    frame.addEventListener("pointerdown", () => frame.focus({preventScroll: true}));
    frame.addEventListener("dblclick", e => { const r = frame.getBoundingClientRect(); if (state.k >= 6) reset(); else zoomAt(2, e.clientX - r.left, e.clientY - r.top); });
    let drag = null;
    frame.addEventListener("pointerdown", e => { if (state.k <= 1.01) return; drag = {x: e.clientX - state.x, y: e.clientY - state.y}; frame.setPointerCapture(e.pointerId); frame.classList.add("grab"); });
    frame.addEventListener("pointermove", e => { if (!drag) return; state.x = e.clientX - drag.x; state.y = e.clientY - drag.y; apply(); });
    const end = () => { drag = null; frame.classList.remove("grab"); };
    frame.addEventListener("pointerup", end); frame.addEventListener("pointercancel", end);
    frame.addEventListener("keydown", e => {
      if (e.key === "+" || e.key === "=") zoomAt(1.25); else if (e.key === "-") zoomAt(0.8); else if (e.key === "Escape" || e.key === "0") reset();
      else if (e.key.startsWith("Arrow")) { const d = 40; if (e.key === "ArrowLeft") state.x += d; if (e.key === "ArrowRight") state.x -= d; if (e.key === "ArrowUp") state.y += d; if (e.key === "ArrowDown") state.y -= d; apply(); }
      else return;
      e.preventDefault();
    });
    bIn.addEventListener("click", () => zoomAt(1.5)); bOut.addEventListener("click", () => zoomAt(1 / 1.5)); bReset.addEventListener("click", reset);
    bBoxes.addEventListener("click", () => { showBoxes = !showBoxes; bBoxes.setAttribute("aria-pressed", String(showBoxes)); draw(); });
    bZones.addEventListener("click", () => { showZones = !showZones; bZones.setAttribute("aria-pressed", String(showZones)); drawZones(); });
    bFull.addEventListener("click", () => { if (document.fullscreenElement) document.exitFullscreen(); else root.requestFullscreen?.(); });
    document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement || document.fullscreenElement === root) reset(); });
    new ResizeObserver(apply).observe(frame);

    function set(o) {
      if (o.boxes !== undefined) boxes = o.boxes || [];
      bBoxes.disabled = !boxes.length;
      bBoxes.title = boxes.length ? "Montrer ou cacher les personnes comptées" : "Image sans cadres enregistrés (mesure ancienne ou image non comptée)";
      if (o.zonesKey !== undefined) opts.zonesKey = o.zonesKey;
      bZones.disabled = !opts.zonesKey;
      if (o.src !== undefined && o.src !== img.getAttribute("src")) {
        if (o.src) img.src = o.src; else img.removeAttribute("src");
        reset();
        let tries = 0;                                  // a video stream (MJPEG) may never fire 'load'
        const poll = setInterval(() => { if (img.naturalWidth || ++tries > 40) { clearInterval(poll); size(); } }, 250);
      }
      else draw();
    }
    set({src: opts.src, boxes: opts.boxes, zonesKey: opts.zonesKey});
    return {set, reset, img, destroy() { img.removeAttribute("src"); root.innerHTML = ""; }};
  }
  // The model's certainty as a colour: red at the detection threshold (CONF_LOW, the least sure it ever keeps), amber
  // half-way, green when sure (ADR 0058). Shared by the live video (app/live.py draws the same scale).
  const CONF_LOW = 0.15, CONF_HIGH = 0.9;   // 0.15: the lowest threshold of configs/detector.json
  function certaintyColour(c) {
    const f = Math.max(0, Math.min(1, ((c ?? CONF_LOW) - CONF_LOW) / (CONF_HIGH - CONF_LOW)));
    return `hsl(${Math.round(120 * f)} ${Math.round(85 - 15 * f)}% ${Math.round(55 - 13 * f)}%)`;
  }
  window.FlowViewer = {attach, certaintyColour};
})();
