const byId = (id) => document.getElementById(id);
const upload = byId("upload");
const run = byId("run");
const video = byId("video");
const play = byId("play");
const seek = byId("seek");
const chart = byId("chart");
const ctx = chart.getContext("2d");
const compactNumber = new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 });
const maxUploadSize = 50 * 1024 * 1024;

let connected = false;
let busy = false;
let result = null;
let series = [];
let scaleTop = 1;
let frameIndex = 0;

function notify(message = "") {
  const notice = byId("notice");
  notice.textContent = message;
  notice.hidden = !message;
}

function syncUpload() {
  const file = upload.files[0];
  const valid = file && file.size > 0 && file.size <= maxUploadSize;
  run.disabled = busy || !connected || !valid;
  if (file && !valid) notify("Choose a nonempty video up to 50 MB.");
  else if (file && !connected) notify("Inference is unavailable here. Open the server started with python app/demo_server.py.");
  else notify();
}

fetch("api/status", { cache: "no-store" })
  .then((response) => {
    if (!response.ok) throw new Error("Could not reach the inference server.");
    return response.json();
  })
  .then((state) => {
    connected = state.connected;
    syncUpload();
  })
  .catch(() => notify("Could not reach the inference server. Refresh after it starts."));

upload.addEventListener("change", () => {
  const file = upload.files[0];
  byId("file-name").textContent = file?.name ?? "";
  byId("original-placeholder").textContent = file ? "Video selected." : "Choose a video to begin.";
  if (result) resetResult();
  syncUpload();
});

