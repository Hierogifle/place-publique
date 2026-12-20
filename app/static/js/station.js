/* The station in 3D with its cameras, on real data (ADR 0015 for the design, 0055 for the data).
   Built from the validated mock-up (.agents/stylescapes/maquette.html): same model, same layout. The data comes from
   /api/station, refreshed every 30 s; the model (relief, lifts, crowds) is built once. */
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";

/* ---------------- grain ---------------- */
try {
  const c = document.createElement("canvas"); c.width = c.height = 180;
  const x = c.getContext("2d"), d = x.createImageData(180, 180);
  for (let i = 0; i < d.data.length; i += 4) { const v = 120 + Math.random() * 110; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 34; }
  x.putImageData(d, 0, 0);
  document.documentElement.style.setProperty("--grain", `url(${c.toDataURL()})`);
} catch (e) { /* decorative */ }

/* ---------------- data ---------------- */
let DATA = JSON.parse(document.getElementById("station-data").textContent);
let SITES = DATA.sites;
const VILLAGES = [["Arc 1600", 6.7946, 45.5941], ["Arc 1800", 6.7788, 45.5734], ["Arc 1950", 6.8276, 45.5724], ["Arc 2000", 6.8323, 45.5721]];
const COLORS = { alert: 0xc8342a, below: 0x2f7d8c, nd: 0x6f8595, ok: 0x4b6273, live: 0x4b6273 };
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
let current = null, viewer = null, viewerFor = null;      // no camera shown until one is clicked

const fmt = m => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
const hm = t => t ? new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "";
const nb = v => Math.round(v).toLocaleString("fr-FR");
const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const STATUS = { alert: "Au-dessus de la normale", below: "En dessous de la normale", ok: "Dans la normale", nd: "Pas de donnée", live: "En direct" };
const people = n => `${nb(n)} personne${n > 1 ? "s" : ""}`;
/* the classes other than people, when the model gives some (configs/detector.json): " et 1 dameuse" */
const machines = s => Object.entries(s.counts || {}).filter(([k, n]) => k !== "personne" && n)
  .map(([k, n]) => `${nb(n)} ${esc(n === 1 ? k : { animal: "animaux", bus: "bus" }[k] || k + "s")}`).join(", ");
const othersOf = s => machines(s) ? ` <small>et ${machines(s)}</small>` : "";

function fillPill(el, s) {
  const st = s.state, live = s.kind === "live";
  el.className = `pill ${st} kind-${s.kind}` + (s.id === current ? " sel" : "");
  const v = s.uncounted ? "non comptée" : st === "nd" ? "pas de donnée" : live ? `${people(s.tour && s.present != null ? s.present : s.total)}` : s.total === null ? "…" : people(s.total) + (machines(s) ? ` · ${machines(s)}` : "");
  el.setAttribute("aria-label", `${live ? "Livecam" : "Webcam"} ${s.name} : ${v}${st === "alert" ? ", au-dessus de la normale" : st === "below" ? ", en dessous de la normale" : ""}`);
  el.innerHTML = live ? `<span class="onair">DIRECT</span><b>${esc(s.name)}</b><span>${v}</span>`
                      : `<i class="ph ph-camera" aria-hidden="true"></i><i></i><b>${esc(s.name)}</b><span>${v}</span>`;
}

/* the highest expected point of a forecast (the day's peak may already be past) */
function dayPeak(list) {
  const f = (list || []).filter(x => x.normal !== null);
  return f.length ? f.reduce((a, b) => (b.normal > a.normal ? b : a)) : null;
}
/* the peak still to come today */
function nextPeak(s) {
  return s.kind === "cam" ? dayPeak((s.forecast || []).filter(f => f.m >= DATA.minute)) : null;
}
const peakWhen = p => `vers ${hhmm(p.m)}${p.m < DATA.minute ? ", déjà passé" : ""}`;

/* ---------------- KPI strip ---------------- */
function renderKpis() {
  const up = SITES.filter(s => s.state !== "nd" && s.total !== null);
  const total = up.reduce((a, s) => a + (s.kind === "live" && s.tour && s.present != null ? s.present : s.total), 0);
  const al = SITES.filter(s => s.state === "alert"), be = SITES.filter(s => s.state === "below"), nd = SITES.filter(s => s.state === "nd" && !s.uncounted);
  const names = l => l.map(s => esc(s.name)).join(", ");
  document.getElementById("kpis").innerHTML =
    `<div class="kpi"><div class="t">Personnes comptées en ce moment</div><div class="v"><b>${nb(total)}</b><span>sur ${up.length} caméra${up.length > 1 ? "s" : ""} qui répond${up.length > 1 ? "ent" : ""}</span></div></div>` +
    `<div class="kpi ${al.length ? "alert" : ""}"><div class="t">Alerte : trop de monde</div><div class="v"><b>${al.length}</b><span>${al.length ? names(al) : "aucune caméra"}</span></div></div>` +
    `<div class="kpi ${be.length ? "below" : ""}"><div class="t">Alerte : trop peu de monde</div><div class="v"><b>${be.length}</b><span>${be.length ? names(be) : "aucune caméra"}</span></div></div>` +
    `<div class="kpi"><div class="t">Caméras muettes</div><div class="v"><b>${nd.length}</b><span>${nd.length ? names(nd) : "toutes répondent"}</span></div></div>`;
}

/* ---------------- detail panel ---------------- */
function events(s) {
  const out = [];
  if (s.kind === "live") {
    const last = s.minutes.slice(-1)[0];
    if (last) out.push([last.m, `Au plus ${people(last.max)} dans l'image${s.tour ? `, caméra immobile ${Math.round((last.still ?? 0) * 100)} % de la minute` : ""}.`]);
    const top = s.minutes.reduce((a, b) => (!a || b.max > a.max ? b : a), null);
    if (top && top !== last) out.push([top.m, `Le plus de monde aujourd'hui : ${people(top.max)} dans l'image.`]);
    if (s.minutes.length) out.push([s.minutes[0].m, "Premier comptage de la journée."]);
    return out;
  }
  const pts = s.today;
  for (let i = pts.length - 1; i >= 0; i--) {
    const p = pts[i], prev = pts[i - 1];
    if (i === pts.length - 1) out.push([p.m, p.status === "no_data" ? (p.rejected ? "Image mal assemblée : pas comptée." : "Pas de donnée.") : `${people(p.total)}${p.normal !== null ? `, attendu ${nb(p.normal)}` : ""}.`]);
    else if (p.alert && !(prev && prev.alert)) out.push([p.m, `Trop de monde : ${nb(p.total)} pour ${nb(p.normal)} attendu (plus de 2 écarts types au-dessus).`]);
    else if (p.below && !(prev && prev.below)) out.push([p.m, `Trop peu : ${nb(p.total)} pour ${nb(p.normal)} attendu (plus de 2 écarts types en dessous).`]);
    else if (p.status === "no_data" && !(prev && prev.status === "no_data")) out.push([p.m, p.rejected ? "L'image arrive mal assemblée : elle n'est plus comptée." : "La caméra cesse de répondre."]);
    if (out.length >= 6) break;
  }
  if (pts.length) out.push([pts[0].m, "Première mesure de la journée."]);
  return out;
}

