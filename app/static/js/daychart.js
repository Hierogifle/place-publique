/* The day of a camera or of the whole station, 8:00 to 20:00 (ADR 0058), drawn with Chart.js (the subject asks for
   Chart.js; Romuald, 18/12: « On utilise Chart.js »).

   DayChart.draw(element, {measured, expected, milestones, now, height, compact, label, onPick, noExpected})
     measured   [{m, v, state}]     minutes since midnight, people, "ok" | "alert" | "below" | "nd"
     expected   [{m, normal, low, high}]   the expected level (mean of comparable days) and the normal band
                                    (mean -/+ 2 standard deviations); outside it, an alert
     milestones [{m, label}]        key moments: first lift, last lift, slopes closed
     now        minute of the day, or null
     compact    a sparkline for a table cell: no axes, no milestones; the tooltip stays
     onPick     called with the measure under the pointer when the curve is clicked
   The chart follows its box's size; hovering shows the values at that time. Needs window.Chart (Chart.js 4). */
(function () {
  const START = 8 * 60, END = 20 * 60;
  const hhmm = m => `${Math.floor(m / 60)} h${m % 60 ? " " + String(m % 60).padStart(2, "0") : ""}`;
  const nb = v => Math.round(v).toLocaleString("fr-FR");
  const css = (v, dflt) => getComputedStyle(document.documentElement).getPropertyValue(v).trim() || dflt;
  const FONT = "Inter, system-ui, sans-serif";

  // a round step of whole people, and a top that is 3 to 5 steps: the curves fill the chart, the labels stay round
  const STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000];
  function scale(v) {
    v = Math.max(v, 5);
    const step = STEPS.find(s => Math.ceil(v / s) <= 5) ?? 10 ** Math.ceil(Math.log10(v / 5));
    return { top: Math.ceil(v / step) * step, step };
  }

  // a colour of the page (any CSS form) with some transparency, for the canvas
  const probe = document.createElement("canvas").getContext("2d");
  function alpha(colour, a) {
    probe.fillStyle = "#000"; probe.fillStyle = colour;
    const c = probe.fillStyle;                                   // "#rrggbb" or "rgba(r, g, b, a)"
    if (c.startsWith("#")) return `rgba(${parseInt(c.slice(1, 3), 16)}, ${parseInt(c.slice(3, 5), 16)}, ${parseInt(c.slice(5, 7), 16)}, ${a})`;
    const [r, g, b] = c.match(/[\d.]+/g);
    return `rgba(${r}, ${g}, ${b}, ${a})`;
  }

  const nearest = (arr, m, gap) => arr.filter(p => Math.abs(p.m - m) <= gap).sort((a, b) => Math.abs(a.m - m) - Math.abs(b.m - m))[0];

  function draw(el, o) {
    el.classList.add("dc");
    el._dc = o;
    if (!window.Chart) { el.textContent = "Graphique indisponible : la bibliothèque Chart.js n'a pas pu être chargée."; return; }
    if (!el._dcParts) {
      el.innerHTML = "";
      const box = document.createElement("div"), canvas = document.createElement("canvas");
      const tip = document.createElement("div"), note = document.createElement("p");
      box.className = "dc-box"; tip.className = "dc-tip"; tip.hidden = true; note.className = "dc-note"; note.hidden = true;
      canvas.setAttribute("role", "img");
      box.appendChild(canvas); el.append(box, tip, note);
      el._dcParts = { box, canvas, tip, note };
      canvas.addEventListener("pointermove", e => hover(el, e));
      canvas.addEventListener("pointerleave", () => hide(el));
      canvas.addEventListener("click", e => {
        const at = minuteAt(el, e), mp = at === null ? null : nearest(el._dcMeas, at, 20);
        if (mp && el._dc.onPick) el._dc.onPick(mp);         // a click on the curve hands back the measure under it
      });
    }
    render(el);
  }

  function render(el) {
    const o = el._dc, small = !!o.compact, { box, canvas, note } = el._dcParts;
    const H = o.height || 180;
    const meas = (o.measured || []).filter(p => p.m >= START && p.m <= END).sort((a, b) => a.m - b.m);   // by the time the image was taken
    const exp = (o.expected || []).filter(p => p.normal !== null && p.normal !== undefined && p.m >= START && p.m <= END);
    const ms = small ? [] : (o.milestones || []).filter(p => p.m >= START && p.m <= END).sort((a, b) => a.m - b.m);
    const { top, step } = scale(Math.max(1, ...meas.map(p => p.v ?? 0), ...exp.map(p => p.high ?? p.normal)) * 1.08);
    el._dcMeas = meas; el._dcExp = exp;
    const C = {
      data: css("--data", "#1f3140"), data2: css("--data-2", "#4b6273"), normal: css("--normal", "#b9c6cf"),
      alert: css("--alert", "#c8342a"), below: css("--below", "#2f7d8c"), surface: css("--surface", "#fff"),
      muted: css("--muted", "#6b625a"), line: css("--line", "#e3ded5"), ink: css("--ink", "#2a2420"),
    };
    canvas.setAttribute("aria-label", o.label || "La journée, de 8 h à 20 h : mesuré et attendu");
    canvas.style.cursor = o.onPick ? "pointer" : "";
    box.style.height = `${H}px`;

    const isGap = p => p.state === "nd" || p.v === null || p.v === undefined;
    const line = meas.map(p => ({ x: p.m, y: isGap(p) ? null : p.v }));
    // a measure alone between two gaps is a dot, the others a line broken where the camera said nothing
    const lone = line.map((p, i) => p.y !== null && (i === 0 || line[i - 1].y === null) && (i === line.length - 1 || line[i + 1].y === null));
    const dots = state => meas.filter(p => p.state === state && !isGap(p)).map(p => ({ x: p.m, y: p.v }));
    const datasets = [
      { data: exp.map(p => ({ x: p.m, y: p.high ?? p.normal })), borderWidth: 0, pointRadius: 0, fill: "+1",
        backgroundColor: alpha(C.normal, 0.45), order: 5 },                                   // the normal band...
      { data: exp.map(p => ({ x: p.m, y: p.low ?? p.normal })), borderWidth: 0, pointRadius: 0, fill: false, order: 5 },
      { data: exp.map(p => ({ x: p.m, y: p.normal })), borderColor: C.data2, borderWidth: 1.5, borderDash: [5, 4],
        pointRadius: 0, fill: false, order: 4 },                                              // ...and the expected level
      { data: line, borderColor: C.data, backgroundColor: C.data, borderWidth: 2.2, spanGaps: false, fill: false,
        borderCapStyle: "round", borderJoinStyle: "round", pointRadius: ctx => (lone[ctx.dataIndex] ? 2.2 : 0),
        pointHoverRadius: ctx => (lone[ctx.dataIndex] ? 2.2 : 0), order: 3 },                // what was measured
      { data: dots("alert"), showLine: false, pointRadius: 4, pointHoverRadius: 4, backgroundColor: C.alert,
        borderColor: C.surface, borderWidth: 1.5, order: 1 },                                 // too many people
      { data: dots("below"), showLine: false, pointRadius: 4, pointHoverRadius: 4, backgroundColor: C.below,
        borderColor: C.surface, borderWidth: 1.5, order: 1 },                                 // too few
    ];

    const marks = {
      id: "dcMarks",
      beforeDatasetsDraw(chart) {                 // key moments of the day, under the curves
        const { ctx, chartArea: a, scales: { x } } = chart;
        ctx.save(); ctx.strokeStyle = alpha(C.muted, 0.8); ctx.lineWidth = 1; ctx.setLineDash([2, 3]);
        for (const p of ms) { const px = x.getPixelForValue(p.m); ctx.beginPath(); ctx.moveTo(px, a.top - 4); ctx.lineTo(px, a.bottom); ctx.stroke(); }
        ctx.restore();
      },
      afterDatasetsDraw(chart) {
        const { ctx, chartArea: a, scales: { x } } = chart;
        ctx.save();
        if (small) { ctx.strokeStyle = C.line; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(a.left, a.bottom); ctx.lineTo(a.right, a.bottom); ctx.stroke(); }
        // no data: a short tick at the bottom
        ctx.strokeStyle = C.muted; ctx.lineWidth = 2;
        for (const p of meas) if (isGap(p)) { const px = x.getPixelForValue(p.m); ctx.beginPath(); ctx.moveTo(px, a.bottom - 6); ctx.lineTo(px, a.bottom); ctx.stroke(); }
        // each milestone label takes the first row where it overlaps no other: above the plot, then inside its top
        ctx.font = `500 11px ${FONT}`; ctx.textBaseline = "alphabetic"; ctx.lineJoin = "round";
        const rows = [[], [], []], rowY = [a.top - 8, a.top + 9, a.top + 21];
        for (const p of ms) {
          const px = x.getPixelForValue(p.m), label = `${hhmm(p.m)} ${p.label}`, width = ctx.measureText(label).width;
          const right = px + 3 + width > a.right;                // near the right edge: written to the left of the line
          const s = right ? px - 3 - width : px + 3, e = s + width;
          const r = [0, 1, 2].find(i => rows[i].every(([c, d]) => e + 4 < c || s > d + 4)) ?? 0;
          rows[r].push([s, e]);
          ctx.textAlign = right ? "right" : "left";
          ctx.strokeStyle = C.surface; ctx.lineWidth = 3; ctx.strokeText(label, right ? px - 3 : px + 3, rowY[r]);
          ctx.fillStyle = C.muted; ctx.fillText(label, right ? px - 3 : px + 3, rowY[r]);
        }
        if (o.now !== null && o.now !== undefined && o.now >= START && o.now <= END) {      // now
          const px = x.getPixelForValue(o.now);
          ctx.strokeStyle = alpha(C.alert, 0.7); ctx.lineWidth = 1.5; ctx.setLineDash([]);
          ctx.beginPath(); ctx.moveTo(px, a.top - (small ? 0 : 4)); ctx.lineTo(px, a.bottom); ctx.stroke();
        }
        if (chart.$dcGuide !== undefined && chart.$dcGuide !== null) {                    // the time under the pointer
          const px = x.getPixelForValue(chart.$dcGuide);
          ctx.strokeStyle = alpha(C.ink, 0.35); ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(px, a.top); ctx.lineTo(px, a.bottom); ctx.stroke();
        }
        ctx.restore();
      },
    };

    const tick = { color: C.muted, font: { family: FONT, size: 11 } };
    const options = {
      responsive: true, maintainAspectRatio: false, animation: false, normalized: true,
      parsing: { xAxisKey: "x", yAxisKey: "y" },
      layout: { padding: small ? { top: 4, bottom: 4, left: 2, right: 2 } : { top: 26, right: 10 } },
      events: [],                                   // hovering and clicks are ours: the tooltip shows all of a time
      plugins: { legend: { display: false }, tooltip: { enabled: false } },
      scales: {
        x: { type: "linear", min: START, max: END, display: !small, border: { color: C.muted },
             grid: { drawOnChartArea: false, color: C.muted, tickLength: 4 },
             ticks: { ...tick, size: 11.5, stepSize: 60, autoSkip: false, maxRotation: 0,
                      callback: v => (v % 120 === 0 ? `${v / 60} h` : "") } },
        y: { min: 0, max: top, display: !small, border: { display: false }, grid: { color: C.line },
             ticks: { ...tick, stepSize: step, callback: v => nb(v) } },
      },
    };
    if (el._chart) el._chart.destroy();
    el._dcParts.tip.hidden = true;               // new data: the next pointer move shows the new values
    el._chart = new Chart(canvas, { type: "line", data: { datasets }, options, plugins: [marks] });
    note.hidden = !(!exp.length && o.noExpected);
    note.textContent = !exp.length && o.noExpected ? o.noExpected : "";
  }

  function minuteAt(el, e) {
    const chart = el._chart;
    if (!chart) return null;
    const r = chart.canvas.getBoundingClientRect(), px = e.clientX - r.left, a = chart.chartArea;
    if (px < a.left || px > a.right) return null;
    return chart.scales.x.getValueForPixel(px);
  }

  function hide(el) {
    el._dcParts.tip.hidden = true;
    if (el._chart && el._chart.$dcGuide !== null) { el._chart.$dcGuide = null; el._chart.draw(); }
  }

  // hover: the values at the time under the pointer
  function hover(el, e) {
    const m = minuteAt(el, e), chart = el._chart, tip = el._dcParts.tip;
    if (m === null) return hide(el);
    const meas = el._dcMeas, exp = el._dcExp;
    const mp = nearest(meas, m, 20), ep = nearest(exp, m, 10);
    if (!mp && !ep) return hide(el);
    const at = (mp || ep).m, exAt = nearest(exp, at, 10);
    chart.$dcGuide = at; chart.draw();
    tip.innerHTML = `<b>${hhmm(at)}</b>` +
      (mp ? `<span>Mesuré : ${mp.state === "nd" || mp.v === null ? "pas de donnée" : nb(mp.v)}${mp.state === "alert" ? " · <em class=\"a\">trop de monde</em>" : mp.state === "below" ? " · <em class=\"b\">trop peu</em>" : ""}</span>` : "") +
      (exAt ? `<span>Attendu : ${nb(exAt.normal)} <small>(normal entre ${nb(exAt.low)} et ${nb(exAt.high)})</small></span>` : "");
    tip.hidden = false;
    const W = el.clientWidth, px = chart.scales.x.getPixelForValue(at);
    tip.style.left = `${Math.max(0, Math.min(W - tip.offsetWidth, px + 10))}px`;
    tip.style.top = `${chart.chartArea.top + 4}px`;
  }

  window.DayChart = { draw, hhmm, START, END };
})();