run.addEventListener("click", async () => {
  const file = upload.files[0];
  if (run.disabled || !file) return;
  busy = true;
  upload.disabled = run.disabled = true;
  run.textContent = "Processing…";
  notify("Processing the clip. This can take about a minute.");
  try {
    let response = await fetch("api/infer", {
      method: "POST",
      headers: { "X-Video-Name": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" },
      body: file,
    });
    let data = await response.json();
    if (!response.ok) throw new Error(data.error);
    const job = data.job;
    while (response.status === 202) {
      await new Promise((resolve) => setTimeout(resolve, 1000));
      response = await fetch(job, { cache: "no-store" });
      data = await response.json();
      if (!response.ok) throw new Error(data.error);
    }
    showResult(data);
    notify();
  } catch (error) {
    notify(error.message || "Inference failed. Try again.");
  } finally {
    busy = false;
    upload.disabled = run.disabled = false;
    run.textContent = "Run Inference";
  }
});

function resetResult() {
  result = null;
  series = [];
  frameIndex = 0;
  video.pause();
  video.hidden = true;
  video.removeAttribute("src");
  video.load();
  byId("placeholders").hidden = false;
  byId("ef").textContent = "—";
  byId("ef-note").hidden = byId("volume-now").hidden = byId("chart-time").hidden = true;
  byId("elapsed").textContent = byId("duration").textContent = "0:00";
  seek.value = seek.max = 0;
  play.disabled = seek.disabled = true;
  play.setAttribute("aria-label", "Play clip");
  drawChart();
}

function showResult(data) {
  result = data;
  series = data.volume_pixels ?? data.area_pixels;
  frameIndex = 0;
  const peak = Math.max(1, ...series);
  const step = 10 ** Math.floor(Math.log10(peak));
  scaleTop = Math.ceil(peak / step) * step;

  byId("ef").textContent = `${data.predicted_ef.toFixed(1)}%`;
  const interval = data.ef_interval;
  const note = byId("ef-note");
  note.hidden = !interval;
  if (interval) note.textContent = `90% interval · ${interval[0].toFixed(1)}–${interval[1].toFixed(1)}%`;

  const volume = Boolean(data.volume_pixels);
  byId("curve-title").textContent = volume ? "LV Volume Curve" : "LV Cavity Area";
  chart.setAttribute("aria-label", volume ? "Left ventricular volume over time" : "Left ventricular mask area over time");
  byId("volume-now").hidden = byId("chart-time").hidden = false;
  byId("chart-end").textContent = `${((series.length - 1) / data.fps).toFixed(1)} s`;
  seek.max = series.length - 1;
  renderPlayback(0);

  byId("placeholders").hidden = true;
  video.hidden = false;
  play.disabled = seek.disabled = true;
  video.src = data.videos.comparison;
}

function formatTime(seconds) {
  return `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
}

function renderPlayback(time) {
  if (!result) return;
  frameIndex = Math.max(0, Math.min(series.length - 1, Math.floor(time * result.fps + .00001)));
  seek.value = frameIndex;
  byId("elapsed").textContent = formatTime(time);
  byId("volume-now").textContent = `${Math.round(series[frameIndex]).toLocaleString()} ${result.volume_pixels ? "px³" : "px²"}`;
  play.setAttribute("aria-label", video.paused ? "Play clip" : "Pause clip");
  drawChart();
}

video.addEventListener("loadedmetadata", () => {
  if (!result) return;
  byId("duration").textContent = formatTime(video.duration);
  play.disabled = seek.disabled = false;
  renderPlayback(video.currentTime);
});

video.addEventListener("error", () => {
  if (!result) return;
  play.disabled = seek.disabled = true;
  notify("The comparison video could not load. Run inference again to retry.");
});

play.addEventListener("click", () => {
  if (video.paused) video.play().catch(() => notify("Video playback could not start."));
  else video.pause();
});

seek.addEventListener("input", () => {
  const position = Number(seek.value) / result.fps;
  video.currentTime = position;
  renderPlayback(position);
});

for (const event of ["play", "pause", "seeked", "ended"]) {
  video.addEventListener(event, () => renderPlayback(video.currentTime));
}
if (video.requestVideoFrameCallback) {
  const renderFrame = (_, metadata) => {
    renderPlayback(metadata.mediaTime);
    video.requestVideoFrameCallback(renderFrame);
  };
  video.requestVideoFrameCallback(renderFrame);
} else {
  video.addEventListener("timeupdate", () => renderPlayback(video.currentTime));
}

function drawChart() {
  const width = chart.clientWidth;
  const height = chart.clientHeight;
  if (width === 0 || height === 0) return;
  const ratio = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(width * ratio);
  const pixelHeight = Math.round(height * ratio);
  if (chart.width !== pixelWidth || chart.height !== pixelHeight) {
    chart.width = pixelWidth;
    chart.height = pixelHeight;
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const left = 49;
  const right = width - 7;
  const top = 8;
  const bottom = height - 9;
  const x = (index) => left + index * (right - left) / Math.max(1, series.length - 1);
  const y = (value) => bottom - value / scaleTop * (bottom - top);
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#252525";
  ctx.fillStyle = "#a1a1a1";
  ctx.font = "11px Arial, sans-serif";
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (let step = 0; step <= 4; step++) {
    const value = scaleTop * step / 4;
    const row = y(value);
    if (result) ctx.fillText(compactNumber.format(value), left - 8, row);
    ctx.beginPath();
    ctx.moveTo(left, row);
    ctx.lineTo(right, row);
    ctx.stroke();
  }
  if (!result) return;

  ctx.beginPath();
  series.forEach((value, index) => ctx.lineTo(x(index), y(value)));
  ctx.strokeStyle = "#83d9c0";
  ctx.lineWidth = 1.5;
  ctx.stroke();
  for (const [ed, es] of result.beats ?? []) {
    for (const [index, color] of [[ed, "#8dd895"], [es, "#e7a46a"]]) {
      ctx.beginPath();
      ctx.arc(x(index), y(series[index]), 3, 0, Math.PI * 2);
      ctx.fillStyle = color;
      ctx.fill();
    }
  }
  const cursor = x(frameIndex);
  ctx.beginPath();
  ctx.moveTo(cursor, top);
  ctx.lineTo(cursor, bottom);
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#83d9c088";
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(cursor, y(series[frameIndex]), 3.5, 0, Math.PI * 2);
  ctx.fillStyle = "#c0f1e2";
  ctx.fill();
}

new ResizeObserver(drawChart).observe(chart);