const mainEl = document.getElementById("main"), panelEl = document.getElementById("panel");
function closePanel() {
  if (viewer) viewer.destroy();
  viewer = null; viewerFor = null; current = null;
  panelEl.hidden = true; mainEl.classList.remove("open");
  SITES.forEach(x => scene3.zones && scene3.zones[x.id] && fillPill(scene3.zones[x.id].pill, x));
  if (scene3.ok) scene3.highlight(null);
}
document.getElementById("p-close").addEventListener("click", closePanel);
document.addEventListener("keydown", e => { if (e.key === "Escape" && current) closePanel(); });

function renderPanel(s, fresh) {
  const st = s.state;
  document.getElementById("p-code").textContent = s.kind === "live" ? "Livecam vidéo, suivie en continu" : `Webcam, une image toutes les ${Math.round(s.interval_s / 60)} min`;
  const stEl = document.getElementById("p-status");
  stEl.className = "status " + st;
  panelEl.hidden = false; mainEl.classList.add("open");
  stEl.innerHTML = `<i></i>${s.uncounted ? "Non comptée" : st === "ok" && s.normal === null ? "Normale à venir" : STATUS[st]}`;
  document.getElementById("p-name").textContent = s.name;
  document.getElementById("p-where").textContent = s.where || "";
  const shot = document.getElementById("shot");
  if (fresh || viewerFor !== s.id) {
    if (viewer) viewer.destroy();
    viewer = null; viewerFor = s.id;
    if (s.kind === "live" && st !== "nd") viewer = FlowViewer.attach(shot, { src: `/live/${s.key}/stream`, overlay: false, alt: `Vidéo analysée en direct de ${s.name}` });
    else if (s.kind === "cam" && s.image) viewer = FlowViewer.attach(shot, { src: `/media/${encodeURIComponent(s.image)}`, boxes: s.boxes, zonesKey: s.zones_key, alt: `Image analysée de ${s.name}, personnes comptées encadrées` });
    else shot.innerHTML = `<div class="nd"><i class="ph ph-cloud-fog" aria-hidden="true"></i>${s.kind === "live" ? esc(s.error || "Le direct ne tourne pas.") : "Pas encore d'image analysée."}</div>`;
  } else if (viewer && s.kind === "cam") viewer.set({ src: `/media/${encodeURIComponent(s.image)}`, boxes: s.boxes });
  const tag = document.getElementById("shot-tag");
  tag.textContent = s.kind === "live" ? (s.tour ? (s.moving ? "Caméra en mouvement : passages en pause" : "Caméra immobile : passages comptés") : "")
    : s.image ? `Image ${s.image_t ? "prise à " + hm(s.image_t) : ""}${s.image_counted ? ` · ${people(s.total ?? 0)} ${s.zones_key ? "dans les zones" : "dans l'image"}${s.boxes ? "" : " · cadres dessinés dans l'image (mesure ancienne)"}` : " · non comptée"}` : "";
  const facts = document.getElementById("facts"), voice = document.getElementById("voice");
  if (s.kind === "live") {
    const hour = s.minutes.filter(m => m.m >= DATA.minute - 60), top = hour.length ? Math.max(...hour.map(m => m.max)) : null;
    const vname = v => v.name || `vue ${v.id}`;
    facts.innerHTML = `<div><div class="t">Personnes dans l'image</div><div class="v">${st === "nd" ? "—" : nb(s.total)}${s.view ? ` <small>${esc(vname(s.view))}</small>` : ""}${st === "nd" ? "" : othersOf(s)}</div></div>` +
      (s.tour ? `<div><div class="t">Sur tout le tour</div><div class="v">${s.present === null || s.present === undefined ? "—" : nb(s.present)} <small>chaque vue une fois</small></div></div>`
              : `<div><div class="t">Au plus, cette dernière heure</div><div class="v">${top === null ? "—" : nb(top)}</div></div>`) +
      `<div><div class="t">Passages comptés</div><div class="v">${nb(s.passages)} <small>caméra immobile</small></div></div>` +
      `<div><div class="t">La caméra</div><div class="v small">${st === "nd" ? "ne répond pas" : s.moving ? "tourne" : "est immobile"}</div></div>`;
    const seen = (s.views || []).filter(v => v.count !== null && v.age_s !== null && v.age_s <= 900);
    voice.textContent = st === "nd" ? "Le direct ne tourne pas : je préfère ne rien dire plutôt que d'écrire zéro."
      : s.tour ? (seen.length ? `${(s.groups || []).length ? (s.groups.map(g => `${g.group} : ${people(g.count)}`).join(" ; ") + ". ") : ""}Par vue : ${seen.map(v => `${vname(v)} ${nb(v.count)}`).join(", ")}. Une vue revue remplace son chiffre, elle ne s'y ajoute pas.`
                              : "Cette caméra fait le tour de ses vues. Chaque arrêt compte les personnes de la vue montrée ; une vue revue remplace son chiffre.")
      : "Rien à signaler.";
  } else {
    const peak = s.kind === "cam" ? dayPeak(s.forecast) : null, cls = st === "alert" ? "alert" : st === "below" ? "below" : "";
    facts.innerHTML = `<div><div class="t">Personnes ${s.zones_key ? "dans les zones" : "dans l'image"}</div><div class="v ${cls}">${st === "nd" || s.total === null ? "?" : nb(s.total) + othersOf(s)}</div></div>` +
      `<div><div class="t">Attendu à cette heure</div><div class="v">${s.normal === null ? "à venir" : nb(s.normal)}${s.normal !== null ? ` <small>normal de ${nb(s.low)} à ${nb(s.high)}</small>` : ""}</div></div>` +
      `<div><div class="t">Pic attendu aujourd'hui</div><div class="v">${peak ? `${nb(peak.normal)} <small>${peakWhen(peak)}</small>` : "<small>pas encore assez de jours</small>"}</div></div>` +
      `<div><div class="t">Dernière mesure</div><div class="v">${s.t ? hm(s.t) : "—"}</div></div>`;
    voice.textContent = s.uncounted ? `${s.error || "Caméra non comptée"}. Son image reste affichée, sans chiffre.` : st === "nd" ? (s.error && s.error.startsWith("Image mal assemblée") ? `${s.error}. Ce chiffre ne serait pas fiable : nous ne le comptons pas.` : "La caméra ne répond pas. Je préfère vous dire que je ne sais pas plutôt que d'écrire zéro.")
      : st === "alert" ? "Trop de monde : plus de 2 écarts types au-dessus de l'attendu. Je préviendrais l'accueil."
      : st === "below" ? "Trop peu de monde : plus de 2 écarts types en dessous de l'attendu. La remontée peut être allégée."
      : s.normal === null ? "Pas encore d'attendu : il faut 3 jours comparables déjà mesurés à cette caméra." : "Rien à signaler, tout suit son cours.";
  }
  document.getElementById("hist").innerHTML = events(s).map(([m, t]) => `<li><span>${hhmm(m)}</span>${esc(t)}</li>`).join("") || "<li><span></span>Rien encore aujourd'hui.</li>";
  const open = document.getElementById("p-open");
  open.href = s.kind === "live" ? `/live/${s.key}` : `/camera?cam=${s.cam_id}`;
  open.textContent = s.kind === "live" ? "Ouvrir le direct en grand, avec le suivi" : "Ouvrir la fiche complète de la caméra";
}

