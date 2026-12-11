"use strict";

const byId = (id) => document.getElementById(id);
const trials = new Map(window.ORANGE_TRIALS.map((trial) => [trial.id, trial]));
const selector = byId("trial");
const cursor = byId("cursor");
const play = byId("play");
const gasPlot = byId("gas-plot");
const humidityPlot = byId("humidity-plot");
const charts = [[gasPlot, 1, 1000, "#bd4718"], [humidityPlot, 2, 1, "#316a60"]];
const historyNotes = {
  orange_002: "The sample was placed at about 120 s. Manual timing is approximate.",
  orange_003: "The source retains about 23 s of data before exposure. The time axis starts at the first retained reading.",
  orange_006: "The air conditioner was switched off at the start of the trial.",
  orange_008: "This trial showed a larger change in humidity.",
  orange_009: "One leftover reading from before a restart was removed during data cleaning.",
  orange_010: "One leftover reading from before a restart was removed during data cleaning. The trial notes record the effects of how long the orange peel was in place and how it was moved.",
};
const labels = { orange_peel: "Orange peel", dry_sham: "Dry blank", humidity_only: "Humidity control" };
let trial;
let frame;

function makeOption(value, label) {
  const option = document.createElement("option");
  option.value = value;
  option.textContent = label;
  selector.append(option);
}

function format(value, unit) {
  return Number.isFinite(value) ? `${value.toFixed(1)} ${unit}` : "—";
}

function selectTrial(key) {
  pause();
  trial = trials.get(key);
  selector.value = key;
  cursor.max = trial.samples.length - 1;
  cursor.value = 0;
  byId("source").textContent = trial.imported ? "Local import" : "Recorded trial";
  byId("plot-title").textContent = trial.imported ? `${trial.label ?? "Serial"} trial` : "Orange-peel trial";
  byId("drop").textContent = format(trial.gasDrop, "%");
  byId("peak-humidity").textContent = format(trial.peakHumidity, "pp");
  byId("min-humidity").textContent = format(trial.humidityAtMinimum, "pp");
  byId("trial-note").textContent = trial.note ?? historyNotes[trial.id] ?? "Humidity changes are reported in percentage points of relative humidity.";
  document.querySelectorAll(".trials button").forEach((entry) => {
    entry.setAttribute("aria-pressed", String(entry.dataset.trial === key));
  });
  render();
}

function phaseAt(clock) {
  if (!trial.exposure) return "";
  if (clock >= trial.exposure[1]) return "Recovery";
  if (clock >= trial.exposure[0]) return "Exposure";
  if (trial.baseline && clock >= trial.baseline[0] && clock < trial.baseline[1]) return "Baseline";
  return "Pre-exposure";
}

function chartBounds(width, height) {
  return { left: 41, right: width - 20, top: 8, bottom: height - 26 };
}

function drawChart(canvas, column, scale, color, index) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (width === 0 || height === 0) return;
  const pixelRatio = window.devicePixelRatio || 1;
  const pixelsWide = Math.round(width * pixelRatio);
  const pixelsHigh = Math.round(height * pixelRatio);
  if (canvas.width !== pixelsWide || canvas.height !== pixelsHigh) {
    canvas.width = pixelsWide;
    canvas.height = pixelsHigh;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const { left, right, top, bottom } = chartBounds(width, height);
  const first = trial.samples[0][0];
  const last = trial.samples.at(-1)[0];
  const x = (time) => left + (time - first) / (last - first) * (right - left);
  let min = Infinity;
  let max = -Infinity;
  for (const point of trial.samples) {
    min = Math.min(min, point[column] / scale);
    max = Math.max(max, point[column] / scale);
  }
  const pad = Math.max((max - min) * 0.055, 0.1);
  const y = (value) => bottom - (value - min + pad) / (max - min + 2 * pad) * (bottom - top);

  for (const [range, shade] of [[trial.baseline, "#dbe6d4"], [trial.exposure, "#f5ddcc"]]) {
    if (!range) continue;
    const start = Math.max(left, x(range[0]));
    const end = Math.min(right, x(range[1]));
    if (end > start) {
      ctx.fillStyle = shade;
      ctx.fillRect(start, top, end - start, bottom - top);
    }
  }

  ctx.font = "11px Consolas, monospace";
  ctx.textBaseline = "middle";
  const grid = (x1, y1, x2, y2) => {
    ctx.strokeStyle = "#7f7d6a33";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  };
  for (let tick = 0; tick <= 3; tick++) {
    const pos = bottom + tick / 3 * (top - bottom);
    grid(left, pos, right, pos);
    ctx.fillStyle = "#575c4e";
    ctx.textAlign = "right";
    const value = min - pad + tick / 3 * (max - min + 2 * pad);
    ctx.fillText(value.toFixed(column === 1 && max - min > 10 ? 0 : 1), left - 7, pos);
  }
  const ticks = width < 360 ? 3 : 5;
  for (let tick = 0; tick <= ticks; tick++) {
    const clock = first + tick / ticks * (last - first);
    const pos = x(clock);
    grid(pos, top, pos, bottom);
    ctx.fillStyle = "#575c4e";
    ctx.textAlign = "center";
    ctx.fillText(`${(clock / 1000).toFixed(last - first < 15000 ? 1 : 0)}s`, pos, bottom + 14);
  }

  ctx.strokeStyle = color;
  ctx.lineWidth = 1.8;
  ctx.lineJoin = "round";
  ctx.beginPath();
  trial.samples.forEach((point, position) => {
    if (position === 0) ctx.moveTo(x(point[0]), y(point[column] / scale));
    else ctx.lineTo(x(point[0]), y(point[column] / scale));
  });
  ctx.stroke();
  const current = trial.samples[index];
  const activeX = x(current[0]);
  const activeY = y(current[column] / scale);
  ctx.beginPath();
  ctx.strokeStyle = "#353521";
  ctx.lineWidth = 1;
  ctx.setLineDash([3, 3]);
  ctx.moveTo(activeX, top);
  ctx.lineTo(activeX, bottom);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.beginPath();
  ctx.fillStyle = color;
  ctx.arc(activeX, activeY, 3.8, 0, Math.PI * 2);
  ctx.fill();
}

