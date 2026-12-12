import { apiFetch } from "./api.js";
import { escapeHtml, formatDate, initShell, showToast } from "./app.js";

const evalForm = document.getElementById("evalForm");
const runBtn = document.getElementById("runEvalBtn");
const tbody = document.getElementById("evalTableBody");

function renderChart(latestRun) {
  const el = document.getElementById("ragasChart");
  if (!latestRun) {
    el.innerHTML = `<div class="empty-state">Run an evaluation benchmark to visualize RAGAS scores.</div>`;
    return;
  }

  Plotly.newPlot(
    el,
    [
      {
        x: ["Faithfulness", "Relevancy", "Context Precision", "Context Recall"],
        y: [
          latestRun.faithfulness,
          latestRun.answer_relevancy,
          latestRun.context_precision,
          latestRun.context_recall,
        ],
        type: "bar",
        marker: { color: ["#0b1f3a", "#1d4ed8", "#2563eb", "#60a5fa"] },
      },
    ],
    {
      margin: { t: 16, r: 16, b: 36, l: 40 },
      yaxis: { range: [0, 1], gridcolor: "#eef2f7" },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
    },
    { responsive: true, displayModeBar: false }
  );
}

async function loadHistory() {
  try {
    const runs = await apiFetch("/evaluation/history");
    renderChart(runs[0] || null);
    if (!runs.length) {
      tbody.innerHTML = `<tr><td colspan="9" class="empty-state">No evaluation runs yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = runs
      .map(
        (r) => `
        <tr>
          <td>#${r.id}</td>
          <td>${escapeHtml(r.run_by)}</td>
          <td>${r.dataset_size}</td>
          <td><strong>${(r.faithfulness * 100).toFixed(1)}%</strong></td>
          <td><strong>${(r.answer_relevancy * 100).toFixed(1)}%</strong></td>
          <td>${(r.context_precision * 100).toFixed(1)}%</td>
          <td>${(r.context_recall * 100).toFixed(1)}%</td>
          <td>${r.avg_latency_ms} ms</td>
          <td>${formatDate(r.created_at)}</td>
        </tr>
      `
      )
      .join("");
  } catch (err) {
    showToast(err.message, "error");
  }
}

evalForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = document.getElementById("customQuestion").value.trim();
  const gt = document.getElementById("customTruth").value.trim();
  const samples = q && gt ? [{ question: q, ground_truth: gt }] : [];

  runBtn.disabled = true;
  runBtn.textContent = "Evaluating...";
  try {
    await apiFetch("/evaluation/run", {
      method: "POST",
      body: JSON.stringify({ samples, top_k: 5 }),
    });
    showToast("RAGAS evaluation completed.", "success");
    evalForm.reset();
    await loadHistory();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    runBtn.disabled = false;
    runBtn.textContent = "Run RAGAS Evaluation";
  }
});

document.getElementById("refreshEvalBtn").addEventListener("click", loadHistory);

async function init() {
  const user = await initShell("evaluation", "RAGAS Evaluation");
  if (!user) return;
  await loadHistory();
}

init();