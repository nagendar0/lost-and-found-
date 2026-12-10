import { apiFetch, onAuthReady } from "/static/js/auth.js";

const reportsList = document.getElementById("reports-list");
const matchesList = document.getElementById("matches-list");
const statusEl = document.getElementById("dashboard-status");

async function loadAgentActivity(reportId, container) {
  container.textContent = "Loading agent activity...";
  const resp = await apiFetch(`/api/reports/${encodeURIComponent(reportId)}/agent-activity`);
  if (!resp.ok) {
    container.textContent = "Could not load agent activity.";
    return;
  }
  const runs = await resp.json();
  container.textContent = "";
  if (!runs.length) {
    container.textContent = "No agent runs recorded yet.";
    return;
  }
  runs.forEach((run) => {
    const ul = document.createElement("ul");
    run.steps.forEach((step) => {
      const li = document.createElement("li");
      li.textContent = `${step.agent} [${step.status}] (${step.duration_ms} ms): ${step.summary}`;
      ul.appendChild(li);
    });
    container.appendChild(ul);
  });
}

async function loadDashboard() {
  if (!reportsList || !matchesList) return;
  try {
    const [repResp, matchResp] = await Promise.all([
      apiFetch("/api/reports/mine"),
      apiFetch("/api/matches/mine"),
    ]);
    const reports = repResp.ok ? await repResp.json() : [];
    const matches = matchResp.ok ? await matchResp.json() : [];

    reportsList.textContent = "";
    if (!reports.length) {
      const li = document.createElement("li");
      li.className = "card-item";
      li.textContent = "You have not submitted any reports yet.";
      reportsList.appendChild(li);
    } else {
      reports.forEach((rep) => {
        const li = document.createElement("li");
        li.className = "card-item";

        const title = document.createElement("h3");
        title.textContent = `${rep.type.toUpperCase()}: ${rep.title}`;
        li.appendChild(title);

        const meta = document.createElement("p");
        meta.textContent = `Status: ${rep.status} · Location: ${rep.location.label} · ${new Date(rep.event_time).toLocaleString()}`;
        li.appendChild(meta);

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = "View Agent Activity";
        const activityDiv = document.createElement("div");
        activityDiv.className = "field-hint";
        btn.addEventListener("click", () => loadAgentActivity(rep.id, activityDiv));
        li.appendChild(btn);
        li.appendChild(activityDiv);

        reportsList.appendChild(li);
      });
    }

    matchesList.textContent = "";
    if (!matches.length) {
      const li = document.createElement("li");
      li.className = "card-item";
      li.textContent = "No candidate matches yet.";
      matchesList.appendChild(li);
    } else {
      matches.forEach((m) => {
        const li = document.createElement("li");
        li.className = "card-item";

        const badge = document.createElement("span");
        badge.className = "badge";
        badge.textContent = `Status: ${m.status}`;
        li.appendChild(badge);

        const p = document.createElement("p");
        p.textContent = `Match score: ${(m.score * 100).toFixed(0)}% · Reasons: ${(m.reasons || []).join("; ") || "See details"}`;
        li.appendChild(p);

        const link = document.createElement("a");
        link.className = "btn btn-primary";
        link.href = `/matches/${encodeURIComponent(m.id)}`;
        link.textContent = "Open Match & Verification";
        li.appendChild(link);

        matchesList.appendChild(li);
      });
    }
  } catch (err) {
    if (statusEl) {
      statusEl.textContent = `Failed to load dashboard: ${err.message}`;
      statusEl.className = "status-banner status-err";
    }
  }
}

onAuthReady((user) => {
  if (user) loadDashboard();
});
