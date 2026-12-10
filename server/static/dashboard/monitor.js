import { cell, el, feedback, item, percent, photo, poll, request } from "./shared.js";

const badge = el("stream-state");
const image = el("capture-preview");
const placeholder = el("capture-placeholder");
image.addEventListener("error", () => {
  image.hidden = true;
  placeholder.hidden = false;
  placeholder.textContent = "Tangkapan terakhir tidak dapat dimuat.";
});
image.addEventListener("load", () => {
  image.hidden = false;
  placeholder.hidden = true;
});

async function refreshStatus() {
  try {
    const state = await request("/api/monitor/status");
    badge.textContent = { online: "Telemetri aktif", offline: "Telemetri terputus", unknown: "Menunggu telemetri" }[state.device.state];
    badge.className = "pill " + state.device.state;
    const alert = el("alert-state");
    const label = { BAHAYA: "Api terindikasi", AMAN: "Api tidak terindikasi" }[state.alert_level] || "Belum diketahui";
    if (alert.textContent !== label) alert.textContent = label;
    el("alarm-panel").dataset.state = state.flame_detected === true ? "danger" : state.device.state;
    alert.className = state.flame_detected === true ? "text-danger" : "";
    el("sensor-detail").textContent = state.device.detail;
    el("system-mode").textContent = { CAPTURING: "Mengambil gambar", COOLDOWN: "Jeda deteksi", STANDBY: "Siaga" }[state.status] || "—";
    el("last-report").textContent = "Pembaruan sensor: " + (state.last_flame_update || "—");
    el("detection-result").textContent = state.latest_result || "Belum ada tangkapan";
    const hasResult = state.latest_capture_time && state.latest_capture_time !== "-";
    el("detected-area").textContent = "Luas kotak deteksi: " + (hasResult ? percent(state.latest_fire_pct) : "—");
    el("capture-time").textContent = "Waktu tangkapan: " + (state.latest_capture_time || "—");
    const path = state.latest_image;
    if (typeof path === "string" && /^\/static\/latest_capture\.jpg(?:\?t=\d+)?$/.test(path) && image.getAttribute("src") !== path) {
      image.src = path;
    }
  } catch {
    badge.textContent = "Dashboard tidak terhubung";
    badge.className = "pill offline";
    if (el("alert-state").textContent !== "Belum diketahui") el("alert-state").textContent = "Belum diketahui";
    el("alarm-panel").dataset.state = "unknown";
    el("alert-state").className = "";
    el("sensor-detail").textContent = "Data terbaru dari server tidak tersedia.";
    el("system-mode").textContent = "—";
  }
}

async function refreshHistory() {
  const table = el("public-records");
  try {
    const { records } = await request("/api/monitor/history");
    table.replaceChildren(...records.map((record) => {
      const row = item("tr");
      const timestamp = cell(row, "");
      timestamp.append(item("strong", record.tanggal), item("span", record.waktu, "muted row-time"));
      cell(row, percent(record.besaran_api));
      photo(row, record.gambar_path);
      return row;
    }));
    feedback(el("public-feedback"), records.length ? "" : "Belum ada catatan deteksi.");
  } catch (error) {
    feedback(el("public-feedback"), error.message, true);
  }
}

poll(refreshStatus, 2000);
poll(refreshHistory, 12000);
