import { apiFetch } from "/static/js/auth.js";

const form = document.getElementById("report-form");
const privateGroup = document.getElementById("private-details-group");
const imagesInput = document.getElementById("images");
const previewsEl = document.getElementById("image-previews");
const statusEl = document.getElementById("report-status");

function setFieldError(id, msg) {
  const el = document.getElementById(id);
  if (el) el.textContent = msg;
}

function togglePrivateDetails() {
  const checked = document.querySelector('input[name="type"]:checked');
  const isFound = checked && checked.value === "found";
  if (privateGroup) privateGroup.classList.toggle("hidden", !isFound);
}

document.querySelectorAll('input[name="type"]').forEach((radio) => {
  radio.addEventListener("change", togglePrivateDetails);
});
togglePrivateDetails();

if (imagesInput && previewsEl) {
  imagesInput.addEventListener("change", () => {
    previewsEl.textContent = "";
    setFieldError("images-error", "");
    const files = Array.from(imagesInput.files || []);
    if (files.length > 3) {
      setFieldError("images-error", "Please select at most 3 images.");
      return;
    }

    files.forEach((file, idx) => {
      const card = document.createElement("div");
      card.className = "preview-card";

      const img = document.createElement("img");
      img.src = URL.createObjectURL(file);
      img.alt = `Preview of uploaded item photo ${idx + 1}`;
      card.appendChild(img);

      const label = document.createElement("label");
      const altId = `alt-text-${idx}`;
      label.setAttribute("for", altId);
      label.textContent = `Photo ${idx + 1} alt text`;
      card.appendChild(label);

      const input = document.createElement("input");
      input.type = "text";
      input.id = altId;
      input.name = `alt_text_${idx}`;
      input.placeholder = "Describe this photo";
      input.addEventListener("input", () => {
        img.alt = input.value.trim() || `Preview of uploaded item photo ${idx + 1}`;
      });
      card.appendChild(input);

      previewsEl.appendChild(card);
    });
  });
}

if (form) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    ["title-error", "description-error", "label-error", "time-error", "images-error"].forEach(
      (id) => setFieldError(id, "")
    );
    if (statusEl) {
      statusEl.textContent = "";
      statusEl.className = "status-banner";
    }

    const title = document.getElementById("title").value.trim();
    const description = document.getElementById("description").value.trim();
    const label = document.getElementById("label").value.trim();
    const eventTimeVal = document.getElementById("event_time").value;

    let valid = true;
    if (title.length < 2) {
      setFieldError("title-error", "Title must be at least 2 characters.");
      valid = false;
    }
    if (description.length < 5) {
      setFieldError("description-error", "Description must be at least 5 characters.");
      valid = false;
    }
    if (!label) {
      setFieldError("label-error", "Location name is required.");
      valid = false;
    }
    if (!eventTimeVal) {
      setFieldError("time-error", "Date and time are required.");
      valid = false;
    }
    const files = Array.from((imagesInput && imagesInput.files) || []);
    if (files.length > 3) {
      setFieldError("images-error", "At most 3 images are allowed.");
      valid = false;
    }
    if (!valid) return;

    const formData = new FormData(form);
    formData.set("event_time", new Date(eventTimeVal).toISOString());

    try {
      const resp = await apiFetch("/api/reports", { method: "POST", body: formData });
      const data = await resp.json();
      if (!resp.ok) {
        if (statusEl) {
          statusEl.textContent = data.detail ? JSON.stringify(data.detail) : "Failed to submit report.";
          statusEl.className = "status-banner status-err";
        }
        return;
      }
      if (statusEl) {
        statusEl.textContent = `Report accepted (${data.id}). Autonomous matching started.`;
        statusEl.className = "status-banner status-ok";
      }
      form.reset();
      if (previewsEl) previewsEl.textContent = "";
      togglePrivateDetails();
    } catch (err) {
      if (statusEl) {
        statusEl.textContent = `Error: ${err.message}`;
        statusEl.className = "status-banner status-err";
      }
    }
  });
}
