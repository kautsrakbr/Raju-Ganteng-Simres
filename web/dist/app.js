const ADS = [
  { brand: "Naga Emas", icon: "🐉", copy: "Naga besar, hadiahnya cuma dongeng.", accent: "#ffe16b", dark: "#85231f" },
  { brand: "Juragan 99", icon: "👑", copy: "Sultan angka fiktif sejak tadi pagi.", accent: "#c69bff", dark: "#642c85" },
  { brand: "Bebek Sultan", icon: "🦆", copy: "Kwek kwek, bonusnya cuma efek suara.", accent: "#b5ff76", dark: "#387840" },
  { brand: "Bakso Meteor", icon: "☄️", copy: "Bakso dari langit, kuahnya imajinasi.", accent: "#ff9a63", dark: "#a84425" },
  { brand: "Kucing Kosmik", icon: "🐈", copy: "Mengeong dari galaksi tanpa kasir.", accent: "#72edff", dark: "#267b94" },
  { brand: "Pelangi Pak RT", icon: "🌈", copy: "Disetujui oleh RT di alam fantasi.", accent: "#ff83df", dark: "#91387d" },
  { brand: "Mie Kilat 88", icon: "🍜", copy: "Mienya ngebut, promonya ngaco.", accent: "#fff07e", dark: "#9a5a28" },
  { brand: "Sandal Sakti", icon: "🩴", copy: "Sandal hilang sebelah, bonus dua-duanya.", accent: "#91c9ff", dark: "#355aa5" },
];

const dashboard = { data: null, preset: "5x5", field: "pressure", index: 0, playTimer: null };
const formatNumber = (value, digits = 1) => new Intl.NumberFormat("id-ID", { maximumFractionDigits: digits }).format(value);
const $ = (selector) => document.querySelector(selector);
let adSequence = 1;
let popupSequence = 0;
let toastTimer = null;
let peaceTimer = null;
let peaceActive = false;
const graceTimers = new Set();
const repeatTimers = new Set();
const visibilityHandlers = new Set();

function beginPeace() {
  peaceActive = true;
  document.body.classList.add("ad-peace");
  graceTimers.forEach((timer) => window.clearTimeout(timer));
  repeatTimers.forEach((timer) => window.clearTimeout(timer));
  visibilityHandlers.forEach((handler) => document.removeEventListener("visibilitychange", handler));
  graceTimers.clear();
  repeatTimers.clear();
  visibilityHandlers.clear();
  $("#popup-layer").replaceChildren();
  window.clearTimeout(toastTimer);
  $("#ad-toast").hidden = true;
  window.clearTimeout(peaceTimer);
  peaceTimer = window.setTimeout(() => {
    peaceActive = false;
    document.body.classList.remove("ad-peace");
    spawnPopup();
  }, 10000);
}

function adByName(name) {
  return ADS.find((ad) => ad.brand === name) || ADS[adSequence % ADS.length];
}

function chooseNextAd() {
  const ad = ADS[adSequence % ADS.length];
  adSequence += 1;
  return ad;
}

function placePopup(popup) {
  const margin = 12;
  const maxX = Math.max(margin, window.innerWidth - popup.offsetWidth - margin);
  const maxY = Math.max(margin, window.innerHeight - popup.offsetHeight - margin);
  popup.style.left = `${margin + Math.random() * (maxX - margin)}px`;
  popup.style.top = `${margin + Math.random() * (maxY - margin)}px`;
}

