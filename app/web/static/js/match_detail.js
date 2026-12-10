import { apiFetch, getCurrentUid, onAuthReady } from "/static/js/auth.js";

const root = document.getElementById("match-root");
const matchId = root ? root.dataset.matchId : "";
const summaryEl = document.getElementById("match-summary");
const statusBanner = document.getElementById("match-status-banner");

const verifySection = document.getElementById("verification-section");
const verifyMeta = document.getElementById("verification-meta");
const startVerifyBtn = document.getElementById("start-verification-btn");
const verifyForm = document.getElementById("verification-form");
const verifyQuestionsEl = document.getElementById("verification-questions");
const verifyResultEl = document.getElementById("verification-result");

const photosSection = document.getElementById("photos-section");
const photosGrid = document.getElementById("verified-photos");

const handoverSection = document.getElementById("handover-section");
const handoverDetails = document.getElementById("handover-details");
const proposeForm = document.getElementById("handover-propose-form");
const confirmBtn = document.getElementById("confirm-handover-btn");
const recoveredBtn = document.getElementById("mark-recovered-btn");

async function loadVerifiedPhoto(reportId) {
  if (!photosGrid || !photosSection) return;
  photosGrid.textContent = "";
  const resp = await apiFetch(`/api/reports/${encodeURIComponent(reportId)}/images/0`);
  if (!resp.ok) return;
  const blob = await resp.blob();
  const card = document.createElement("div");
  card.className = "preview-card";
  const img = document.createElement("img");
  img.src = URL.createObjectURL(blob);
  img.alt = "Verified found item photo";
  card.appendChild(img);
  photosGrid.appendChild(card);
  photosSection.classList.remove("hidden");
}

async function refreshMatch() {
  if (!matchId || !summaryEl) return;
  const resp = await apiFetch(`/api/matches/${encodeURIComponent(matchId)}`);
  if (!resp.ok) {
    if (statusBanner) {
      statusBanner.textContent = "Unable to load match details.";
      statusBanner.className = "status-banner status-err";
    }
    return;
  }

  const data = await resp.json();
  const m = data.match;
  const uid = getCurrentUid();

  summaryEl.textContent = "";
  const statusP = document.createElement("p");
  statusP.textContent = `Status: ${m.status} · Final Score: ${(m.score * 100).toFixed(0)}%`;
  summaryEl.appendChild(statusP);

  if (data.found_report) {
    const foundP = document.createElement("p");
    foundP.textContent = `Found item: ${data.found_report.title} (${data.found_report.location_label})`;
    summaryEl.appendChild(foundP);
  }

  const isOwner = uid === m.lost_owner_uid;
  const isFinder = uid === m.found_owner_uid;

  if (verifySection && isOwner && (m.status === "proposed" || m.status === "verifying")) {
    verifySection.classList.remove("hidden");
    if (verifyMeta) verifyMeta.textContent = `Attempts used: ${m.attempts_used} of 3`;
  } else if (verifySection) {
    verifySection.classList.add("hidden");
  }

  if (["verified", "handover_proposed", "handover_confirmed", "recovered"].includes(m.status)) {
    await loadVerifiedPhoto(m.found_id);
    if (handoverSection) handoverSection.classList.remove("hidden");
    if (handoverDetails) {
      handoverDetails.textContent = data.handover
        ? `Place: ${data.handover.proposed_place} · Time: ${new Date(data.handover.proposed_time).toLocaleString()} · Confirmed: ${data.handover.confirmed}`
        : "Waiting for finder to propose handover place and time.";
    }
    if (proposeForm) proposeForm.classList.toggle("hidden", !(isFinder && m.status === "verified"));
    if (confirmBtn) confirmBtn.classList.toggle("hidden", !(isOwner && m.status === "handover_proposed"));
    if (recoveredBtn) recoveredBtn.classList.toggle("hidden", m.status !== "handover_confirmed");
  }
}

async function withButtonLock(btn, fn) {
  if (btn) btn.disabled = true;
  try {
    await fn();
  } finally {
    if (btn) btn.disabled = false;
  }
}

