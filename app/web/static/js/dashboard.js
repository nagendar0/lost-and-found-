import { apiFetch, onAuthReady } from "/static/js/auth.js";

const reportsList = document.getElementById("reports-list");
const matchesList = document.getElementById("matches-list");
const statusEl = document.getElementById("dashboard-status");
const kpiReports = document.getElementById("kpi-reports");
const kpiMatches = document.getElementById("kpi-matches");
const kpiVerified = document.getElementById("kpi-verified");
const kpiUnread = document.getElementById("kpi-unread");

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
    const [repResp, matchResp, notifResp] = await Promise.all([
      apiFetch("/api/reports/mine"),
      apiFetch("/api/matches/mine"),
      apiFetch("/api/notifications"),
    ]);
    const reports = repResp.ok ? await repResp.json() : [];
    const matches = matchResp.ok ? await matchResp.json() : [];
    const notifs = notifResp.ok ? await notifResp.json() : [];

    if (kpiReports) kpiReports.textContent = String(reports.length);
    if (kpiMatches) kpiMatches.textContent = String(matches.length);
    if (kpiVerified) {
      const verifiedCount = matches.filter((m) =>
        ["verified", "handover_proposed", "handover_confirmed", "recovered"].includes(m.status)
      ).length;
      kpiVerified.textContent = String(verifiedCount);
    }
    if (kpiUnread) {
      kpiUnread.textContent = String(notifs.filter((n) => !n.read).length);
    }

    reportsList.textContent = "";
    if (!reports.length) {
      const li = document.createElement("li");
      li.className = "card-item";
      li.textContent = "You have not submitted any reports yet. Use 'New Report' to get started.";
      reportsList.appendChild(li);
    } else {
      reports.forEach((rep) => {
        const li = document.createElement("li");
        li.className = "card-item";

        const top = document.createElement("div");
        top.className = "card-meta-row";

        const title = document.createElement("h3");
        title.textContent = rep.title;
        top.appendChild(title);

        const badge = document.createElement("span");
        badge.className = "badge badge-accent";
        badge.textContent = `${rep.type} · ${rep.status}`;
        top.appendChild(badge);
        li.appendChild(top);

        const meta = document.createElement("p");
        meta.className = "field-hint";
        meta.textContent = `${rep.category} · ${rep.location.label} · ${new Date(rep.event_time).toLocaleString()}`;
        li.appendChild(meta);

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = "Inspect Agent Activity";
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
      li.textContent = "No candidate matches yet. Autonomous matching runs automatically when reports arrive.";
      matchesList.appendChild(li);
    } else {
      matches.forEach((m) => {
        const li = document.createElement("li");
        li.className = "card-item";

        const top = document.createElement("div");
        top.className = "card-meta-row";

        const badge = document.createElement("span");
        badge.className = "badge badge-accent";
        badge.textContent = m.status.replaceAll("_", " ");
        top.appendChild(badge);

        const scoreEl = document.createElement("span");
        scoreEl.className = "mono-tag";
        scoreEl.textContent = `SCORE ${(m.score * 100).toFixed(0)}%`;
        top.appendChild(scoreEl);
        li.appendChild(top);

        const p = document.createElement("p");
        p.textContent = (m.reasons || []).join("; ") || "Potential match identified.";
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
