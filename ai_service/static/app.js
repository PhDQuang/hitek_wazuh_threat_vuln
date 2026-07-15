const samples = {
  alert: {
    title: "Normalized Wazuh alert",
    endpoint: "/api/v1/analyze/alert",
    body: {
      timestamp: "2026-07-14T12:00:00Z",
      agent_id: "001",
      agent_name: "ubuntu-endpoint",
      agent_ip: "10.0.0.12",
      rule_id: "5712",
      rule_level: 12,
      rule_description: "sshd: brute force authentication failures",
      rule_groups: ["sshd", "authentication_failed"],
      source_ip: "192.0.2.10",
      source_user: "tester",
      full_log: "Failed password for invalid user",
      raw_alert: {}
    }
  },
  suricata: {
    title: "Raw Suricata EVE flow",
    endpoint: "/api/v1/analyze/suricata-flow",
    body: {
      event: {
        event_type: "flow",
        timestamp: "2026-07-14T12:00:02+00:00",
        dest_port: 443,
        flow: {
          pkts_toserver: 5,
          pkts_toclient: 4,
          bytes_toserver: 500,
          bytes_toclient: 300,
          start: "2026-07-14T12:00:00+00:00",
          end: "2026-07-14T12:00:02+00:00"
        }
      }
    }
  },
  network: {
    title: "Pre-built network features",
    endpoint: "/api/v1/analyze/network-flow",
    body: {
      source: "manual_console",
      features: {
        "Destination Port": 443,
        "Flow Duration": 2000000,
        "Total Fwd Packets": 5,
        "Total Backward Packets": 4,
        "Total Length of Fwd Packets": 500,
        "Total Length of Bwd Packets": 300,
        "Flow Bytes/s": 400,
        "Flow Packets/s": 4.5,
        "Down/Up Ratio": 0.8,
        "Average Packet Size": 88.8889,
        "Avg Fwd Segment Size": 100,
        "Avg Bwd Segment Size": 75
      }
    }
  }
};

const input = document.querySelector("#json-input");
const output = document.querySelector("#json-output");
const empty = document.querySelector("#result-empty");
const analyzeButton = document.querySelector("#analyze-button");
const responseMeta = document.querySelector(".response-meta");
let mode = "alert";

function pretty(value) { return JSON.stringify(value, null, 2); }
function loadSample() {
  const sample = samples[mode];
  input.value = pretty(sample.body);
  document.querySelector("#request-title").textContent = sample.title;
  document.querySelector("#endpoint-label").textContent = `POST ${sample.endpoint}`;
}

function toast(message) {
  const element = document.querySelector("#toast");
  element.textContent = message;
  element.classList.add("show");
  window.setTimeout(() => element.classList.remove("show"), 1800);
}

async function loadStatus() {
  try {
    const [healthResponse, infoResponse] = await Promise.all([
      fetch("/api/v1/health"), fetch("/api/v1/info")
    ]);
    if (!healthResponse.ok || !infoResponse.ok) throw new Error("Service unavailable");
    const info = await infoResponse.json();
    document.querySelector("#service-status").textContent = "Operational";
    document.querySelector("#alert-model").textContent = info.model || "—";
    document.querySelector("#alert-version").textContent = `v${info.model_version || "—"}`;
    document.querySelector("#network-model").textContent = info.network_model || "Not loaded";
    document.querySelector("#network-version").textContent = info.network_model_version ? `v${info.network_model_version}` : "Set NETWORK_MODEL_PATH";
    document.querySelector("#feature-profile").textContent = info.network_feature_profile || "—";
    document.querySelector("#api-version").textContent = `v${info.version || "—"}`;
  } catch (error) {
    document.querySelector("#service-status").textContent = "Unavailable";
    document.querySelector("#hero-status").classList.add("offline");
  }
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((item) => {
      item.classList.toggle("active", item === tab);
      item.setAttribute("aria-selected", String(item === tab));
    });
    mode = tab.dataset.mode;
    loadSample();
  });
});

document.querySelector("#reset-button").addEventListener("click", loadSample);
document.querySelector("#copy-button").addEventListener("click", async () => {
  if (!output.textContent) return toast("Chưa có kết quả để copy");
  await navigator.clipboard.writeText(output.textContent);
  toast("Đã copy JSON");
});

analyzeButton.addEventListener("click", async () => {
  let body;
  try { body = JSON.parse(input.value); }
  catch (error) { toast("JSON không hợp lệ"); input.focus(); return; }

  analyzeButton.disabled = true;
  analyzeButton.querySelector("span").textContent = "Đang xử lý…";
  const started = performance.now();
  try {
    const response = await fetch(samples[mode].endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
    const result = await response.json();
    empty.hidden = true;
    output.hidden = false;
    output.textContent = pretty(result);
    document.querySelector("#response-status").textContent = `${response.status} ${response.ok ? "OK" : "ERROR"}`;
    responseMeta.className = `response-meta ${response.ok ? "good" : "bad"}`;
  } catch (error) {
    empty.hidden = true;
    output.hidden = false;
    output.textContent = pretty({ error: "Không thể kết nối API", detail: error.message });
    document.querySelector("#response-status").textContent = "NETWORK ERROR";
    responseMeta.className = "response-meta bad";
  } finally {
    document.querySelector("#response-time").textContent = `${Math.round(performance.now() - started)} ms`;
    analyzeButton.disabled = false;
    analyzeButton.querySelector("span").textContent = "Phân tích";
  }
});

loadSample();
loadStatus();