/* ---------------- the day: one chart per camera, one for the station (ADR 0058) ---------------- */
const hhmm = m => DayChart.hhmm(Math.round(m));
const stateOf = p => p.status === "no_data" ? "nd" : p.alert ? "alert" : p.below ? "below" : "ok";
function measuredOf(s) {
  return s.kind === "cam" ? s.today.map(p => ({ m: p.m, v: p.total, state: stateOf(p) }))
                          : s.minutes.map(p => ({ m: p.m, v: p.max, state: "ok" }));
}
function milestonesOf(s) {
  const H = DATA.hours || {}, st = H.station, c = s && (H.cameras || {})[s.name];
  const out = c ? [{ m: c.open, label: `ouverture ${c.lift}` }, { m: c.last, label: "dernière montée" }]
                : st ? [{ m: st.first_lift, label: "ouverture des remontées" }, { m: st.last_lift, label: "dernières montées" }] : [];
  if (st) out.push({ m: st.slopes_closed, label: "pistes fermées" });
  return out;
}
const dayLabel = () => { const d = new Date(DATA.now); return `${d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })} · ${DATA.day.label}${DATA.day.holiday ? " · " + DATA.day.holiday : ""}${DATA.day.off ? " : " + DATA.day.off : ""}`; };
const KEY = `<span><i class="k-meas"></i>Mesuré</span><span><i class="k-exp"></i>Attendu (moyenne des jours comparables)</span><span><i class="k-band"></i>Normal (± 2 écarts types)</span><span><i class="k-alert"></i>Trop de monde</span><span><i class="k-below"></i>Trop peu</span>`;

function renderDay(s) {
  DayChart.draw(document.getElementById("p-day"), {
    measured: measuredOf(s), expected: s.kind === "cam" ? s.forecast : [], milestones: milestonesOf(s), now: DATA.minute, height: 190,
    label: `Journée de ${s.name}, de 8 h à 20 h`,
    noExpected: s.kind === "cam" ? "Attendu : il faut au moins 3 jours comparables déjà mesurés à cette caméra." : "Livecam : chaque minute, le plus de personnes vues dans l'image. Pas encore d'attendu.",
  });
  document.getElementById("day-title").textContent = `Aujourd'hui, ${dayLabel()}`;
  document.getElementById("day-key").innerHTML = s.kind === "cam" ? KEY : `<span><i class="k-meas"></i>Le plus de personnes dans l'image, minute par minute</span>`;
}

/* the station's day: the webcams added up, slot by slot, against what the same kind of day usually brings */
function stationDay() {
  const cams = SITES.filter(s => s.kind === "cam" && s.active);
  const slots = [];
  for (let m = DayChart.START; m <= DayChart.END; m += 15) slots.push(m);
  const at = (s, m) => {                                  // the camera's last good count at most 45 min before m
    let best = null;
    for (const p of s.today) if (p.status === "ok" && p.total !== null && p.m <= m && m - p.m <= 45 && (!best || p.m > best.m)) best = p;
    return best;
  };
  const withExp = cams.filter(s => (s.forecast || []).some(f => f.normal !== null));
  const complete = withExp.length === cams.length && cams.length > 0;
  const measured = [], expected = [];
  for (const m of slots) {
    if (complete) {
      const fs = cams.map(s => s.forecast.find(f => f.m === m)).filter(f => f && f.normal !== null);
      if (fs.length === cams.length) {
        const n = fs.reduce((a, f) => a + f.normal, 0), sd = Math.sqrt(fs.reduce((a, f) => a + (f.sd || 0) ** 2, 0));
        expected.push({ m, normal: n, sd, low: Math.max(0, n - 2 * sd), high: n + 2 * sd });
      }
    }
    if (m > DATA.minute) continue;
    const pts = cams.map(s => at(s, m)).filter(Boolean);
    if (!pts.length) continue;
    const v = pts.reduce((a, p) => a + p.total, 0), e = expected.find(x => x.m === m);
    measured.push({ m, v, n: pts.length, state: pts.length < cams.length ? "ok" : e && v > e.high && v - e.normal >= 5 ? "alert" : e && v < e.low && e.normal - v >= 5 ? "below" : "ok" });
  }
  return { cams, withExp, complete, measured, expected };
}

