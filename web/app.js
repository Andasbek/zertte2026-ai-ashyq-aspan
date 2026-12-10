/* Ashyq Aspan — логика страницы. Данные: /api/config и /api/state. */
"use strict";

const $ = (id) => document.getElementById(id);
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const COLORS = { green: "#2e7d32", yellow: "#f9a825", red: "#c62828" };
const GAUGE_LEN = 2 * Math.PI * 52;

const state = {
  cfg: null,
  lang: localStorage.getItem("aa_lang") || null,
  point: null,
  mode: null,
  day: null,
  shift: "first",
  data: null,
  cache: new Map(),
  lastProba: 0,
};

/* ------------------------------------------------------------------ тексты */

const EXTRA = {
  kk: { how_to_read: "Бағдаршамды қалай оқу керек", speed: "Жауап уақыты", sec: "с", nothing: "Дерек жоқ",
        threshold: "Шекті мән" },
  ru: { how_to_read: "Как читать светофор", speed: "Время ответа", sec: "с", nothing: "Нет данных",
        threshold: "Порог" },
};

function ui(key) {
  const dict = state.cfg.ui[state.lang] || {};
  if (key in dict) return dict[key];
  return (EXTRA[state.lang] || EXTRA.ru)[key] ?? key;
}

function fmt(str, vars) {
  return String(str).replace(/\{(\w+)\}/g, (_, k) => (k in vars ? vars[k] : `{${k}}`));
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* мини-markdown для наших собственных строк: **жирный**, [ссылка](url), списки «- » */
function md(s) {
  let h = esc(s)
    .replace(/&lt;(\/?)b&gt;/g, "<$1b>")
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  const lines = h.split("\n");
  let out = "", inList = false;
  for (const line of lines) {
    if (/^\s*-\s+/.test(line)) {
      if (!inList) { out += "<ul>"; inList = true; }
      out += `<li>${line.replace(/^\s*-\s+/, "")}</li>`;
    } else {
      if (inList) { out += "</ul>"; inList = false; }
      out += line ? `${line}<br>` : "";
    }
  }
  if (inList) out += "</ul>";
  return out.replace(/<br>$/, "");
}

/* ------------------------------------------------------------------ элементы управления */

function segmented(el, items, value, onPick) {
  el.innerHTML = "";
  const thumb = document.createElement("span");
  thumb.className = "thumb";
  el.appendChild(thumb);
  for (const it of items) {
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("role", "radio");
    b.dataset.value = it.value;
    b.textContent = it.label;
    if (it.disabled) { b.classList.add("muted"); b.setAttribute("aria-disabled", "true"); }
    if (it.title) b.dataset.tip = it.title;
    b.setAttribute("aria-checked", String(it.value === value));
    b.addEventListener("click", () => {
      if (b.getAttribute("aria-checked") === "true") return;
      setSegValue(el, it.value);
      onPick(it.value);
    });
    el.appendChild(b);
  }
  requestAnimationFrame(() => moveThumb(el, false));
}

function setSegValue(el, value) {
  el.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.value === value)));
  moveThumb(el, true);
}

function moveThumb(el, animate) {
  const thumb = el.querySelector(".thumb");
  const active = el.querySelector('button[aria-checked="true"]');
  if (!thumb || !active) { if (thumb) thumb.style.width = "0"; return; }
  if (!animate) thumb.style.transition = "none";
  thumb.style.left = active.offsetLeft + "px";
  thumb.style.width = active.offsetWidth + "px";
  if (!animate) requestAnimationFrame(() => (thumb.style.transition = ""));
}

window.addEventListener("resize", () => document.querySelectorAll(".seg").forEach((el) => moveThumb(el, false)));