if (startVerifyBtn) {
  startVerifyBtn.addEventListener("click", () =>
    withButtonLock(startVerifyBtn, async () => {
      const resp = await apiFetch(`/api/matches/${encodeURIComponent(matchId)}/verification/start`, {
        method: "POST",
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (verifyResultEl) {
          verifyResultEl.textContent = data.detail || "Unable to start verification.";
          verifyResultEl.className = "status-banner status-err";
        }
        return;
      }
      if (!verifyQuestionsEl || !verifyForm) return;
      verifyQuestionsEl.textContent = "";
      data.questions.forEach((q, idx) => {
        const group = document.createElement("div");
        group.className = "form-group";
        const label = document.createElement("label");
        const inputId = `verify-q-${idx}`;
        label.setAttribute("for", inputId);
        label.textContent = `Question ${idx + 1}: ${q.question}`;
        const input = document.createElement("input");
        input.type = "text";
        input.id = inputId;
        input.required = true;
        group.appendChild(label);
        group.appendChild(input);
        verifyQuestionsEl.appendChild(group);
      });
      verifyForm.classList.remove("hidden");
    })
  );
}

if (verifyForm) {
  verifyForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const submitBtn = verifyForm.querySelector('button[type="submit"]');
    withButtonLock(submitBtn, async () => {
      const answers = [0, 1, 2].map((i) => document.getElementById(`verify-q-${i}`).value.trim());
      if (answers.some((a) => !a)) {
        if (verifyResultEl) {
          verifyResultEl.textContent = "Please answer all 3 verification questions.";
          verifyResultEl.className = "status-banner status-err";
        }
        return;
      }
      const resp = await apiFetch(`/api/matches/${encodeURIComponent(matchId)}/verification/answer`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (verifyResultEl) {
          verifyResultEl.textContent = data.detail || "Unable to submit verification answers.";
          verifyResultEl.className = "status-banner status-err";
        }
        return;
      }
      if (verifyResultEl) {
        verifyResultEl.textContent = data.passed
          ? "Verification passed! Item photos unlocked."
          : `Verification failed (${data.attempts_left} attempt(s) left).`;
        verifyResultEl.className = data.passed
          ? "status-banner status-ok"
          : "status-banner status-err";
      }
      await refreshMatch();
    });
  });
}

if (proposeForm) {
  proposeForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const placeErr = document.getElementById("handover-place-error");
    const timeErr = document.getElementById("handover-time-error");
    if (placeErr) placeErr.textContent = "";
    if (timeErr) timeErr.textContent = "";

    const place = document.getElementById("proposed_place").value.trim();
    const timeVal = document.getElementById("proposed_time").value;
    let valid = true;
    if (place.length < 2) {
      if (placeErr) placeErr.textContent = "Handover place must be at least 2 characters.";
      valid = false;
    }
    if (!timeVal) {
      if (timeErr) timeErr.textContent = "Handover date and time are required.";
      valid = false;
    }
    if (!valid) return;

    const proposeBtn = document.getElementById("propose-handover-btn");
    withButtonLock(proposeBtn, async () => {
      const resp = await apiFetch(`/api/matches/${encodeURIComponent(matchId)}/handover/propose`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          proposed_place: place,
          proposed_time: new Date(timeVal).toISOString(),
        }),
      });
      if (!resp.ok) {
        const errData = await resp.json();
        if (statusBanner) {
          statusBanner.textContent = errData.detail || "Could not propose handover.";
          statusBanner.className = "status-banner status-err";
        }
        return;
      }
      await refreshMatch();
    });
  });
}

if (confirmBtn) {
  confirmBtn.addEventListener("click", () =>
    withButtonLock(confirmBtn, async () => {
      const resp = await apiFetch(`/api/matches/${encodeURIComponent(matchId)}/handover/confirm`, {
        method: "POST",
      });
      if (!resp.ok && statusBanner) {
        const errData = await resp.json();
        statusBanner.textContent = errData.detail || "Could not confirm handover.";
        statusBanner.className = "status-banner status-err";
        return;
      }
      await refreshMatch();
    })
  );
}

if (recoveredBtn) {
  recoveredBtn.addEventListener("click", () =>
    withButtonLock(recoveredBtn, async () => {
      const resp = await apiFetch(`/api/matches/${encodeURIComponent(matchId)}/recovered`, {
        method: "POST",
      });
      if (!resp.ok && statusBanner) {
        const errData = await resp.json();
        statusBanner.textContent = errData.detail || "Could not mark item recovered.";
        statusBanner.className = "status-banner status-err";
        return;
      }
      await refreshMatch();
    })
  );
}

onAuthReady((user) => {
  if (user) refreshMatch();
});
