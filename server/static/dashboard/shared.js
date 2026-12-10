export const el = (id) => document.getElementById(id);
export const percent = (value) => value == null ? "—" : new Intl.NumberFormat("id-ID", {
  maximumFractionDigits: 2,
}).format(value) + "%";

export async function request(url, options) {
  const response = await fetch(url, { cache: "no-store", ...options });
  if (response.status === 401 && url.startsWith("/api/admin/")) {
    window.location.assign("/admin/login");
    throw new Error("Sesi admin berakhir.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Permintaan gagal.");
  return data;
}

export function item(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

export function cell(row, value) {
  const td = item("td", value);
  row.append(td);
  return td;
}

export function photo(row, path) {
  const td = cell(row, "");
  if (typeof path === "string" && /^\/static\/captures\/[A-Za-z0-9_-]+\.(jpg|jpeg|png)$/.test(path)) {
    const link = item("a", "Lihat foto");
    link.href = path;
    link.target = "_blank";
    link.rel = "noopener";
    td.append(link);
  } else {
    td.textContent = "—";
  }
}

export function feedback(target, message = "", error = false) {
  target.textContent = message;
  target.className = message ? "feedback" + (error ? " error" : "") : "";
}

export function poll(task, every) {
  const refresh = async () => {
    await task();
    window.setTimeout(refresh, every);
  };
  void refresh();
}