function animateNumber(el, to, { from = null, digits = 0, suffix = "", duration = 1000 } = {}) {
  if (to == null || Number.isNaN(to)) { el.textContent = "—"; return; }
  const start = from ?? (parseFloat(el.dataset.v) || 0);
  el.dataset.v = to;
  if (reduceMotion) { el.textContent = to.toFixed(digits) + suffix; return; }
  const t0 = performance.now();
  const step = (now) => {
    const k = Math.min(1, (now - t0) / duration);
    const e = 1 - Math.pow(1 - k, 3);
    el.textContent = (start + (to - start) * e).toFixed(digits) + suffix;
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

/* ------------------------------------------------------------------ подсказка */

const tip = $("tooltip");
function showTip(html, x, y) {
  tip.innerHTML = html;
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > window.innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > window.innerHeight - 8) top = y - r.height - 14;
  tip.style.left = Math.max(8, left) + "px";
  tip.style.top = Math.max(8, top) + "px";
}
function hideTip() { tip.hidden = true; }

/* ------------------------------------------------------------------ небо */

const sky = (() => {
  const canvas = $("sky");
  const ctx = canvas.getContext("2d");
  let particles = [], target = 0, density = 0, tint = [130, 154, 177], w = 0, h = 0;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = window.innerWidth; h = window.innerHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function spawn(initial) {
    return {
      x: initial ? Math.random() * w : -200,
      y: Math.random() * h * 0.9,
      r: 60 + Math.random() * 160,
      v: 0.15 + Math.random() * 0.45,
      a: 0.25 + Math.random() * 0.5,
      ph: Math.random() * Math.PI * 2,
    };
  }
  function frame(t) {
    density += (target - density) * 0.02;
    const want = Math.round(density * 70);
    while (particles.length < want) particles.push(spawn(particles.length < 5 || true));
    if (particles.length > want) particles.length = Math.max(want, 0);
    ctx.clearRect(0, 0, w, h);
    for (const p of particles) {
      p.x += reduceMotion ? 0 : p.v;
      if (p.x - p.r > w) Object.assign(p, spawn(false));
      const y = p.y + Math.sin(t / 4000 + p.ph) * 12;
      const g = ctx.createRadialGradient(p.x, y, 0, p.x, y, p.r);
      const alpha = p.a * 0.22 * Math.min(1, density + 0.1);
      g.addColorStop(0, `rgba(${tint[0]},${tint[1]},${tint[2]},${alpha})`);
      g.addColorStop(1, `rgba(${tint[0]},${tint[1]},${tint[2]},0)`);
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(p.x, y, p.r, 0, Math.PI * 2);
      ctx.fill();
    }
    if (!reduceMotion) requestAnimationFrame(frame);
  }
  window.addEventListener("resize", resize);
  resize();
  requestAnimationFrame(frame);
  return {
    set(color, proba) {
      target = color === "red" ? 0.55 + 0.45 * proba : color === "yellow" ? 0.3 + 0.3 * proba : 0.06;
      tint = color === "red" ? [120, 104, 98] : color === "yellow" ? [170, 150, 110] : [255, 255, 255];
      if (reduceMotion) requestAnimationFrame(frame);
    },
  };
})();

/* ------------------------------------------------------------------ загрузка */

const loader = $("loader");
let loaderTimer = null;
function loading(on) {
  clearTimeout(loaderTimer);
  if (on) loaderTimer = setTimeout(() => loader.classList.add("on"), 150);
  else loader.classList.remove("on");
}

async function fetchState() {
  const key = `${state.point}|${state.mode}|${state.lang}`;
  if (state.cache.has(key)) return state.cache.get(key);
  loading(true);
  try {
    const url = `/api/state?point=${encodeURIComponent(state.point)}&mode=${state.mode}&lang=${state.lang}`;
    const r = await fetch(url);
    const body = await r.json();
    if (!r.ok) throw new Error(body.error || body.detail || r.statusText);
    // онлайн кэшируем на 5 минут, срез — до перезагрузки страницы
    state.cache.set(key, body);
    if (state.mode === "online") setTimeout(() => state.cache.delete(key), 5 * 60 * 1000);
    return body;
  } finally {
    loading(false);
  }
}

async function refresh() {
  let data;
  try {
    data = await fetchState();
  } catch (err) {
    $("notices").innerHTML = `<div class="notice">${esc(err.message)}</div>`;
    return;
  }
  state.data = data;
  if (data.mode !== state.mode) {               // онлайн не ответил — сервер перешёл на срез
    state.mode = data.mode;
    setSegValue($("mode"), data.mode);
  }
  const available = data.options.filter((o) => o.available);
  if (!data.options.some((o) => o.date === state.day && o.available)) {
    state.day = available.length ? available[0].date : data.options[0]?.date;
  }
  renderStatic();
  renderAll();
}

/* ------------------------------------------------------------------ отрисовка */

function renderStatic() {
  document.documentElement.lang = state.lang;
  document.querySelectorAll("[data-t]").forEach((el) => (el.innerHTML = md(ui(el.dataset.t))));
  $("lead").innerHTML = md(ui("lead"));
  $("disclaimer").textContent = ui("disclaimer");
  $("footer").innerHTML = md(ui("footer"));
  $("chartCaption").textContent = ui("chart_caption");

  const sel = $("point");
  sel.innerHTML = state.cfg.points
    .map((p) => `<option value="${esc(p.id)}"${p.id === state.point ? " selected" : ""}>${esc(p.names[state.lang])}</option>`)
    .join("");

  $("mode").title = ui("mode_help");
  segmented($("mode"), ["online", "snapshot"].map((m) => ({ value: m, label: ui(`mode_${m}`) })),
    state.mode, (m) => { state.mode = m; refresh(); });
  segmented($("lang"), Object.keys(state.cfg.langs).map((l) => ({ value: l, label: l === "kk" ? "ҚАЗ" : "РУС" })),
    state.lang, (l) => { state.lang = l; localStorage.setItem("aa_lang", l); refresh(); });
}

function renderAll() {
  const d = state.data;
  $("info").innerHTML = md(d.info_line);
  $("notices").innerHTML = d.notices.map((n) => `<div class="notice ${n.level}">${md(n.text)}</div>`).join("");

  $("day").title = d.options.filter((o) => !o.available).map((o) => o.unavailable_text).join(" ");
  segmented($("day"), d.options.map((o) => ({ value: o.date, label: o.label, disabled: !o.available })),
    state.day, (v) => { state.day = v; renderForecast(true); });
  segmented($("shift"), Object.entries(ui("shift_labels")).map(([k, v]) => ({ value: k, label: v })),
    state.shift, (v) => { state.shift = v; renderForecast(true); });

  renderStats();
  renderForecast(false);
  renderChart();
  renderRecent();
  renderDistricts();
  renderModel();
}

function renderStats() {
  const d = state.data;
  const scale = 150;
  $("pmNowLabel").textContent = d.pm_now_label;
  $("pmNowTime").textContent = d.pm_now_time ? fmt(ui("pm_last_help"), { when: d.pm_now_time }) : "";
  animateNumber($("pmNow"), d.pm_now);
  animateNumber($("pm24"), d.pm_24h);
  animateNumber($("elapsed"), d.elapsed_s, { digits: 1, duration: 600 });
  document.querySelectorAll(".meter").forEach((m) => m.style.setProperty("--thr", `${(d.threshold / scale) * 100}%`));
  requestAnimationFrame(() => {
    $("pmNowBar").style.width = `${Math.min(100, ((d.pm_now || 0) / scale) * 100)}%`;
    $("pm24Bar").style.width = `${Math.min(100, ((d.pm_24h || 0) / scale) * 100)}%`;
  });
}

function renderForecast(animate) {
  const d = state.data;
  const opt = d.options.find((o) => o.date === state.day);
  const f = d.forecasts[`${state.day}|${state.shift}`];
  const unavailable = $("unavailable");
  const verdict = $("verdict");

  if (!f) {
    unavailable.hidden = false;
    unavailable.textContent = opt?.unavailable_text || ui("nothing");
    verdict.hidden = true;
    $("factors").innerHTML = "";
    document.body.className = "mood-none";
    sky.set("green", 0);
    return;
  }
  unavailable.hidden = true;
  verdict.hidden = false;
  document.body.className = `mood-${f.color}`;
  sky.set(f.color, f.probability);

  $("colorName").textContent = f.color_name;
  $("advice").textContent = f.advice;
  const [y, m, dd] = state.day.split("-");
  $("cardDate").textContent = fmt(ui("card_header"), { date: `${dd}.${m}.${y}`, shift: ui("shift_labels")[state.shift].toLowerCase() });
  $("issued").textContent = f.issued;

  const pct = Math.round(f.probability * 100);
  $("gaugeCaption").textContent = fmt(ui("card_proba"), { thr: d.threshold, p: "" }).replace(/<\/?b>/g, "").replace(/:\s*$/, "");
  const valueEl = $("gaugeValue");
  if (f.probability < 0.01 || f.probability > 0.99) {
    valueEl.dataset.v = pct;
    valueEl.textContent = f.probability < 0.01 ? "<1%" : ">99%";
  } else {
    animateNumber(valueEl, pct, { suffix: "%", duration: 900 });
  }
  $("gaugeArc").style.strokeDashoffset = String(GAUGE_LEN * (1 - Math.max(0.02, f.probability)));

  if (animate && !reduceMotion) {
    verdict.classList.remove("swap");
    void verdict.offsetWidth;
    verdict.classList.add("swap");
  }

  $("factors").innerHTML = f.factors
    .map((x) => `<li class="${x.up ? "up" : "down"}"><span class="arrow">${x.up ? "↑" : "↓"}</span><span>${esc(x.text)}</span></li>`)
    .join("");
}

/* ------------------------------------------------------------------ график PM2.5 */

function renderChart() {
  const d = state.data;
  const box = $("chart");
  const W = 920, H = 300, M = { l: 44, r: 16, t: 14, b: 30 };
  const parse = (s) => new Date(s + ":00").getTime();
  const meas = d.chart.measured.map(([t, v]) => [parse(t), v]);
  const cams = d.chart.cams.map(([t, v]) => [parse(t), v]);
  const all = meas.concat(cams);
  if (!all.length) { box.innerHTML = `<p class="caption">${esc(ui("nothing"))}</p>`; return; }

  const x0 = Math.min(...all.map((p) => p[0])), x1 = Math.max(...all.map((p) => p[0]));
  const yMax = Math.max(d.threshold * 1.6, ...all.map((p) => p[1])) * 1.08;
  const X = (t) => M.l + ((t - x0) / (x1 - x0 || 1)) * (W - M.l - M.r);
  const Y = (v) => H - M.b - (v / yMax) * (H - M.t - M.b);
  const path = (pts) => pts.map(([t, v], i) => `${i ? "L" : "M"}${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join("");

  const step = yMax > 200 ? 50 : yMax > 100 ? 25 : 10;
  let grid = "";
  for (let v = 0; v <= yMax; v += step) {
    grid += `<line x1="${M.l}" x2="${W - M.r}" y1="${Y(v)}" y2="${Y(v)}"/><text class="ytick" x="${M.l - 8}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`;
  }
  let xt = "";
  const day = 24 * 3600 * 1000;
  const first = new Date(x0); first.setHours(0, 0, 0, 0);
  for (let t = first.getTime() + day; t <= x1; t += day) {
    const dt = new Date(t);
    const label = `${String(dt.getDate()).padStart(2, "0")}.${String(dt.getMonth() + 1).padStart(2, "0")}`;
    xt += `<line x1="${X(t)}" x2="${X(t)}" y1="${M.t}" y2="${H - M.b}"/><text x="${X(t)}" y="${H - 8}" text-anchor="middle">${label}</text>`;
  }
  const nowT = parse(d.as_of);
  const area = meas.length ? `${path(meas)}L${X(meas.at(-1)[0])},${Y(0)}L${X(meas[0][0])},${Y(0)}Z` : "";

  box.classList.remove("drawn", "hover");
  box.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(ui("chart_header"))}">
      <defs><linearGradient id="areaGrad" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" stop-color="#1565c0" stop-opacity=".22"/><stop offset="1" stop-color="#1565c0" stop-opacity="0"/>
      </linearGradient></defs>
      <g class="grid axis">${grid}${xt}</g>
      <path class="area" d="${area}"/>
      <line class="thr" x1="${M.l}" x2="${W - M.r}" y1="${Y(d.threshold)}" y2="${Y(d.threshold)}"/>
      <text class="thr-label" x="${W - M.r}" y="${Y(d.threshold) - 6}" text-anchor="end">${d.threshold} мкг/м³</text>
      <line class="now" x1="${X(nowT)}" x2="${X(nowT)}" y1="${M.t}" y2="${H - M.b}"/>
      <path class="line cams draw" d="${path(cams)}"/>
      <path class="line measured draw" d="${path(meas)}"/>
      <line class="cross" x1="0" x2="0" y1="${M.t}" y2="${H - M.b}"/>
      <circle class="dot dot-m" r="5" fill="#1565c0"/>
      <circle class="dot dot-c" r="5" fill="#7aa7d9"/>
      <rect class="hit" x="${M.l}" y="${M.t}" width="${W - M.l - M.r}" height="${H - M.t - M.b}" fill="transparent"/>
    </svg>`;
  box.querySelectorAll(".draw").forEach((p) => p.style.setProperty("--len", p.getTotalLength() + 1));
  requestAnimationFrame(() => requestAnimationFrame(() => box.classList.add("drawn")));

  $("chartLegend").innerHTML =
    `<span><i class="sw" style="border-color:#1565c0"></i>${esc(d.chart.measured_label)}</span>` +
    `<span><i class="sw dash" style="border-color:#7aa7d9"></i>${esc(ui("series_cams"))}</span>` +
    `<span><i class="sw dash" style="border-color:${COLORS.red}"></i>${esc(ui("threshold"))}: ${d.threshold} мкг/м³</span>`;

  // перекрестие с подсказкой
  const svg = box.querySelector("svg");
  const hit = box.querySelector(".hit");
  const nearest = (pts, t) => pts.reduce((best, p) => (Math.abs(p[0] - t) < Math.abs(best[0] - t) ? p : best), pts[0]);
  hit.addEventListener("mousemove", (ev) => {
    const pt = svg.createSVGPoint();
    pt.x = ev.clientX; pt.y = ev.clientY;
    const loc = pt.matrixTransform(svg.getScreenCTM().inverse());
    const t = x0 + ((loc.x - M.l) / (W - M.l - M.r)) * (x1 - x0);
    const m = meas.length ? nearest(meas, t) : null;
    const c = cams.length ? nearest(cams, t) : null;
    const anchor = m && Math.abs(m[0] - t) < 2 * 3600e3 ? m[0] : c ? c[0] : t;
    box.classList.add("hover");
    box.querySelector(".cross").setAttribute("x1", X(anchor));
    box.querySelector(".cross").setAttribute("x2", X(anchor));
    const dm = box.querySelector(".dot-m"), dc = box.querySelector(".dot-c");
    const mOk = m && Math.abs(m[0] - anchor) < 1800e3, cOk = c && Math.abs(c[0] - anchor) < 1800e3;
    dm.style.display = mOk ? "" : "none";
    dc.style.display = cOk ? "" : "none";
    if (mOk) { dm.setAttribute("cx", X(m[0])); dm.setAttribute("cy", Y(m[1])); }
    if (cOk) { dc.setAttribute("cx", X(c[0])); dc.setAttribute("cy", Y(c[1])); }
    const dt = new Date(anchor);
    const when = `${String(dt.getDate()).padStart(2, "0")}.${String(dt.getMonth() + 1).padStart(2, "0")} ${String(dt.getHours()).padStart(2, "0")}:00`;
    showTip(`<b>${when}</b><br>` +
      (mOk ? `${esc(d.chart.measured_label)}: <b>${m[1].toFixed(0)}</b><br>` : "") +
      (cOk ? `${esc(ui("series_cams"))}: <b>${c[1].toFixed(0)}</b>` : ""), ev.clientX, ev.clientY);
  });
  hit.addEventListener("mouseleave", () => { box.classList.remove("hover"); hideTip(); });
}

/* ------------------------------------------------------------------ последние 30 дней */

function renderRecent() {
  const r = state.data.recent;
  const sec = $("recentSection");
  if (!r) { sec.hidden = true; return; }
  sec.hidden = false;
  const s = r.summary;
  $("recentHeader").textContent = fmt(ui("recent_header"), { days: r.days });

  const counter = (cls, a, b, label, help) =>
    `<div class="counter ${cls}" title="${esc(help)}"><b><span data-count="${a}">0</span> <small>/ ${b}</small></b><span>${esc(label)}</span></div>`;
  $("counters").innerHTML =
    counter("good", s.caught + s.warned, s.dirty, ui("recent_m_caught"), ui("recent_m_caught_help")) +
    counter(s.missed ? "bad" : "good", s.missed, s.dirty, ui("recent_m_missed"), ui("recent_m_missed_help")) +
    counter(s.false_alarm ? "bad" : "good", s.false_alarm, s.clean, ui("recent_m_false"), ui("recent_m_false_help"));
  $("counters").querySelectorAll("[data-count]").forEach((el) => animateNumber(el, +el.dataset.count, { from: 0, duration: 1200 }));

  // полоса: колонки — дни, строки — смены
  const days = [...new Set(r.cells.map((c) => c.date))];
  const byKey = new Map(r.cells.map((c) => [`${c.date}|${c.shift}`, c]));
  const shiftShort = { first: ui("recent_shift_first"), second: ui("recent_shift_second") };
  const colorNames = Object.fromEntries(Object.entries(ui("colors")).map(([k, v]) => [k, v[0].split(" ").slice(1).join(" ")]));
  let html = `<span class="rowlabel">${esc(shiftShort.first)}</span><span class="rowlabel">${esc(shiftShort.second)}</span><span></span>`;
  days.forEach((date, i) => {
    for (const sh of ["first", "second"]) {
      const c = byKey.get(`${date}|${sh}`);
      if (!c) { html += "<span></span>"; continue; }
      const cls = `cell c-${c.color}${c.exceeded === 1 ? " dirty" : ""}${c.exceeded == null ? " nodata" : ""}`;
      html += `<span class="${cls}" style="animation-delay:${(i * 0.025).toFixed(3)}s" data-key="${date}|${sh}"></span>`;
    }
    const lbl = i % 5 === 0 || i === days.length - 1 ? byKey.get(`${date}|first`)?.day ?? "" : "";
    html += `<span class="daylabel">${lbl}</span>`;
  });
  const strip = $("strip");
  strip.innerHTML = html;
  strip.querySelectorAll(".cell").forEach((el) => {
    const c = byKey.get(el.dataset.key);
    el.addEventListener("mousemove", (ev) => showTip(
      `<b>${c.day} · ${esc(shiftShort[c.shift])}</b><br>${esc(ui("col_forecast"))}: <b>${esc(colorNames[c.color])}</b> (${esc(c.proba_text)})<br>` +
      `${esc(ui("col_fact"))}: <b>${c.pm25 == null ? "—" : c.pm25.toFixed(0)}</b><br>${esc(c.outcome_text)}`, ev.clientX, ev.clientY));
    el.addEventListener("mouseleave", hideTip);
  });

  $("recentLegend").innerHTML =
    `<span>${esc(ui("recent_legend_forecast"))}:</span>` +
    ["green", "yellow", "red"].map((k) => `<span><i class="box c-${k}"></i>${esc(colorNames[k])}</span>`).join("") +
    `<span style="margin-left:8px">${esc(ui("recent_legend_fact"))}:</span><span><i class="dotk"></i>${esc(ui("recent_fact_dirty"))}</span>`;
  $("recentCaption").textContent = fmt(ui("recent_caption"), { thr: state.data.threshold, when: r.as_of || "—" });

  $("recentTable").innerHTML =
    `<thead><tr><th>${esc(ui("col_date"))}</th><th>${esc(ui("shift"))}</th><th>${esc(ui("col_forecast"))}</th>` +
    `<th class="num">${esc(ui("col_probability"))}</th><th class="num">${esc(ui("col_fact"))}</th><th>${esc(ui("col_outcome"))}</th></tr></thead><tbody>` +
    r.cells.slice().reverse().map((c) =>
      `<tr><td>${c.day}</td><td>${esc(shiftShort[c.shift])}</td><td><i class="box c-${c.color}" style="display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px"></i>${esc(colorNames[c.color])}</td>` +
      `<td class="num">${esc(c.proba_text)}</td><td class="num">${c.pm25 == null ? "—" : c.pm25.toFixed(0)}</td><td>${esc(c.outcome_text)}</td></tr>`).join("") +
    "</tbody>";
}

/* ------------------------------------------------------------------ районы */

function renderDistricts() {
  const d = state.data;
  const box = $("districts");
  $("districtsCaption").innerHTML = d.districts_note ? md(d.districts_note)
    : md(fmt(ui("districts_caption"), { table: "2024" }));
  if (!d.districts.length) { box.innerHTML = ""; return; }
  const max = Math.max(d.threshold * 2, ...d.districts.map((x) => x.pm25 || 0));
  box.innerHTML = d.districts.map((x) => {
    const color = x.pm25 > d.threshold * 2 ? COLORS.red : x.pm25 > d.threshold ? COLORS.yellow : COLORS.green;
    return `<div class="district"><span>${esc(x.name)}</span>
      <div class="bar"><span data-w="${((x.pm25 || 0) / max) * 100}" style="background:${color}"></span><i style="left:${(d.threshold / max) * 100}%"></i></div>
      <span class="val">${x.pm25 == null ? "—" : x.pm25.toFixed(0)} <small>AQI ${x.aqi ?? "—"} · ${esc(x.time)}${x.stale ? esc(ui("stale_mark")) : ""}</small></span></div>`;
  }).join("");
  requestAnimationFrame(() => requestAnimationFrame(() =>
    box.querySelectorAll(".bar span").forEach((s) => (s.style.width = s.dataset.w + "%"))));
}

/* ------------------------------------------------------------------ о модели */

function metricsTable(rows) {
  if (!rows?.length) return "";
  const c = ui("cols");
  const best = Math.max(...rows.filter((r) => r.period === rows[0].period).map((r) => r.pr_auc ?? 0));
  const n = (v, k = 2) => (v == null ? "—" : v.toFixed(k));
  return `<div class="table-wrap"><table><thead><tr><th>${esc(c.method)}</th><th>${esc(c.period)}</th>` +
    `<th class="num">${esc(c.recall)}</th><th class="num">${esc(c.precision)}</th><th class="num">F1</th>` +
    `<th class="num">PR-AUC</th><th class="num">Brier</th></tr></thead><tbody>` +
    rows.map((r) => `<tr class="${r.pr_auc === best ? "best" : ""}"><td>${esc(r.method)}</td><td>${esc(r.period)}</td>` +
      `<td class="num">${n(r.recall)}</td><td class="num">${n(r.precision)}</td><td class="num">${n(r.f1)}</td>` +
      `<td class="num">${n(r.pr_auc)}</td><td class="num">${n(r.brier, 3)}</td></tr>`).join("") +
    "</tbody></table></div>";
}

function renderModel() {
  const m = state.data.model;
  let html = `<p>${md(ui("about_text"))}</p>`;
  if (m.periods) html += `<p>${md(m.periods)}</p>`;
  html += metricsTable(m.evaluation) + `<p class="caption">${md(ui("metrics_caption"))}</p>`;
  if (m.transfer_text) html += `<p>${md(m.transfer_text)}</p>` + metricsTable(m.transfer);
  if (m.check?.length) html += `<p>${md(ui("check_text"))}</p>` + metricsTable(m.check);
  if (m.figures?.length) html += `<div class="figures">${m.figures.map((f) => `<img src="${esc(f)}" alt="" loading="lazy">`).join("")}</div>`;
  html += `<div>${md(ui("limits"))}</div>`;
  $("model").innerHTML = html;
}

/* ------------------------------------------------------------------ появление при прокрутке */

function setupReveal() {
  const els = document.querySelectorAll(".reveal");
  if (reduceMotion || !("IntersectionObserver" in window)) { els.forEach((e) => e.classList.add("in")); return; }
  const io = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
  }, { threshold: 0.08 });
  els.forEach((e, i) => { e.style.transitionDelay = `${Math.min(i, 3) * 0.08}s`; io.observe(e); });
}

/* ------------------------------------------------------------------ старт */

async function init() {
  loading(true);
  try {
    const r = await fetch("/api/config");
    state.cfg = await r.json();
  } finally {
    loading(false);
  }
  const params = new URLSearchParams(location.search);
  state.lang = params.get("lang") || state.lang || state.cfg.default_lang;
  if (!state.cfg.langs[state.lang]) state.lang = state.cfg.default_lang;
  state.point = params.get("point") || state.cfg.default_point;
  state.mode = params.get("mode") || state.cfg.default_mode;
  $("point").addEventListener("change", (e) => { state.point = e.target.value; refresh(); });
  renderStatic();
  setupReveal();
  await refresh();
}

init();