function spawnPopup(adName) {
  if (peaceActive) return null;
  const ad = typeof adName === "string" ? adByName(adName) : adName || chooseNextAd();
  const popup = $("#popup-template").content.firstElementChild.cloneNode(true);
  popup.style.setProperty("--ad-accent", ad.accent);
  popup.style.setProperty("--ad-dark", ad.dark);
  popup.querySelector(".popup-icon").textContent = ad.icon;
  popup.querySelector(".popup-title").textContent = ad.brand.toUpperCase();
  popup.querySelector(".popup-desc").textContent = ad.copy;
  popup.setAttribute("aria-label", `Iklan dummy ${ad.brand}`);
  popup.style.zIndex = String(100 + ++popupSequence);
  $("#popup-layer").append(popup);
  placePopup(popup);

  let graceExpired = false;
  const graceTimer = window.setTimeout(() => {
    graceTimers.delete(graceTimer);
    graceExpired = true;
    const repeatTimer = window.setTimeout(() => {
      repeatTimers.delete(repeatTimer);
      const nextAd = chooseNextAd();
      if (document.hidden) {
        const whenVisible = () => {
          if (!document.hidden) {
            document.removeEventListener("visibilitychange", whenVisible);
            visibilityHandlers.delete(whenVisible);
            spawnPopup(nextAd);
          }
        };
        visibilityHandlers.add(whenVisible);
        document.addEventListener("visibilitychange", whenVisible);
      } else {
        spawnPopup(nextAd);
      }
    }, 5000);
    repeatTimers.add(repeatTimer);
  }, 5000);
  graceTimers.add(graceTimer);

  const closeButton = popup.querySelector(".popup-close");
  let dodges = 0;
  const randomBetween = (min, max) => min + Math.random() * Math.max(0, max - min);
  closeButton.addEventListener("pointerenter", () => {
    if (dodges >= 3) return;
    dodges += 1;
    const maxRight = Math.max(180, popup.clientWidth - closeButton.offsetWidth - 16);
    const left = dodges === 2 ? randomBetween(maxRight - 55, maxRight) : randomBetween(18, 100);
    closeButton.style.left = `${Math.round(left)}px`;
    closeButton.style.top = `${Math.round(randomBetween(10, 78))}px`;
  });
  closeButton.addEventListener("click", (event) => {
    if (event.detail > 0 && dodges < 3) return;
    if (!graceExpired) {
      beginPeace();
      return;
    }
    popup.remove();
  });
  return popup;
}

function showToast() {
  if (document.hidden || peaceActive) return;
  const ad = chooseNextAd();
  $("#toast-brand").textContent = ad.brand.toUpperCase();
  $("#ad-toast").hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => { $("#ad-toast").hidden = true; }, 4000);
}

document.querySelectorAll(".ad-trigger").forEach((button) => {
  button.addEventListener("click", () => spawnPopup(button.closest("[data-ad]")?.dataset.ad));
});
$("#toast-close").addEventListener("click", () => { $("#ad-toast").hidden = true; });
window.addEventListener("resize", () => {
  document.querySelectorAll("#popup-layer .popup").forEach((popup) => {
    const left = Math.min(parseFloat(popup.style.left) || 12, Math.max(12, window.innerWidth - popup.offsetWidth - 12));
    const top = Math.min(parseFloat(popup.style.top) || 12, Math.max(12, window.innerHeight - popup.offsetHeight - 12));
    popup.style.left = `${left}px`;
    popup.style.top = `${top}px`;
  });
  renderDashboard();
});
window.setTimeout(() => spawnPopup(ADS[0]), 850);
window.setInterval(showToast, 14000);

function currentCase() { return dashboard.data?.presets[dashboard.preset]; }
function currentState() { return currentCase()?.states[dashboard.index]; }
function currentValues() {
  const state = currentState();
  if (!state) return [];
  if (dashboard.field === "pressure") return state.pressure;
  if (dashboard.field === "water") return state.sw;
  if (dashboard.field === "gas") return state.sg;
  return state.sw.map((sw, index) => 1 - sw - state.sg[index]);
}

function fieldDetails() {
  return {
    pressure: ["Tekanan", "psia", 1],
    oil: ["Saturasi minyak", "", 3],
    water: ["Saturasi air", "", 3],
    gas: ["Saturasi gas", "", 3],
  }[dashboard.field];
}

function canvasContext(canvas) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.round(width * ratio));
  canvas.height = Math.max(1, Math.round(height * ratio));
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { ctx, width, height };
}

function gridGeometry(width, height, nx, ny) {
  const size = Math.max(1, Math.min(width - 24, height - 24));
  return { x: (width - size) / 2, y: (height - size) / 2, cellW: size / nx, cellH: size / ny, size };
}