function render() {
  const index = Number(cursor.value);
  const [clock, gas, humidity] = trial.samples[index];
  byId("clock").textContent = format(clock / 1000, "s");
  byId("phase").textContent = phaseAt(clock);
  byId("gas").textContent = format(gas / 1000, "kΩ");
  byId("humidity").textContent = format(humidity, "%RH");
  cursor.setAttribute("aria-valuetext", `${format(clock / 1000, "s")} ${phaseAt(clock)}`);
  for (const [canvas, column, scale, color] of charts) drawChart(canvas, column, scale, color, index);
}

function findNearest(target) {
  let low = 0;
  let high = trial.samples.length - 1;
  while (low < high) {
    const mid = Math.floor((low + high) / 2);
    if (trial.samples[mid][0] < target) low = mid + 1;
    else high = mid;
  }
  return low > 0 && target - trial.samples[low - 1][0] < trial.samples[low][0] - target ? low - 1 : low;
}

function pause() {
  if (frame !== undefined) cancelAnimationFrame(frame);
  frame = undefined;
  play.textContent = "Play";
}

function start() {
  if (frame !== undefined) {
    pause();
    return;
  }
  if (cursor.value === cursor.max) cursor.value = 0;
  const from = trial.samples[Number(cursor.value)][0];
  const to = trial.samples.at(-1)[0];
  const started = performance.now();
  play.textContent = "Pause";
  function step(now) {
    const clock = Math.min(to, from + (now - started) * 24);
    const next = findNearest(clock);
    if (Number(cursor.value) !== next) {
      cursor.value = next;
      render();
    }
    if (clock === to) pause();
    else frame = requestAnimationFrame(step);
  }
  frame = requestAnimationFrame(step);
}

function parseCsv(text) {
  const split = (line) => line.split(",").map((field) => field.trim().replace(/^"(.*)"$/, "$1"));
  const lines = text.trim().split(/\r?\n/).filter((line) => line.trim() && !line.trim().startsWith("#"));
  if (lines.length < 3) throw new Error("The CSV requires a header and at least two readings.");
  const names = split(lines.shift());
  const columns = ["elapsed_ms", "gas_ohm", "humidity_pct", "temp_c"].map((name) => names.indexOf(name));
  if (columns.includes(-1)) throw new Error("The CSV requires elapsed_ms, gas_ohm, humidity_pct, and temp_c columns.");
  let last = -1;
  return lines.map((line, index) => {
    const fields = split(line);
    const point = columns.map((column) => fields[column] ? Number(fields[column]) : NaN);
    const [clock, gas, humidity] = point;
    if (!point.every(Number.isFinite) || !Number.isSafeInteger(clock) || clock <= last || gas <= 0 || humidity < 0 || humidity > 100) {
      throw new Error(`Reading ${index + 1} is invalid or its board timestamp is repeated or out of order.`);
    }
    last = clock;
    return point;
  });
}

