import { apiFetch, onAuthReady } from "/static/js/auth.js";

const listEl = document.getElementById("notifications-list");
const statusEl = document.getElementById("notifications-status");

async function loadNotifications() {
  if (!listEl) return;
  const resp = await apiFetch("/api/notifications");
  if (!resp.ok) {
    if (statusEl) {
      statusEl.textContent = "Failed to load notifications.";
      statusEl.className = "status-banner status-err";
    }
    return;
  }

  const items = await resp.json();
  listEl.textContent = "";
  if (!items.length) {
    const li = document.createElement("li");
    li.className = "card-item";
    li.textContent = "No notifications yet.";
    listEl.appendChild(li);
    return;
  }

  items.forEach((n) => {
    const li = document.createElement("li");
    li.className = "card-item";

    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = n.read ? "Read" : "Unread";
    li.appendChild(badge);

    const p = document.createElement("p");
    p.textContent = `${n.message} (${new Date(n.created_at).toLocaleString()})`;
    li.appendChild(p);

    if (!n.read) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn btn-secondary";
      btn.textContent = "Mark as read";
      btn.addEventListener("click", async () => {
        await apiFetch(`/api/notifications/${encodeURIComponent(n.id)}/read`, { method: "POST" });
        await loadNotifications();
      });
      li.appendChild(btn);
    }

    listEl.appendChild(li);
  });
}

onAuthReady((user) => {
  if (user) loadNotifications();
});