function renderSteer() {
  const sd = stationDay(), H = DATA.hours || {};
  document.getElementById("st-day").textContent = `${dayLabel()}${H.station ? ` · remontées de ${hhmm(H.station.first_lift)} à ${hhmm(H.station.last_lift)}, pistes fermées à ${hhmm(H.station.slopes_closed)}` : ""}`;
  DayChart.draw(document.getElementById("st-chart"), {
    measured: sd.measured, expected: sd.expected, milestones: milestonesOf(null), now: DATA.minute, height: 240,
    label: "Journée de la station : personnes comptées sur les webcams, de 8 h à 20 h",
    noExpected: `Attendu de la station : il manque l'historique de ${sd.cams.length - sd.withExp.length} webcam${sd.cams.length - sd.withExp.length > 1 ? "s" : ""} sur ${sd.cams.length} (${sd.cams.filter(s => !sd.withExp.includes(s)).map(s => s.name).join(", ")}).`,
  });
  document.getElementById("st-key").innerHTML = KEY;
  const last = sd.measured.slice(-1)[0], eNow = sd.expected.filter(e => e.m <= DATA.minute).slice(-1)[0];
  const peak = dayPeak(sd.expected);
  document.getElementById("st-figs").innerHTML =
    `<div><span>Comptées sur les webcams</span><b>${last ? nb(last.v) : "—"}</b><small>${last ? `à ${hhmm(last.m)}, ${last.n} webcam${last.n > 1 ? "s" : ""}` : "pas encore de mesure"}</small></div>` +
    `<div><span>Attendu à cette heure</span><b>${eNow ? nb(eNow.normal) : "—"}</b><small>${eNow ? `normal entre ${nb(eNow.low)} et ${nb(eNow.high)}` : "pas encore assez de jours"}</small></div>` +
    `<div><span>Pic attendu de la journée</span><b>${peak ? nb(peak.normal) : "—"}</b><small>${peak ? peakWhen(peak) : "pas encore assez de jours"}</small></div>`;

  // what needs a look now, most urgent first
  const items = [];
  for (const s of SITES) {
    const where = `<button type="button" data-site="${s.id}">${esc(s.name)}</button>`;
    if (s.state === "alert") items.push([0, "alert", `${where} : <b>${nb(s.total)}</b> personnes, attendu ${nb(s.normal)} (normal jusqu'à ${nb(s.high)}). Trop de monde : prévenir l'accueil, renforcer la remontée.`]);
    else if (s.state === "below") items.push([1, "below", `${where} : <b>${nb(s.total)}</b> personnes, attendu ${nb(s.normal)} (normal à partir de ${nb(s.low)}). Presque personne : la remontée peut être allégée.`]);
    // a machine is worth a look whatever the crowd; the model misses about half of them, so it never says "none"
    if (s.state !== "nd" && machines(s)) items.push([2, "mach", `${where} : <b>${machines(s)}</b> en vue${s.t ? ` à ${hm(s.t)}` : ""}.`]);
    if (s.state === "alert" || s.state === "below") continue;
    if (s.uncounted) { /* shown, never counted: nothing to watch */ }
    else if (s.state === "nd") items.push([2, "nd", `${where} : ${s.error && s.error.startsWith("Image mal assemblée") ? "image mal assemblée, pas comptée" : s.kind === "live" ? (esc(s.error) || "le direct ne tourne pas") : "ne répond pas"}${s.t ? ` (dernière mesure ${hm(s.t)})` : ""}.`]);
  }
  if (H.station) {
    const left = H.station.last_lift - DATA.minute;
    if (left > 0 && left <= 60) items.push([3, "time", `Dernières montées dans ${left} min (${hhmm(H.station.last_lift)}) : la descente de fin de journée commence.`]);
    else if (DATA.minute < H.station.first_lift) items.push([3, "time", `Ouverture des remontées à ${hhmm(H.station.first_lift)}.`]);
  }
  // only where the expected crowd still rises: a peak below the present level is no news
  const soon = SITES.filter(s => s.kind === "cam" && s.normal !== null).map(s => [s, nextPeak(s)])
    .filter(([s, p]) => p && p.m - DATA.minute <= 90 && p.normal - s.normal >= 2);
  for (const [s, p] of soon) items.push([4, "peak", `<button type="button" data-site="${s.id}">${esc(s.name)}</button> : le monde attendu monte encore, environ ${nb(p.normal)} personnes vers ${hhmm(p.m)}.`]);
  const noHist = SITES.filter(s => s.kind === "cam" && s.state !== "nd" && s.normal === null);
  if (noHist.length) items.push([5, "info", `Pas encore d'attendu pour ${noHist.map(s => esc(s.name)).join(", ")} : il faut 3 jours comparables déjà mesurés.`]);
  items.sort((a, b) => a[0] - b[0]);
  const ICON = { alert: "ph-warning", below: "ph-arrow-down", nd: "ph-cloud-fog", mach: "ph-truck", time: "ph-clock", peak: "ph-trend-up", info: "ph-info" };
  document.getElementById("st-alerts").innerHTML = items.length
    ? items.map(([, c, h]) => `<li class="${c}"><i class="ph ${ICON[c]}" aria-hidden="true"></i><p>${h}</p></li>`).join("")
    : `<li class="ok"><i class="ph ph-check-circle" aria-hidden="true"></i><p>Rien à signaler : toutes les caméras répondent et restent dans la normale.</p></li>`;

  // camera by camera
  const rows = SITES.slice().sort((a, b) => ({ alert: 0, below: 1, nd: 3 }[a.state] ?? 2) - ({ alert: 0, below: 1, nd: 3 }[b.state] ?? 2) || a.name.localeCompare(b.name));
  document.getElementById("st-rows").innerHTML = rows.map(s => {
    const live = s.kind === "live", now = s.state === "nd" ? null : live ? (s.tour && s.present != null ? s.present : s.total) : s.total;
    const gap = !live && s.normal !== null && s.total !== null && s.sd ? (s.total - s.normal) / s.sd : null;
    const top = live ? (s.minutes.length ? Math.max(...s.minutes.map(p => p.max)) : null) : (s.today.filter(p => p.total !== null).length ? Math.max(...s.today.filter(p => p.total !== null).map(p => p.total)) : null);
    const pk = s.kind === "cam" ? dayPeak(s.forecast) : null;
    return `<tr class="${s.state}">
      <th scope="row"><button type="button" data-site="${s.id}"><i class="ph ${live ? "ph-video-camera" : "ph-camera"}" aria-hidden="true"></i>${esc(s.name)}</button><small>${live ? "livecam" : "webcam"}</small></th>
      <td class="num">${now === null ? "—" : nb(now)}</td>
      <td class="num">${live ? "<small>pas d'historique</small>" : s.normal === null ? "<small>à venir</small>" : `${nb(s.normal)} <small>${nb(s.low)}–${nb(s.high)}</small>`}</td>
      <td><span class="badge ${s.state}">${s.state === "alert" ? `trop de monde${gap ? ` (+${gap.toFixed(1).replace(".", ",")} σ)` : ""}` : s.state === "below" ? `trop peu${gap ? ` (${gap.toFixed(1).replace(".", ",")} σ)` : ""}` : s.state === "nd" ? "pas de donnée" : live ? "en direct" : s.normal === null ? "normale à venir" : "normal"}</span></td>
      <td class="num">${pk ? `${nb(pk.normal)} <small>${peakWhen(pk)}</small>` : "<small>—</small>"}</td>
      <td class="num">${top === null ? "—" : nb(top)}</td>
      <td class="num"><small>${live ? (s.state === "nd" ? "—" : "en continu") : s.t ? hm(s.t) : "—"}</small></td>
      <td class="spark" data-spark="${s.id}"></td></tr>`;
  }).join("");
  for (const td of document.querySelectorAll("[data-spark]")) {
    const s = SITES.find(x => x.id === td.dataset.spark);
    DayChart.draw(td, { measured: measuredOf(s), expected: s.kind === "cam" ? s.forecast : [], milestones: [], now: DATA.minute, height: 40, compact: true, label: `Journée de ${s.name}, de 8 h à 20 h` });
  }
}
document.getElementById("steer").addEventListener("click", e => {
  const b = e.target.closest("[data-site]");
  if (!b) return;
  select(b.dataset.site, true);
  document.getElementById("main").scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
});