function drawGrid() {
  const caseData = currentCase();
  if (!caseData) return;
  const canvas = $("#grid-canvas");
  const { ctx, width, height } = canvasContext(canvas);
  const values = currentValues();
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const g = gridGeometry(width, height, caseData.nx, caseData.ny);
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#0b1026";
  ctx.fillRect(0, 0, width, height);
  values.forEach((value, index) => {
    const t = (value - lo) / (hi - lo || 1);
    const i = index % caseData.nx;
    const j = Math.floor(index / caseData.nx);
    ctx.fillStyle = `hsl(${315 - 165 * t} 92% ${43 + 12 * t}%)`;
    ctx.fillRect(g.x + i * g.cellW, g.y + j * g.cellH, g.cellW + .4, g.cellH + .4);
    if (caseData.nx <= 25) {
      ctx.strokeStyle = "#07132a66";
      ctx.lineWidth = 1;
      ctx.strokeRect(g.x + i * g.cellW, g.y + j * g.cellH, g.cellW, g.cellH);
    }
  });
  caseData.wells.forEach((well) => {
    const x = g.x + (well.i - .5) * g.cellW;
    const y = g.y + (well.j - .5) * g.cellH;
    const radius = Math.max(5, Math.min(10, g.cellW * .28));
    ctx.beginPath(); ctx.arc(x, y, radius + 4, 0, Math.PI * 2);
    ctx.fillStyle = well.type === "injector" ? "#5debff66" : "#ffe86a66"; ctx.fill();
    ctx.beginPath(); ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fillStyle = well.type === "injector" ? "#5debff" : "#ffe86a";
    ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2; ctx.fill(); ctx.stroke();
  });
  $("#legend-min").textContent = `${formatNumber(lo, fieldDetails()[2])} ${fieldDetails()[1]}`;
  $("#legend-max").textContent = `${formatNumber(hi, fieldDetails()[2])} ${fieldDetails()[1]}`;
}

function drawChart() {
  const caseData = currentCase();
  if (!caseData) return;
  const canvas = $("#chart-canvas");
  const { ctx, width, height } = canvasContext(canvas);
  const producer = caseData.wells.find((well) => well.type !== "injector") || caseData.wells[0];
  const wellIndex = (producer.j - 1) * caseData.nx + producer.i - 1;
  const points = [{ day: 0, well_pressure: caseData.states[0].pressure[wellIndex] }, ...caseData.steps];
  const margin = { left: 47, right: 14, top: 20, bottom: 31 };
  const x0 = margin.left, y0 = margin.top, plotW = width - margin.left - margin.right, plotH = height - margin.top - margin.bottom;
  const minP = Math.min(...points.map((p) => p.well_pressure));
  const maxP = Math.max(...points.map((p) => p.well_pressure));
  const padP = Math.max(25, (maxP - minP) * .15);
  const low = minP - padP, high = maxP + padP;
  const maxDay = points[points.length - 1].day || 30;
  const sx = (day) => x0 + day / maxDay * plotW;
  const sy = (p) => y0 + (high - p) / (high - low) * plotH;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#0b1127"; ctx.fillRect(0, 0, width, height);
  ctx.font = "11px Segoe UI, Arial, sans-serif";
  ctx.textAlign = "right"; ctx.textBaseline = "middle";
  for (let n = 0; n <= 4; n++) {
    const p = low + (high - low) * n / 4;
    const y = sy(p);
    ctx.strokeStyle = "#3c4b6c"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x0 + plotW, y); ctx.stroke();
    ctx.fillStyle = "#aab9d5"; ctx.fillText(formatNumber(p, 0), x0 - 7, y);
  }
  ctx.textAlign = "center"; ctx.textBaseline = "top";
  for (let n = 0; n <= 3; n++) {
    const day = maxDay * n / 3;
    const x = sx(day);
    ctx.fillStyle = "#aab9d5"; ctx.fillText(formatNumber(day, 0), x, y0 + plotH + 8);
  }
  const gradient = ctx.createLinearGradient(x0, 0, x0 + plotW, 0);
  gradient.addColorStop(0, "#ff55d4"); gradient.addColorStop(.5, "#ffe86a"); gradient.addColorStop(1, "#5debff");
  ctx.strokeStyle = gradient; ctx.lineWidth = 3; ctx.lineJoin = "round";
  ctx.beginPath(); points.forEach((point, index) => index ? ctx.lineTo(sx(point.day), sy(point.well_pressure)) : ctx.moveTo(sx(point.day), sy(point.well_pressure))); ctx.stroke();
  const current = points[Math.min(dashboard.index, points.length - 1)];
  ctx.setLineDash([5, 4]); ctx.strokeStyle = "#fff5a6aa"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(sx(current.day), y0); ctx.lineTo(sx(current.day), y0 + plotH); ctx.stroke(); ctx.setLineDash([]);
  ctx.beginPath(); ctx.arc(sx(current.day), sy(current.well_pressure), 6, 0, Math.PI * 2); ctx.fillStyle = "#ffe86a"; ctx.fill(); ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke();
}

