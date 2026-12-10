import { cell, el, feedback, item, percent, photo, poll, request } from "./shared.js";

const csrf = document.querySelector('meta[name="csrf-token"]').content;
const recordDialog = el("record-dialog");
const deleteDialog = el("delete-dialog");
const form = el("record-form");
let deleting = null;
let page = 1;
let historyVersion = 0;
let metricsVersion = 0;
const filterForm = el("history-filters");
let filters = new URLSearchParams();

async function refreshDevices() {
  try {
    const { devices } = await request("/api/admin/devices");
    el("devices").replaceChildren(...Object.entries(devices).map(([name, device]) => {
      const card = item("article", undefined, "panel stat");
      const badge = { online: "Terhubung", offline: "Tidak terhubung", unknown: "Belum diketahui" }[device.state];
      card.append(item("h3", name), item("span", badge, "pill " + device.state), item("p", device.detail));
      return card;
    }));
    feedback(el("device-feedback"));
  } catch (error) {
    el("devices").replaceChildren();
    feedback(el("device-feedback"), error.message, true);
  }
}

function svg(tag, attributes = {}, label) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
  if (label !== undefined) element.textContent = label;
  return element;
}

function drawChart(container, points, key, maximum, format) {
  const width = 440, height = 190, left = 43, right = 14, top = 12, bottom = 34;
  const gridHeight = height - top - bottom;
  const step = (width - left - right) / points.length;
  const baseline = height - bottom;
  const isLine = key === "average";
  const plot = svg("svg", { viewBox: "0 0 440 190", class: "chart-plot",
    role: "group", "aria-label": isLine ? "Rata-rata cakupan per hari" : "Jumlah kejadian per hari" });
  const status = item("p", "Pilih titik atau batang untuk melihat nilainya.", "chart-value");
  status.setAttribute("aria-live", "polite");
  const y = (value) => baseline - (value / maximum) * gridHeight;
  const ticks = isLine ? [0, 25, 50, 75, 100] : [...new Set([0, 1, 2, 3, 4].map((n) => Math.round(maximum * n / 4)))];
  for (const value of ticks) {
    plot.append(svg("line", { x1: left, x2: width - right, y1: y(value), y2: y(value), class: "grid" }),
      svg("text", { x: left - 6, y: y(value) + 3, "text-anchor": "end" }, format(value)));
  }
  const markers = [];
  const segments = [];
  let segment = [];
  points.forEach((point, index) => {
    const value = point[key];
    const x = left + (index + .5) * step;
    const date = point.date.slice(5).split("-").reverse().join("/");
    const label = date + " · " + (value == null ? "Tidak ada kejadian" : format(value));
    if (index === 0 || index === points.length - 1 || (index % Math.ceil(points.length / 5) === 0 && index < points.length - 2)) {
      plot.append(svg("text", { x, y: height - 10, "text-anchor": "middle" }, date));
    }
    const hit = svg("g", { class: "hit", tabindex: 0, role: "button", "aria-label": label });
    if (isLine) {
      if (value == null) {
        if (segment.length) segments.push(segment);
        segment = [];
        hit.append(svg("circle", { cx: x, cy: baseline, r: 2, class: "chart-marker", fill: "#687b90" }));
      } else {
        segment.push(x + "," + y(value));
        hit.append(svg("circle", { cx: x, cy: y(value), r: 4, class: "point-shape chart-marker" }));
      }
    } else {
      const barHeight = Math.max(1, baseline - y(value));
      hit.append(svg("rect", { x: x - step * .32, y: baseline - barHeight, width: step * .64,
        height: barHeight, rx: 2, class: "bar-shape chart-marker" }));
    }
    hit.append(svg("rect", { x: x - step / 2, y: top, width: step, height: gridHeight, fill: "transparent" }));
    const select = () => { if (status.textContent !== label) status.textContent = label; };
    ["focus", "pointerenter", "click"].forEach((event) => hit.addEventListener(event, select));
    hit.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); select(); }
    });
    markers.push(hit);
  });
  if (segment.length) segments.push(segment);
  for (const coords of segments) {
    if (coords.length > 1) plot.append(svg("polyline", { points: coords.join(" "), class: "line-shape" }));
  }
  plot.append(...markers);
  container.replaceChildren(plot, status);
}


