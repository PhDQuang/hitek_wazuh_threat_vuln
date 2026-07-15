const state = { source: "ai", stream: null, refreshTimer: null };

const selectors = {
  rows: document.querySelector("#event-rows"),
  empty: document.querySelector("#table-empty"),
  fileState: document.querySelector("#file-state"),
  streamStatus: document.querySelector("#stream-status"),
  streamLabel: document.querySelector("#stream-label")
};

function toast(message) {
  const element = document.querySelector("#toast");
  element.textContent = message;
  element.classList.add("show");
  window.setTimeout(() => element.classList.remove("show"), 1800);
}

function query(includeLimit = true) {
  const params = new URLSearchParams({ source: state.source });
  const fields = [
    ["agent", "#agent-filter"],
    ["rule_id", "#rule-filter"],
    ["source_ip", "#ip-filter"],
    ["classification", "#class-filter"]
  ];
  fields.forEach(([name, selector]) => {
    const value = document.querySelector(selector).value.trim();
    if (value && !(state.source === "wazuh" && name === "classification")) params.set(name, value);
  });
  if (includeLimit) params.set("limit", document.querySelector("#limit-filter").value);
  return params;
}

function nested(object, path, fallback = "—") {
  let current = object;
  for (const part of path.split(".")) {
    if (!current || typeof current !== "object" || current[part] == null) return fallback;
    current = current[part];
  }
  return current;
}

function formatTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("vi-VN", {
    day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit"
  }).format(date);
}

function addCell(row, value, className = "") {
  const cell = document.createElement("td");
  cell.textContent = value == null || value === "" ? "—" : String(value);
  if (className) cell.className = className;
  row.appendChild(cell);
  return cell;
}

function renderEvents(items) {
  selectors.rows.replaceChildren();
  items.forEach((event) => {
    const row = document.createElement("tr");
    const classification = nested(event, "ai.classification", state.source === "ai" ? "unknown" : "raw");
    const agentName = nested(event, "agent.name", nested(event, "agent.id"));
    const ruleId = nested(event, "original_alert.rule_id");
    const ruleLevel = nested(event, "original_alert.rule_level", 0);
    const risk = nested(event, "ai.risk_score", ruleLevel);
    const description = state.source === "ai"
      ? nested(event, "ai.attack_type", nested(event, "original_alert.rule_description"))
      : nested(event, "original_alert.rule_description");

    addCell(row, formatTime(event.timestamp), "time-cell");
    addCell(row, agentName, "agent-cell");
    addCell(row, ruleId, "mono-cell");
    addCell(row, nested(event, "original_alert.source_ip"), "mono-cell");
    const badgeCell = addCell(row, "");
    const badge = document.createElement("span");
    const safeClass = ["benign", "suspicious", "malicious", "raw"].includes(classification) ? classification : "unknown";
    badge.className = `classification-badge ${safeClass}`;
    badge.textContent = classification;
    badgeCell.appendChild(badge);
    addCell(row, risk, "risk-cell");
    addCell(row, description, "description-cell");
    selectors.rows.appendChild(row);
  });
  selectors.empty.hidden = items.length > 0;
  document.querySelector("#event-count").textContent = `${items.length} sự kiện`;
}

function updateStats(counts, source) {
  document.querySelector("#stat-total").textContent = counts.total ?? 0;
  ["benign", "suspicious", "malicious"].forEach((name) => {
    document.querySelector(`#stat-${name}`).textContent = source === "ai" ? (counts[name] ?? 0) : "—";
  });
}

