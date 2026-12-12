import { apiFetch } from "./api.js";
import { initShell, showToast } from "./app.js";

async function loadDashboard() {
  const user = await initShell("dashboard", "Enterprise Dashboard");
  if (!user) return;

  try {
    const [overview, series, health] = await Promise.all([
      apiFetch("/analytics/overview"),
      apiFetch("/analytics/metrics?limit=50"),
      apiFetch("/health"),
    ]);

    document.getElementById("kpiDocs").textContent = overview.total_documents;
    document.getElementById("kpiQueries").textContent = overview.total_queries;
    document.getElementById("kpiLatency").textContent = `${overview.avg_latency_ms} ms`;
    document.getElementById("kpiCache").textContent = `${overview.cache_hit_rate}%`;
    document.getElementById("kpiUsers").textContent = `${overview.active_users} active users`;
    document.getElementById("kpiTokens").textContent = `${overview.total_tokens.toLocaleString()} est. tokens`;
    document.getElementById("kpiGuardrails").textContent = `${overview.guardrail_blocks} guardrail flags`;
    document.getElementById("kpiJobs").textContent = `${overview.pending_ingestion_jobs} active / ${overview.failed_ingestion_jobs} failed`;

    document.getElementById("healthLlm").textContent = health.llm_provider.toUpperCase();
    document.getElementById("healthVector").textContent =
      `${overview.vector_store.points_count ?? 0} vectors (${overview.vector_store.status})`;
    document.getElementById("healthAudit").textContent = `${overview.audit_events} logged events`;

    renderLatencyChart(series);
    renderRoleChart(series);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderLatencyChart(series) {
  const el = document.getElementById("latencyChart");
  if (!series.timestamps.length) {
    el.innerHTML = `<div class="empty-state">No query metrics recorded yet. Ask a question in AI Chat to populate telemetry.</div>`;
    return;
  }

  const xLabels = series.timestamps.map((t, i) => `#${i + 1}`);
  Plotly.newPlot(
    el,
    [
      { x: xLabels, y: series.latency_ms, name: "Total (ms)", type: "scatter", mode: "lines+markers", line: { color: "#1d4ed8", width: 2 } },
      { x: xLabels, y: series.retrieval_ms, name: "Retrieval (ms)", type: "scatter", mode: "lines", line: { color: "#0b1f3a", dash: "dot" } },
    ],
    {
      margin: { t: 16, r: 16, b: 36, l: 48 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      yaxis: { title: "ms", gridcolor: "#eef2f7" },
      legend: { orientation: "h", y: 1.12 },
    },
    { responsive: true, displayModeBar: false }
  );
}

function renderRoleChart(series) {
  const el = document.getElementById("roleChart");
  const entries = Object.entries(series.queries_by_role || {});
  if (!entries.length) {
    el.innerHTML = `<div class="empty-state">No role usage data yet.</div>`;
    return;
  }

  Plotly.newPlot(
    el,
    [
      {
        labels: entries.map(([role]) => role.replace("_", " ")),
        values: entries.map(([, count]) => count),
        type: "pie",
        hole: 0.48,
        marker: { colors: ["#0b1f3a", "#1d4ed8", "#3b82f6", "#93c5fd"] },
      },
    ],
    {
      margin: { t: 16, r: 16, b: 16, l: 16 },
      paper_bgcolor: "transparent",
      showlegend: true,
      legend: { orientation: "h", y: -0.1 },
    },
    { responsive: true, displayModeBar: false }
  );
}

loadDashboard();