function summarizeImport(samples, metadata) {
  if (!metadata) return { note: "Select both measurements.csv and trial.json from the same session to view phase windows and response metrics." };
  const baseline = metadata.baseline_window_ms;
  const exposure = [metadata.markers?.placed?.estimate_ms, metadata.markers?.removed?.estimate_ms];
  const first = samples[0][0];
  const last = samples.at(-1)[0];
  if (!Array.isArray(baseline) || baseline.length !== 2 || ![...baseline, ...exposure].every(Number.isFinite)
      || !(first <= baseline[0] && baseline[0] < baseline[1] && baseline[1] <= exposure[0] && exposure[0] < exposure[1] && exposure[1] <= last)) {
    return { note: "This trial has missing markers or markers outside the CSV time range. The chart shows the raw readings." };
  }
  const before = samples.filter(([time]) => time >= baseline[0] && time < baseline[1]);
  const during = samples.filter(([time]) => time >= exposure[0] && time <= exposure[1]);
  if (!before.length || !during.length) return { baseline, exposure, note: "The baseline or exposure window has too few readings." };
  const mean = (column) => before.reduce((sum, point) => sum + point[column], 0) / before.length;
  const minimum = during.reduce((best, point) => point[1] < best[1] ? point : best);
  const peakHumidity = during.reduce((best, point) => Math.max(best, point[2]), -Infinity);
  return {
    baseline, exposure,
    gasDrop: 100 * (1 - minimum[1] / mean(1)),
    peakHumidity: peakHumidity - mean(2),
    humidityAtMinimum: minimum[2] - mean(2),
    note: metadata.status === "complete" ? "The windows use manual markers from this trial." : "This trial requires review or was interrupted.",
  };
}

async function importFiles(event) {
  const feedback = byId("feedback");
  const files = Array.from(event.target.files);
  event.target.value = "";
  if (!files.length) return;
  const csv = files.find((file) => file.name.toLowerCase().endsWith(".csv"));
  const metadata = files.find((file) => file.name.toLowerCase().endsWith(".json"));
  try {
    if (!csv || files.length !== (metadata ? 2 : 1)) throw new Error("Select one measurement CSV and, optionally, the trial.json from the same session.");
    const samples = parseCsv(await csv.text());
    const meta = metadata ? JSON.parse(await metadata.text()) : null;
    const id = meta?.trial_id ?? csv.name.replace(/\.csv$/i, "");
    const key = `local/${id}`;
    if (!trials.has(key)) makeOption(key, id);
    trials.set(key, { ...summarizeImport(samples, meta), id, samples, imported: true, label: labels[meta?.label] });
    selectTrial(key);
    feedback.textContent = `Imported ${id} with ${samples.length} readings.`;
  } catch (error) {
    feedback.textContent = `Import failed. ${error.message}`;
  }
  feedback.hidden = false;
}

for (const trial of window.ORANGE_TRIALS) {
  makeOption(trial.id, trial.id);
  const entry = document.createElement("button");
  entry.type = "button";
  entry.dataset.trial = trial.id;
  entry.setAttribute("aria-label", `${trial.id}, gas resistance drop ${format(trial.gasDrop, "%")}`);
  const name = document.createElement("span");
  name.textContent = trial.id.slice(-3);
  const bar = document.createElement("span");
  bar.className = "bar";
  const fill = document.createElement("i");
  fill.style.width = `${trial.gasDrop}%`;
  bar.append(fill);
  const amount = document.createElement("span");
  amount.className = "amount";
  amount.textContent = `${trial.gasDrop.toFixed(1)}%`;
  entry.append(name, bar, amount);
  entry.addEventListener("click", () => selectTrial(trial.id));
  byId("trials").append(entry);
}

selector.addEventListener("change", () => selectTrial(selector.value));
play.addEventListener("click", start);
cursor.addEventListener("input", () => { pause(); render(); });
byId("upload").addEventListener("change", importFiles);
for (const [canvas] of charts) {
  canvas.addEventListener("pointerdown", (event) => {
    pause();
    const { left, right } = chartBounds(canvas.clientWidth, canvas.clientHeight);
    const first = trial.samples[0][0];
    const last = trial.samples.at(-1)[0];
    cursor.value = findNearest(first + (event.offsetX - left) / (right - left) * (last - first));
    render();
  });
}
selectTrial("orange_004");
const resize = new ResizeObserver(render);
resize.observe(gasPlot);
resize.observe(humidityPlot);