/* ---------------- 3D scale model ---------------- */
const scene3 = { ok: false };
function buildScene() {
  const DEM = window.ARCS_DEM, OSM = window.ARCS_OSM2;
  if (!DEM || !OSM) throw new Error("data missing");
  const raw = Uint8Array.from(atob(DEM.data), c => c.charCodeAt(0));
  const H16 = new Uint16Array(raw.buffer);
  const { w: GW, h: GH, lon0, lon1, lat0, lat1, min: HMIN } = DEM;
  const latC = (lat0 + lat1) / 2, lonC = (lon0 + lon1) / 2, EX = 1.4;
  const kx = Math.cos(latC * Math.PI / 180) * 111320 / 10, kz = 111130 / 10;
  const toX = lon => (lon - lonC) * kx, toZ = lat => -(lat - latC) * kz;
  const hAt = (lon, lat) => {
    const fi = Math.min(GW - 1.001, Math.max(0, (lon - lon0) / (lon1 - lon0) * (GW - 1)));
    const fj = Math.min(GH - 1.001, Math.max(0, (lat1 - lat) / (lat1 - lat0) * (GH - 1)));
    const i = Math.floor(fi), j = Math.floor(fj), tx = fi - i, ty = fj - j, g = (a, b) => H16[b * GW + a];
    return HMIN + g(i, j) * (1 - tx) * (1 - ty) + g(i + 1, j) * tx * (1 - ty) + g(i, j + 1) * (1 - tx) * ty + g(i + 1, j + 1) * tx * ty;
  };
  const yAt = (lon, lat) => (hAt(lon, lat) - HMIN) * EX / 10;

  const canvas = document.getElementById("gl"), host = document.getElementById("scene");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 5, 6000);
  const labels = new CSS2DRenderer({ element: document.getElementById("labels") });

  scene.add(new THREE.HemisphereLight(0xffffff, 0xcdbfae, 1.3));
  const sun = new THREE.DirectionalLight(0xfff3e2, 1.9);
  sun.position.set(-520, 760, -380); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -560, right: 560, top: 520, bottom: -520, near: 10, far: 2200 });
  sun.shadow.bias = -0.0008;
  scene.add(sun);

  // terrain: low-poly, flat-shaded, coloured by slope and altitude
  const pos = new Float32Array(GW * GH * 3);
  for (let j = 0; j < GH; j++) for (let i = 0; i < GW; i++) {
    const lon = lon0 + (lon1 - lon0) * i / (GW - 1), lat = lat1 - (lat1 - lat0) * j / (GH - 1), k = (j * GW + i) * 3;
    pos[k] = toX(lon); pos[k + 1] = (H16[j * GW + i]) * EX / 10; pos[k + 2] = toZ(lat);
  }
  const idx = [];
  for (let j = 0; j < GH - 1; j++) for (let i = 0; i < GW - 1; i++) { const a = j * GW + i, b = a + 1, c = a + GW, d = c + 1; idx.push(a, c, b, b, c, d); }
  let geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.BufferAttribute(pos, 3)); geo.setIndex(idx);
  geo = geo.toNonIndexed(); geo.computeVertexNormals();
  const P = geo.attributes.position, N = geo.attributes.normal, col = new Float32Array(P.count * 3);
  const C = h => new THREE.Color(h);
  const SNOW = C("#f3f5f4"), SNOW2 = C("#e4eaee"), ROCK = C("#aab3b9"), ROCK2 = C("#8f9aa2"), MEAD = C("#dcdccd"), MEAD2 = C("#cfd1bf");
  let seed = 11; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  for (let f = 0; f < P.count; f += 3) {
    const ny = (N.getY(f) + N.getY(f + 1) + N.getY(f + 2)) / 3, hy = (P.getY(f) + P.getY(f + 1) + P.getY(f + 2)) / 3, hm = HMIN + hy * 10 / EX;
    let c = hm < 1000 ? MEAD2 : hm < 1250 ? MEAD : SNOW;
    if (ny < .86 && c === SNOW) c = SNOW2;
    if (ny < .70) c = ROCK; if (ny < .52) c = ROCK2;
    const j = 1 + (rnd() - .5) * .035;
    for (let v = 0; v < 3; v++) { col[(f + v) * 3] = c.r * j; col[(f + v) * 3 + 1] = c.g * j; col[(f + v) * 3 + 2] = c.b * j; }
  }
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
  const terrain = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ vertexColors: true, flatShading: true }));
  terrain.receiveShadow = true; scene.add(terrain);

  // the base of the scale model: walnut sides, like a model on a table
  const BASE = -14, sp = [];
  const edge = (i, j) => { const k = (j * GW + i) * 3; return [pos[k], pos[k + 1], pos[k + 2]]; };
  const wall = (pts) => { for (let n = 0; n < pts.length - 1; n++) { const [a, b] = [pts[n], pts[n + 1]]; sp.push(a[0], a[1], a[2], a[0], BASE, a[2], b[0], b[1], b[2], b[0], b[1], b[2], a[0], BASE, a[2], b[0], BASE, b[2]); } };
  wall(Array.from({ length: GW }, (_, i) => edge(i, GH - 1)));
  wall(Array.from({ length: GH }, (_, j) => edge(GW - 1, GH - 1 - j)));
  wall(Array.from({ length: GW }, (_, i) => edge(GW - 1 - i, 0)));
  wall(Array.from({ length: GH }, (_, j) => edge(0, j)));
  const sideGeo = new THREE.BufferGeometry(); sideGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(sp), 3)); sideGeo.computeVertexNormals();
  scene.add(new THREE.Mesh(sideGeo, new THREE.MeshLambertMaterial({ color: 0x9c7f66, side: THREE.DoubleSide })));
  const xs = toX(lon1) - toX(lon0), zs = toZ(lat0) - toZ(lat1);
  const plate = new THREE.Mesh(new THREE.BoxGeometry(xs + 30, 6, zs + 30), new THREE.MeshLambertMaterial({ color: 0xe9e3d8 }));
  plate.position.y = BASE - 3; plate.receiveShadow = true; scene.add(plate);

  // conifers
  const treeGeo = new THREE.ConeGeometry(1.5, 4.6, 6); treeGeo.translate(0, 2.3, 0);
  const TN = 3200, trees = new THREE.InstancedMesh(treeGeo, new THREE.MeshLambertMaterial({ color: 0xffffff, flatShading: true }), TN);
  trees.castShadow = true;
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), sc = new THREE.Vector3(), v3 = new THREE.Vector3(), tc = new THREE.Color();
  const patch = (lon, lat) => Math.sin(lon * 900) * Math.cos(lat * 1100) + Math.sin((lon + lat) * 2300) * .6;
  let placed = 0;
  for (let t = 0; t < 40000 && placed < TN; t++) {
    const lon = lon0 + rnd() * (lon1 - lon0), lat = lat0 + rnd() * (lat1 - lat0), hm = hAt(lon, lat);
    if (hm < 1050 || hm > 2150 || patch(lon, lat) < -.2) continue;
    const e = .0008, slope = Math.hypot(hAt(lon + e, lat) - hAt(lon - e, lat), hAt(lon, lat + e) - hAt(lon, lat - e)) / (2 * e * 111000);
    if (slope > .75) continue;
    sc.setScalar(.75 + rnd() * .7); v3.set(toX(lon), yAt(lon, lat) - .3, toZ(lat));
    trees.setMatrixAt(placed, m4.compose(v3, q, sc));
    trees.setColorAt(placed, tc.set(0x5c7a66).offsetHSL(0, (rnd() - .5) * .06, (rnd() - .5) * .07));
    placed++;
  }
  trees.count = placed; scene.add(trees);

  // villages: stepped residence blocks in paper and walnut
  const blocks = [], roofs = [];
  VILLAGES.forEach(([name, lon, lat], vi) => {
    const cx = toX(lon), cz = toZ(lat);
    for (let b = 0; b < 16; b++) {
      const a = rnd() * Math.PI * 2, r = 3 + rnd() * 20, x = cx + Math.cos(a) * r, z = cz + Math.sin(a) * r;
      const lo = lonC + x / kx, la = latC - z / kz, y = yAt(lo, la);
      const w = 3 + rnd() * 5, d = 2.5 + rnd() * 3.5, h = 2.5 + rnd() * 6, ry = (vi % 2 ? .4 : -.3) + (rnd() - .5) * .3;
      blocks.push([x, y, z, w, h, d, ry]); roofs.push([x, y + h, z, w + .5, .9, d + .5, ry]);
    }
    const div = document.createElement("div"); div.className = "village"; div.textContent = name;
    const o = new CSS2DObject(div); o.position.set(cx, yAt(lon, lat) + 14, cz); scene.add(o);
  });
  const boxGeo = new THREE.BoxGeometry(1, 1, 1); boxGeo.translate(0, .5, 0);
  const inst = (list, color) => {
    const im = new THREE.InstancedMesh(boxGeo, new THREE.MeshLambertMaterial({ color }), list.length); im.castShadow = true; im.receiveShadow = true;
    list.forEach(([x, y, z, w, h, d, ry], i) => { q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry); im.setMatrixAt(i, m4.compose(v3.set(x, y - .4, z), q, sc.set(w, h, d))); });
    scene.add(im);
  };
  inst(blocks, 0xefe9df); inst(roofs, 0x6b5442);

  // pistes: faint lines draped on the snow
  const pv = [];
  OSM.pistes.forEach(p => { for (let n = 0; n < p.c.length - 1; n++) { const [a, b] = [p.c[n], p.c[n + 1]]; pv.push(toX(a[0]), yAt(a[0], a[1]) + .5, toZ(a[1]), toX(b[0]), yAt(b[0], b[1]) + .5, toZ(b[1])); } });
  const pg = new THREE.BufferGeometry(); pg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(pv), 3));
  scene.add(new THREE.LineSegments(pg, new THREE.LineBasicMaterial({ color: 0x8ea2b0, transparent: true, opacity: .45 })));

  // lifts: cable, pylons, stations
  const cv = [], pyl = [], sta = [], liftLine = {};
  OSM.lifts.forEach(l => {
    const [a, b] = l.c, A = new THREE.Vector3(toX(a[0]), yAt(a[0], a[1]) + 3.2, toZ(a[1])), B = new THREE.Vector3(toX(b[0]), yAt(b[0], b[1]) + 3.2, toZ(b[1]));
    cv.push(A.x, A.y, A.z, B.x, B.y, B.z); liftLine[l.n] = [A, B];
    const len = A.distanceTo(B), steps = Math.max(1, Math.floor(len / 22));
    for (let s = 1; s < steps; s++) { const t = s / steps, x = A.x + (B.x - A.x) * t, z = A.z + (B.z - A.z) * t, top = A.y + (B.y - A.y) * t, lo = lonC + x / kx, la = latC - z / kz, g = yAt(lo, la); if (top - g > .5) pyl.push([x, g, z, top - g]); }
    sta.push(A, B);
  });
  const cg = new THREE.BufferGeometry(); cg.setAttribute("position", new THREE.BufferAttribute(new Float32Array(cv), 3));
  scene.add(new THREE.LineSegments(cg, new THREE.LineBasicMaterial({ color: 0x1f3140, transparent: true, opacity: .75 })));
  const pylGeo = new THREE.CylinderGeometry(.22, .3, 1, 5); pylGeo.translate(0, .5, 0);
  const pm4 = new THREE.InstancedMesh(pylGeo, new THREE.MeshLambertMaterial({ color: 0x3f5566 }), pyl.length);
  pyl.forEach(([x, y, z, h], i) => pm4.setMatrixAt(i, m4.compose(v3.set(x, y, z), q.identity(), sc.set(1, h, 1)))); pm4.castShadow = true; scene.add(pm4);
  const sm = new THREE.InstancedMesh(boxGeo, new THREE.MeshLambertMaterial({ color: 0x3f5566 }), sta.length);
  sta.forEach((p, i) => { const lo = lonC + p.x / kx, la = latC - p.z / kz; sm.setMatrixAt(i, m4.compose(v3.set(p.x, yAt(lo, la) - .2, p.z), q.identity(), sc.set(2.6, 2.2, 2.6))); }); sm.castShadow = true; scene.add(sm);
  const selTube = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ color: 0x1f3140 })); scene.add(selTube);

  // zones: footprint, a small crowd sized by the count, a floating pill
  const zones = {};
  const bodyGeo = new THREE.CylinderGeometry(.3, .38, 1.25, 6); bodyGeo.translate(0, .62, 0);
  const headGeo = new THREE.SphereGeometry(.3, 6, 5); headGeo.translate(0, 1.55, 0);
  const COATS = [0x3f5566, 0x6b625a, 0x8a7a68, 0x2a2420, 0x5c7a8c, 0x9a8a78];
  SITES.filter(s => s.lnglat).forEach(s => {
    const st = s.state, [lon, lat] = s.lnglat, x = toX(lon), z = toZ(lat), y = yAt(lon, lat);
    const g = new THREE.Group(); g.position.set(x, 0, z); scene.add(g);
    const R = st === "nd" ? 7 : 5 + Math.sqrt(s.total || 0) * 1.15;
    const color = COLORS[st];
    let top = y; for (let a = 0; a < 8; a++) top = Math.max(top, yAt(lon + Math.cos(a) * R / kx, lat - Math.sin(a) * R / kz));
    const disc = new THREE.Mesh(new THREE.CircleGeometry(R, 40), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: st === "nd" ? .12 : .22, depthWrite: false }));
    disc.rotation.x = -Math.PI / 2; disc.position.y = top + .35; g.add(disc);
    const ringPts = Array.from({ length: 65 }, (_, i) => new THREE.Vector3(Math.cos(i / 64 * Math.PI * 2) * R, top + .4, Math.sin(i / 64 * Math.PI * 2) * R));
    const ring = new THREE.Line(new THREE.BufferGeometry().setFromPoints(ringPts), st === "nd" ? new THREE.LineDashedMaterial({ color, dashSize: 1.6, gapSize: 1.2 }) : new THREE.LineBasicMaterial({ color }));
    if (st === "nd") ring.computeLineDistances(); g.add(ring);
    let halo = null;
    if (st === "alert") { halo = new THREE.Mesh(new THREE.RingGeometry(R * .98, R * 1.04, 48), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: .6, depthWrite: false, side: THREE.DoubleSide })); halo.rotation.x = -Math.PI / 2; halo.position.y = top + .45; g.add(halo); }
    if (st !== "nd") {
      const n = Math.min(44, Math.round((s.total || 0) / 1.4)), body = new THREE.InstancedMesh(bodyGeo, new THREE.MeshLambertMaterial({ color: 0xffffff }), n), head = new THREE.InstancedMesh(headGeo, new THREE.MeshLambertMaterial({ color: 0xe6d6c4 }), n);
      const L = liftLine[s.lift], dir = L ? new THREE.Vector2(L[1].x - L[0].x, L[1].z - L[0].z).normalize() : null;
      for (let k = 0; k < n; k++) {
        let px, pz;
        if (dir && st === "alert") { const row = Math.floor(k / 4), lane = (k % 4) - 1.5; px = -dir.x * (row * 1.15 - R * .6) + -dir.y * lane * 1.1; pz = -dir.y * (row * 1.15 - R * .6) + dir.x * lane * 1.1; }
        else { const a = rnd() * Math.PI * 2, r = Math.sqrt(rnd()) * R * .8; px = Math.cos(a) * r; pz = Math.sin(a) * r; }
        const gy = yAt(lon + px / kx, lat - pz / kz);
        body.setMatrixAt(k, m4.compose(v3.set(px, gy, pz), q.identity(), sc.setScalar(1)));
        head.setMatrixAt(k, m4.compose(v3.set(px, gy, pz), q.identity(), sc.setScalar(1)));
        body.setColorAt(k, tc.set(COATS[k % COATS.length]));
      }
      body.castShadow = head.castShadow = true; g.add(body); g.add(head);
    }
    const wrap = document.createElement("div");
    wrap.style.pointerEvents = "none";              // only the pill takes clicks; its stem never covers another pill
    wrap.innerHTML = `<button type="button" class="pill"></button><div class="stem"></div>`; fillPill(wrap.querySelector(".pill"), s);
    const pillEl = wrap.querySelector(".pill");
    // the 3D controls capture the pointer on pointerdown, and the click then never reaches the pill: stop it here
    pillEl.addEventListener("pointerdown", e => e.stopPropagation());
    pillEl.addEventListener("click", () => select(s.id, true));
    const lab = new CSS2DObject(wrap); lab.position.set(0, top + 2 + (s.labelLift || 0), 0); lab.center.set(.5, 1); g.add(lab);
    zones[s.id] = { g, pill: wrap.querySelector(".pill"), halo, center: new THREE.Vector3(x, top, z) };
  });

  // camera and controls
  // the whole domain in view, with room above the far cameras (Varet, Grizzly) for their labels
  const target0 = new THREE.Vector3(toX(6.808), 60, toZ(45.5615));
  const offset0 = new THREE.Vector3(-470, 1020, -1010);
  camera.position.copy(target0).add(offset0);
  const controls = new OrbitControls(camera, labels.domElement);
  labels.domElement.style.pointerEvents = "auto";
  Object.assign(controls, { enableDamping: true, dampingFactor: .08, minDistance: 140, maxDistance: 1700, maxPolarAngle: 1.3, screenSpacePanning: false });
  controls.target.copy(target0);

  function resize() { const r = host.getBoundingClientRect(); renderer.setSize(r.width, r.height, false); labels.setSize(r.width, r.height); camera.aspect = r.width / r.height; camera.updateProjectionMatrix(); }
  new ResizeObserver(resize).observe(host); resize();

  let tween = null;
  function flyTo(target, dist) {
    const dirv = camera.position.clone().sub(controls.target).normalize();
    const toT = target.clone(), toP = target.clone().add(dirv.multiplyScalar(dist));
    if (reduced) { controls.target.copy(toT); camera.position.copy(toP); return; }
    tween = { t0: performance.now(), fromT: controls.target.clone(), fromP: camera.position.clone(), toT, toP };
  }
  function highlight(id) {
    Object.entries(zones).forEach(([k, z]) => { z.pill.classList.toggle("sel", k === id); });
    const s = SITES.find(x => x.id === id), L = s && s.lift && liftLine[s.lift];
    selTube.geometry.dispose();
    selTube.geometry = L ? new THREE.TubeGeometry(new THREE.LineCurve3(L[0], L[1]), 1, .45, 6) : new THREE.BufferGeometry();
  }
  document.getElementById("zin").addEventListener("click", () => flyTo(controls.target, camera.position.distanceTo(controls.target) * .72));
  document.getElementById("zout").addEventListener("click", () => flyTo(controls.target, Math.min(1700, camera.position.distanceTo(controls.target) * 1.35)));
  document.getElementById("home").addEventListener("click", () => { tween = null; const d = offset0.length(); flyTo(target0, d); });

  // two labels never cover each other: from the nearest to the farthest, one that would touch another gets a longer stem
  const STEM = 34, GAP = 4;
  function spreadLabels() {
    const all = Object.values(zones).map(z => { const b = z.pill.getBoundingClientRect(), stem = z.pill.nextElementSibling;
      return { stem, l: b.left, r: b.right, h: b.height, foot: b.bottom + stem.offsetHeight }; }).sort((a, b) => b.foot - a.foot);
    const placed = [];
    for (const a of all) {
      let low = a.foot - STEM;
      for (const b of placed.slice().sort((x, y) => y.low - x.low))
        if (a.l < b.r + GAP && a.r > b.l - GAP && low > b.low - b.h - GAP && low - a.h < b.low + GAP) low = b.low - b.h - GAP;
      placed.push({ ...a, low });
    }
    for (const a of placed) { const h = `${Math.round(a.foot - a.low)}px`; if (a.stem.style.height !== h) a.stem.style.height = h; }
  }

  const ease = t => 1 - Math.pow(1 - t, 3);
  let frame = 0;
  renderer.setAnimationLoop(now => {
    if (tween) {
      const k = Math.min(1, (now - tween.t0) / 900), e = ease(k);
      controls.target.lerpVectors(tween.fromT, tween.toT, e); camera.position.lerpVectors(tween.fromP, tween.toP, e);
      if (k >= 1) tween = null;
    }
    if (!reduced) Object.values(zones).forEach(z => { if (z.halo) { const p = (now % 3200) / 3200; z.halo.scale.setScalar(1 + p * .55); z.halo.material.opacity = .6 * (1 - p); } });
    controls.update(); renderer.render(scene, camera); labels.render(scene, camera);
    if (frame++ % 6 === 0) spreadLabels();
  });

  Object.assign(scene3, { ok: true, flyTo, highlight, zones, center: id => zones[id] && zones[id].center, controls });
}