function renderDashboard() {
  const caseData = currentCase();
  const state = currentState();
  if (!caseData || !state) return;
  const producer = caseData.wells.find((well) => well.type !== "injector") || caseData.wells[0];
  const wellIndex = (producer.j - 1) * caseData.nx + producer.i - 1;
  const step = dashboard.index ? caseData.steps[dashboard.index - 1] : null;
  $("#metric-pressure").textContent = formatNumber(step?.well_pressure ?? state.pressure[wellIndex], 1);
  $("#metric-oil").textContent = formatNumber(step?.cum_oil ?? 0, 1);
  $("#metric-grid").textContent = `${caseData.nx} × ${caseData.ny}`;
  $("#metric-mbe").textContent = Number(caseData.mass_balance_oil).toExponential(1);
  $("#day-label").textContent = `Hari ${formatNumber(state.day, 2)}`;
  $("#time-slider").max = String(caseData.states.length - 1);
  $("#time-slider").value = String(dashboard.index);
  $("#case-description").textContent = caseData.description;
  $("#step-count").textContent = `${caseData.steps.length} langkah diterima`;
  $("#method-name").textContent = caseData.method.replaceAll("_", " ");
  drawGrid(); drawChart();
}

function stopPlayback() {
  window.clearInterval(dashboard.playTimer);
  dashboard.playTimer = null;
  $("#play-button").textContent = "▶ Putar Simulasi";
}

$("#preset-select").addEventListener("change", (event) => {
  stopPlayback();
  dashboard.preset = event.target.value;
  dashboard.index = currentCase().states.length - 1;
  renderDashboard();
});
$("#time-slider").addEventListener("input", (event) => {
  stopPlayback(); dashboard.index = Number(event.target.value); renderDashboard();
});
$("#play-button").addEventListener("click", () => {
  const caseData = currentCase();
  if (!caseData) return;
  if (dashboard.playTimer) { stopPlayback(); return; }
  if (dashboard.index >= caseData.states.length - 1) dashboard.index = 0;
  renderDashboard();
  $("#play-button").textContent = "Ⅱ Jeda Simulasi";
  dashboard.playTimer = window.setInterval(() => {
    dashboard.index += 1;
    renderDashboard();
    if (dashboard.index >= caseData.states.length - 1) stopPlayback();
  }, 650);
});
document.querySelectorAll("[data-field]").forEach((button) => {
  button.addEventListener("click", () => {
    dashboard.field = button.dataset.field;
    document.querySelectorAll("[data-field]").forEach((item) => item.classList.toggle("active", item === button));
    drawGrid();
  });
});
$("#grid-canvas").addEventListener("mousemove", (event) => {
  const caseData = currentCase();
  if (!caseData) return;
  const canvas = event.currentTarget;
  const rect = canvas.getBoundingClientRect();
  const g = gridGeometry(canvas.clientWidth, canvas.clientHeight, caseData.nx, caseData.ny);
  const x = event.clientX - rect.left, y = event.clientY - rect.top;
  const i = Math.floor((x - g.x) / g.cellW), j = Math.floor((y - g.y) / g.cellH);
  const tip = $("#cell-tooltip");
  if (i < 0 || j < 0 || i >= caseData.nx || j >= caseData.ny) { tip.hidden = true; return; }
  const value = currentValues()[j * caseData.nx + i];
  const [label, unit, digits] = fieldDetails();
  tip.textContent = `Blok (${i + 1}, ${j + 1}) · ${label}: ${formatNumber(value, digits)} ${unit}`;
  tip.style.left = `${Math.min(x + 13, canvas.clientWidth - tip.offsetWidth - 7)}px`;
  tip.style.top = `${Math.min(y + 13, canvas.clientHeight - tip.offsetHeight - 7)}px`;
  tip.hidden = false;
});
$("#grid-canvas").addEventListener("mouseleave", () => { $("#cell-tooltip").hidden = true; });

fetch("simdata.json")
  .then((response) => { if (!response.ok) throw new Error(`HTTP ${response.status}`); return response.json(); })
  .then((data) => {
    dashboard.data = data;
    dashboard.index = currentCase().states.length - 1;
    renderDashboard();
  })
  .catch((error) => {
    $("#case-description").textContent = `Data simulasi tidak dapat dimuat: ${error.message}`;
    $("#play-button").disabled = true;
  });