function drawTimeline(points) {
  const canvas = document.querySelector("#timeline-chart");
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth || 900;
  const height = canvas.clientHeight || 230;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const context = canvas.getContext("2d");
  context.scale(ratio, ratio);
  context.clearRect(0, 0, width, height);

  const padding = { top: 18, right: 18, bottom: 36, left: 42 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;
  const maxValue = Math.max(1, ...points.map((point) => point.total));

  context.strokeStyle = "rgba(151,181,201,.12)";
  context.fillStyle = "#6f8999";
  context.font = "10px system-ui";
  for (let index = 0; index <= 4; index += 1) {
    const y = padding.top + chartHeight * index / 4;
    context.beginPath(); context.moveTo(padding.left, y); context.lineTo(width - padding.right, y); context.stroke();
    context.fillText(String(Math.round(maxValue * (4 - index) / 4)), 8, y + 3);
  }

  if (!points.length) {
    context.fillStyle = "#607988";
    context.font = "12px system-ui";
    context.fillText("Chưa có dữ liệu trong khoảng thời gian này", padding.left + 12, padding.top + chartHeight / 2);
    return;
  }

  const gap = Math.min(8, chartWidth / points.length * 0.22);
  const barWidth = Math.max(3, chartWidth / points.length - gap);
  points.forEach((point, index) => {
    const x = padding.left + index * chartWidth / points.length + gap / 2;
    const barHeight = point.total / maxValue * chartHeight;
    const gradient = context.createLinearGradient(0, padding.top, 0, padding.top + chartHeight);
    gradient.addColorStop(0, "#28d7d0"); gradient.addColorStop(1, "rgba(40,215,208,.22)");
    context.fillStyle = gradient;
    context.fillRect(x, padding.top + chartHeight - barHeight, barWidth, barHeight);
  });

  const labels = [0, Math.floor((points.length - 1) / 2), points.length - 1].filter((value, index, all) => all.indexOf(value) === index);
  labels.forEach((index) => {
    const value = new Date(points[index].bucket);
    const label = new Intl.DateTimeFormat("vi-VN", { day: "2-digit", month: "2-digit", hour: "2-digit" }).format(value);
    const x = padding.left + (index + 0.5) * chartWidth / points.length;
    context.fillStyle = "#6f8999";
    context.textAlign = "center";
    context.fillText(label, x, height - 12);
  });
}

async function loadEvents() {
  selectors.fileState.textContent = "Đang đọc file…";
  const response = await fetch(`/api/v1/events/recent?${query(true)}`);
  const data = await response.json();
  if (!data.available) {
    selectors.fileState.textContent = data.detail || "Không đọc được file";
    selectors.fileState.className = "file-state bad";
    renderEvents([]);
    return;
  }
  selectors.fileState.textContent = `${data.path} · đã quét ${data.scanned} dòng`;
  selectors.fileState.className = "file-state good";
  renderEvents(data.items || []);
  document.querySelector("#last-updated").textContent = `Cập nhật ${new Date().toLocaleTimeString("vi-VN")}`;
}

async function loadStats() {
  const params = query(false);
  params.set("hours", document.querySelector("#hours-filter").value);
  const response = await fetch(`/api/v1/events/stats?${params}`);
  const data = await response.json();
  updateStats(data.counts || {}, state.source);
  drawTimeline(data.timeline || []);
}

async function refresh() {
  try { await Promise.all([loadEvents(), loadStats()]); }
  catch (error) { selectors.fileState.textContent = `Không kết nối được API: ${error.message}`; selectors.fileState.className = "file-state bad"; }
}

function scheduleRefresh() {
  window.clearTimeout(state.refreshTimer);
  state.refreshTimer = window.setTimeout(refresh, 250);
}

function connectStream() {
  if (state.stream) state.stream.close();
  selectors.streamStatus.classList.remove("offline");
  selectors.streamLabel.textContent = "Đang kết nối…";
  state.stream = new EventSource(`/api/v1/events/stream?source=${state.source}`);
  state.stream.addEventListener("status", (message) => {
    const payload = JSON.parse(message.data);
    const connected = payload.status === "connected";
    selectors.streamStatus.classList.toggle("offline", !connected);
    selectors.streamLabel.textContent = connected ? "Đang nhận realtime" : payload.status;
  });
  state.stream.addEventListener("alert", () => scheduleRefresh());
  state.stream.onerror = () => {
    selectors.streamStatus.classList.add("offline");
    selectors.streamLabel.textContent = "Đang kết nối lại…";
  };
}

document.querySelectorAll(".source-button").forEach((button) => {
  button.addEventListener("click", () => {
    state.source = button.dataset.source;
    document.querySelectorAll(".source-button").forEach((item) => item.classList.toggle("active", item === button));
    const raw = state.source === "wazuh";
    document.querySelector("#class-filter").disabled = raw;
    document.querySelector("#event-title").textContent = raw ? "Alert Wazuh nguyên bản" : "Lịch sử kết quả AI";
    connectStream(); refresh();
  });
});

document.querySelector("#event-filters").addEventListener("submit", (event) => { event.preventDefault(); refresh(); });
document.querySelector("#hours-filter").addEventListener("change", loadStats);
document.querySelector("#clear-filters").addEventListener("click", () => {
  document.querySelector("#event-filters").reset();
  refresh(); toast("Đã xóa bộ lọc");
});
window.addEventListener("resize", () => window.setTimeout(loadStats, 100));
window.addEventListener("beforeunload", () => state.stream?.close());

connectStream();
refresh();