/* ---------------- wiring ---------------- */
function select(id, fly) {
  const changed = id !== current;
  current = id; const s = SITES.find(x => x.id === id);
  if (!s) return;
  renderPanel(s, changed); renderDay(s);
  SITES.forEach(x => scene3.zones && scene3.zones[x.id] && fillPill(scene3.zones[x.id].pill, x));
  if (scene3.ok) { scene3.highlight(id); if (fly && scene3.center(id)) scene3.flyTo(scene3.center(id), 330); }
}
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { const s = SITES.find(x => x.id === current); if (s) renderDay(s); });
const asked = new URLSearchParams(location.search).get("cam");      // /?cam=live-vagere opens that camera

async function refresh() {
  try {
    const r = await fetch("/api/station");
    if (!r.ok) return;
    DATA = await r.json(); SITES = DATA.sites;
    renderKpis(); renderSteer();
    SITES.forEach(x => scene3.zones && scene3.zones[x.id] && fillPill(scene3.zones[x.id].pill, x));
    const s = SITES.find(x => x.id === current);
    if (s) { renderPanel(s, false); renderDay(s); }
  } catch (e) { /* the next tick retries */ }
}

try { buildScene(); } catch (e) { console.warn(e); document.getElementById("scene").classList.add("nogl"); }
renderKpis(); renderSteer();
if (asked && SITES.some(s => s.id === asked)) select(asked, true);
setInterval(refresh, 30000);
setInterval(async () => {       // a livecam's people change by the second
  const s = SITES.find(x => x.id === current);
  if (!s || s.kind !== "live") return;
  try { const r = await (await fetch(`/api/live/${s.key}`)).json(); Object.assign(s, { total: r.people, counts: r.classes || {}, moving: r.moving, passages: r.forward + r.backward, present: r.present, view: r.view, views: r.views, groups: r.groups }); renderPanel(s, false); if (scene3.zones?.[s.id]) fillPill(scene3.zones[s.id].pill, s); renderKpis(); } catch (e) { /* retry */ }
}, 2000);