async function refreshMetrics() {
  const version = ++metricsVersion;
  const days = el("period").value;
  const output = el("metrics-summary");
  try {
    const { points, total } = await request("/api/admin/metrics?days=" + days);
    if (version !== metricsVersion) return;
    drawChart(el("count-chart"), points, "count", Math.max(1, ...points.map((p) => p.count)), (value) => String(value));
    drawChart(el("area-chart"), points, "average", 100, percent);
    el("total-metric").textContent = total;
    el("active-metric").textContent = points.filter((point) => point.count > 0).length + " hari";
    const weightedArea = points.reduce((sum, point) => sum + (point.average ?? 0) * point.count, 0);
    el("average-metric").textContent = percent(total > 0 ? weightedArea / total : null);
    el("metric-rows").replaceChildren(...points.map((point) => {
      const row = item("tr");
      cell(row, point.date);
      cell(row, point.count);
      cell(row, percent(point.average));
      return row;
    }));
    feedback(output, total ? total + " kejadian dalam " + days + " hari kalender (WIB)." : "Belum ada kejadian dalam periode ini.");
  } catch (error) {
    if (version !== metricsVersion) return;
    ["count-chart", "area-chart", "metric-rows"].forEach((id) => el(id).replaceChildren());
    ["total-metric", "active-metric", "average-metric"].forEach((id) => { el(id).textContent = "—"; });
    feedback(output, error.message, true);
  }
}

function openAddRecord() {
  form.reset();
  el("form-title").textContent = "Tambah catatan";
  form.elements.tanggal.value = el("record-date").dataset.today;
  form.elements.waktu.value = "";
  form.elements.besaran_api.value = "";
  feedback(el("form-feedback"));
  recordDialog.showModal();
}

function confirmDelete(record) {
  deleting = record;
  el("delete-description").textContent = "Catatan #" + record.id + " tanggal " + record.tanggal + " akan dihapus dari riwayat.";
  feedback(el("delete-feedback"));
  deleteDialog.showModal();
}

function adminRow(record) {
  const row = item("tr");
  cell(row, record.id);
  cell(row, record.tanggal);
  cell(row, record.waktu);
  cell(row, percent(record.besaran_api));
  photo(row, record.gambar_path);
  const actions = item("div", undefined, "actions");
  const remove = item("button", "Hapus", "text-danger");
  remove.setAttribute("aria-label", "Hapus catatan " + record.id);
  remove.addEventListener("click", () => confirmDelete(record));
  actions.append(remove);
  cell(row, "").append(actions);
  return row;
}

async function refreshHistory(targetPage = page, message = "") {
  const version = ++historyVersion;
  try {
    const query = new URLSearchParams(filters);
    query.set("page", targetPage);
    const data = await request("/api/admin/history?" + query);
    if (version !== historyVersion) return;
    if (!data.records.length && targetPage > 1) return refreshHistory(targetPage - 1, message);
    page = data.page;
    el("admin-records").replaceChildren(...data.records.map(adminRow));
    el("page-label").textContent = "Halaman " + page;
    el("previous-page").disabled = page <= 1;
    el("next-page").disabled = !data.has_more;
    feedback(el("admin-feedback"), message || (data.records.length ? "" : filters.size ? "Tidak ada catatan yang cocok." : "Belum ada catatan deteksi."));
  } catch (error) {
    if (version === historyVersion) feedback(el("admin-feedback"), error.message, true);
  }
}

async function submit(event, dialog, feedbackId, method, record, data) {
  event.preventDefault();
  const buttons = [...event.currentTarget.querySelectorAll("button")];
  buttons.forEach((button) => { button.disabled = true; });
  try {
    const headers = { "X-CSRF-Token": csrf };
    if (data) headers["Content-Type"] = "application/json";
    await request("/api/admin/history" + (record ? "/" + record.id : ""), {
      method, headers, body: data ? JSON.stringify(data) : undefined,
    });
    dialog.close();
    await Promise.all([
      refreshHistory(method === "POST" ? 1 : page, method === "DELETE" ? "Catatan dihapus." : "Catatan disimpan."),
      refreshMetrics(),
    ]);
  } catch (error) {
    feedback(el(feedbackId), error.message, true);
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

el("add-record").addEventListener("click", openAddRecord);
el("period").addEventListener("change", refreshMetrics);
filterForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const next = new URLSearchParams();
  for (const [key, value] of new FormData(filterForm)) {
    if (value.trim()) next.set(key, value.trim());
  }
  if (next.get("from") && next.get("to") && next.get("from") > next.get("to")) {
    feedback(el("admin-feedback"), "Tanggal awal harus sebelum atau sama dengan tanggal akhir.", true);
    return;
  }
  filters = next;
  void refreshHistory(1);
});
filterForm.addEventListener("reset", () => {
  filters = new URLSearchParams();
  void refreshHistory(1);
});
el("previous-page").addEventListener("click", () => refreshHistory(page - 1));
el("next-page").addEventListener("click", () => refreshHistory(page + 1));
document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
form.addEventListener("submit", (event) => submit(event, recordDialog, "form-feedback",
  "POST", null, Object.fromEntries(new FormData(form))));
el("delete-form").addEventListener("submit", (event) => submit(event, deleteDialog, "delete-feedback",
  "DELETE", deleting));

poll(refreshDevices, 5000);
void refreshMetrics();
void refreshHistory();
