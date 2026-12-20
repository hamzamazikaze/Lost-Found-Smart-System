const views = document.querySelectorAll("[data-view]");
const loginForm = document.querySelector("#login-form");
const itemForm = document.querySelector("#item-form");
const myItemsEl = document.querySelector("#my-items");
const myStatusEl = document.querySelector("#my-status");
const statusEl = document.querySelector("#status");

const sessionName = document.querySelector("#session-name");
const authStatus = document.querySelector("#auth-status");
const authSubmit = document.querySelector("#auth-submit");
const authCopy = document.querySelector("#auth-copy");
const authEyebrow = document.querySelector("#auth-eyebrow");
const authModeButtons = document.querySelectorAll("[data-auth-mode]");
const appPageLinks = document.querySelectorAll("[data-app-page-link]");
const appPages = document.querySelectorAll("[data-app-page]");
const signupOnlyFields = document.querySelectorAll(".signup-only");


let authMode = "login";
let currentUser = null;
function setView(name) {
  views.forEach((view) => {
    view.classList.toggle("hidden", view.dataset.view !== name);
  });

  if (name === "app") {
    sessionName.textContent = currentUser
      ? `Signed in as ${currentUser.display_name}`
      : "Signed in";
    setAppPage("board");
  }

  if (name === "landing") {
    updateSessionLabels();
  }
}

function setAuthMode(mode) {
  authMode = mode;
  const isSignup = mode === "signup";
  authModeButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.authMode === mode);
  });
  signupOnlyFields.forEach((field) => {
    field.classList.toggle("hidden", !isSignup);
    const input = field.querySelector("input");
    if (input) input.required = isSignup;
  });

  document.querySelector("#login-title").textContent = isSignup ? "Create your account" : "Log in to Recovr";
  loginForm.password.autocomplete = isSignup ? "new-password" : "current-password";
  authEyebrow.textContent = isSignup ? "New account" : "Secure access";
  authCopy.textContent = isSignup
    ? "Create an account so Recovr can attach private ownership details to your reports."
    : "Log in with your Recovr account. Your session is verified by the server.";
  authSubmit.textContent = isSignup ? "Create account" : "Log in";
  setAuthStatus("");
}

function firstName() {
  return String(currentUser?.display_name || "there").trim().split(/\s+/)[0] || "there";
}

function updateSessionLabels(scope = document) {
  scope.querySelectorAll("[data-session-label]").forEach((button) => {
    if (!currentUser) {
      button.textContent = button.dataset.guestLabel;
      return;
    }

    if (button.dataset.sessionLabel === "nav") {
      button.textContent = `Hi, ${firstName()}`;
    } else if (button.dataset.sessionLabel === "match") {
      button.textContent = "Open app to match";
    } else {
      button.textContent = "Open app";
    }
  });
}

function setAppPage(pageName) {
  loadNotifications();
  appPages.forEach((page) => {
    page.classList.toggle("hidden", page.dataset.appPage !== pageName);
  });
  appPageLinks.forEach((link) => {
    link.classList.toggle(
      "active",
      link.dataset.appPageLink === pageName,
    );
  });

  if (pageName === "mine") {
    loadMyItems().catch((error) => setMyStatus(error.message, true));
  }
}

function setAuthStatus(message, error = false) {
  authStatus.textContent = message;
  authStatus.className = error ? "form-note error" : "form-note";
}

function requireSession() {
  if (currentUser) {

    return true;
  }

  setView("auth");
  return false;
}

function setStatus(message, error = false) {
  statusEl.textContent = message;
  statusEl.className = error ? "error" : "";
}

function setMyStatus(message, error = false) {
  myStatusEl.textContent = message;
  myStatusEl.className = error ? "error" : "";
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    ...options,
  });
  const payload = response.status === 204 ? null : await response.json();
  if (!response.ok) {
    const error = new Error(payload?.detail || "Request failed");
    error.status = response.status;
    throw error;
  }
  return payload;
}

async function refreshSession() {
  try {
    const payload = await fetchJson("/api/auth/me");
    currentUser = payload.user;
    updateSessionLabels();
    return currentUser;
  } catch {
    currentUser = null;
    updateSessionLabels();
    return null;
  }
}

async function loadMyItems() {
  if (!currentUser) return;

  setMyStatus("Loading your reports...");
  const user = currentUser;
  const payload = await fetchJson("/api/items/mine");
  if (currentUser !== user) return;
  const items = payload.items;

  if (!items.length) {
    myItemsEl.innerHTML = renderManageEmptyState();
    setMyStatus("You have not posted anything yet.");
    return;
  }

  setMyStatus(`${items.length} report${items.length === 1 ? "" : "s"} on your account`);
  myItemsEl.innerHTML = items.map(renderManageItem).join("");
}

function renderManageEmptyState() {
  return `
    <article class="empty-state">
      <h3>No reports yet.</h3>
      <p class="small">Choose New report to create your first lost or found report.</p>
    </article>
  `;
}

function renderItemImage(item) {
  return item.image_url
    ? `<img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)} photo" />`
    : `<div class="sketch-scene mini">
        <span class="sketch-sun"></span>
        <span class="sketch-line a"></span>
        <span class="sketch-line b"></span>
        <span class="sketch-object"></span>
      </div>`;
}

function categoryOptions(selectedCategory) {
  const categories = [
    ["electronics", "Electronics"],
    ["clothing", "Clothing"],
    ["id_cards", "ID/cards"],
    ["keys", "Keys"],
    ["bags", "Bags"],
    ["jewelry", "Jewelry"],
    ["other", "Other"],
  ];
  return categories
    .map(([value, label]) => `
      <option value="${value}" ${value === selectedCategory ? "selected" : ""}>${label}</option>
    `)
    .join("");
}

function renderManageItem(item) {
  return `
    <article class="manage-card" id="manage-${escapeHtml(item.id)}">
      <div>
        <div class="thumb">${renderItemImage(item)}</div>
        <div class="meta">
          <span class="pill">${escapeHtml(item.kind)}</span>
          <span class="pill">${escapeHtml(item.status)}</span>
          <span class="pill">${escapeHtml(item.category)}</span>
        </div>
      </div>
      <form class="manage-form" data-edit-id="${escapeHtml(item.id)}">
        <div class="two-column">
          <label>${item.kind === "found" ? "Contact shared on match" : "Private contact"}
            <input name="contact" required maxlength="160" value="${escapeHtml(item.contact || "")}" />
          </label>
          <label>
            Status
            <select name="status">
              <option value="open" ${item.status === "open" ? "selected" : ""}>Open</option>
              <option value="resolved" ${item.status === "resolved" ? "selected" : ""}>Resolved</option>
            </select>
          </label>
        </div>
        <label>
          Title
          <input name="title" value="${escapeHtml(item.title)}" required />
        </label>
        <div class="two-column">
          <label>
            Category
            <select name="category">${categoryOptions(item.category)}</select>
          </label>
          <label>
            Main color
            <input name="color" value="${escapeHtml(item.color)}" required />
          </label>
        </div>
        <label>
          Location
          <input name="location" value="${escapeHtml(item.location)}" required />
        </label>
        <div class="two-column">
          <label>
            Campus zone
            <input name="campus_zone" value="${escapeHtml(item.campus_zone || "other")}" required />
          </label>
          <label>
            Date lost/found
            <input name="event_date" type="date" value="${escapeHtml(item.event_date || "")}" required />
          </label>
        </div>
        <label>
          Details
          <textarea name="description">${escapeHtml(item.description)}</textarea>
        </label>
        <div class="manage-actions">
          <a class="report-link" target="_blank" rel="noopener" href="/api/items/${encodeURIComponent(item.id)}/report">View rapport</a>
          <button type="submit">Save changes</button>
          <button type="button" data-delete-id="${escapeHtml(item.id)}" class="danger-button">Delete</button>
        </div>
      </form>
    </article>
  `;
}

function wireLoginButtons(scope = document) {
  scope.querySelectorAll("[data-action='show-login']").forEach((button) => {
    button.addEventListener("click", () => {
      if (currentUser) {
        setView("app");
        return;
      }
      setAuthMode(button.dataset.sessionLabel === "cta" ? "signup" : "login");
      setView("auth");
    });
  });
}

wireLoginButtons();

appPageLinks.forEach((link) => {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    setAppPage(link.dataset.appPageLink);
    const target = document.querySelector(link.getAttribute("href"));
    if (target && link.dataset.appPageLink === "board") {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });
});

document.querySelectorAll("[data-action='show-landing']").forEach((button) => {
  button.addEventListener("click", () => setView("landing"));
});

authModeButtons.forEach((button) => {
  button.addEventListener("click", () => setAuthMode(button.dataset.authMode));
});

document.querySelectorAll("[data-action='logout']").forEach((button) => {
  button.addEventListener("click", async () => {
    try {
      await fetchJson("/api/auth/logout", { method: "POST" });
    } finally {
      currentUser = null;
      notifications.replaceChildren();
      document.querySelector("#alert-count").textContent = "0";
      setStatus("");
      setMyStatus("");
      myItemsEl.replaceChildren();
      itemForm.reset();
      syncContact();

      updateSessionLabels();
      setView("landing");
    }
  });
});

document.querySelectorAll("[data-action='refresh-mine']").forEach((button) => {
  button.addEventListener("click", () => {
    loadMyItems().catch((error) => setMyStatus(error.message, true));
  });
});

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  setAuthStatus(authMode === "signup" ? "Creating account..." : "Checking credentials...");

  try {
    const endpoint = authMode === "signup" ? "/api/auth/signup" : "/api/auth/login";
    const payload = await fetchJson(endpoint, {
      method: "POST",
      body: new FormData(loginForm),
    });
    currentUser = payload.user;
    updateSessionLabels();

    loginForm.reset();
    setAuthMode("login");
    setView("app");
  } catch (error) {
    if (error.status === 401 && authMode === "login") {
      setAuthStatus("Check your email and password. If you deleted your account, choose Create account first.", true);
      return;
    }
    if (error.status === 409 && authMode === "signup") {
      setAuthMode("login");
      loginForm.password.value = "";
      loginForm.password.focus();
      setAuthStatus("This account already exists. Enter your original password to log in.", true);
      return;
    }
    setAuthStatus(error.message, true);
  }
});

const uploadPhoto = document.querySelector("#upload-photo");
const cameraPhoto = document.querySelector("#camera-photo");
const preview = document.querySelector("#photo-preview");
const photoName = document.querySelector("#photo-name");
let previewUrl;
let selectedPhoto;

function updatePhoto(file) {
  selectedPhoto = file;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  preview.removeAttribute("src");
  preview.hidden = !file;
  photoName.textContent = file?.name || "";
  uploadPhoto.required = !file;
  if (file) {
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
  }
}

document.querySelector("#choose-photo").addEventListener("click", () => uploadPhoto.click());
const cameraDialog = document.querySelector("#camera-dialog");
const liveVideo = document.querySelector("#camera-live");
const shoot = document.querySelector("#camera-shoot");
const cameraMessage = document.querySelector("#camera-message");
const nativeCamera = document.querySelector("#camera-native");
let cameraRequest = 0;

function stopStream(stream) {
  stream?.getTracks().forEach(track => track.stop());
}

function releaseCamera() {
  cameraRequest++;
  stopStream(liveVideo.srcObject);
  liveVideo.srcObject = null;
  liveVideo.hidden = true;
  shoot.disabled = true;
}

function closeCamera() {
  releaseCamera();
  if (cameraDialog.open) cameraDialog.close();
}

function cameraError(error) {
  releaseCamera();
  const messages = {
    NotAllowedError: "Camera access blocked. Allow Camera in site settings, then try again.",
    NotFoundError: "No camera detected. Connect a camera or upload a photo.",
    NotReadableError: "Camera busy. Close other camera apps and try again.",
  };
  cameraMessage.textContent = messages[error.name] ||
    "Camera unavailable here. Open the HTTPS link in Chrome or Safari, or upload a photo.";
  nativeCamera.hidden = false;
}

document.querySelector("#take-photo").addEventListener("click", async () => {
  const request = ++cameraRequest;
  cameraMessage.textContent = "Allow camera access to start the preview.";
  nativeCamera.hidden = true;
  cameraDialog.showModal();
  if (!navigator.mediaDevices?.getUserMedia) {
    cameraError({ name: "Unsupported" });
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: "environment" }, width: { ideal: 1920 } },
      audio: false,
    });
    if (request !== cameraRequest) return stopStream(stream);
    liveVideo.srcObject = stream;
    liveVideo.hidden = false;
    liveVideo.muted = true;
    await liveVideo.play();
    if (request !== cameraRequest) return;
    cameraMessage.textContent = "Center the item, then tap Capture.";
    shoot.disabled = false;
  } catch (error) {
    if (request === cameraRequest) cameraError(error);
  }
});

shoot.addEventListener("click", () => {
  const request = cameraRequest;
  const canvas = document.createElement("canvas");
  canvas.width = liveVideo.videoWidth;
  canvas.height = liveVideo.videoHeight;
  if (!canvas.width || !canvas.height) {
    cameraMessage.textContent = "Waiting for the camera. Try Capture again.";
    return;
  }
  shoot.disabled = true;
  canvas.getContext("2d").drawImage(liveVideo, 0, 0);
  canvas.toBlob(blob => {
    if (request !== cameraRequest) return;
    if (!blob) return cameraError({ name: "CaptureFailed" });
    uploadPhoto.value = "";
    cameraPhoto.value = "";
    updatePhoto(new File([blob], "camera.jpg", { type: "image/jpeg" }));
    closeCamera();
  }, "image/jpeg", 0.92);
});

document.querySelector("#camera-cancel").addEventListener("click", closeCamera);
cameraDialog.addEventListener("cancel", closeCamera);
nativeCamera.addEventListener("click", () => {
  closeCamera();
  cameraPhoto.click();
});
window.addEventListener("pagehide", closeCamera);
document.addEventListener("visibilitychange", () => {
  if (document.hidden && cameraDialog.open) closeCamera();
});

for (const input of [uploadPhoto, cameraPhoto]) {
  input.addEventListener("change", () => {
    if (input.files.length) {
      const other = input === uploadPhoto ? cameraPhoto : uploadPhoto;
      other.value = "";
    }
    updatePhoto(uploadPhoto.files[0] || cameraPhoto.files[0]);
  });
}
itemForm.addEventListener("reset", () => updatePhoto(null));
uploadPhoto.addEventListener("invalid", () => {
  photoName.textContent = "Upload a photo or take one with your camera.";
});

itemForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!requireSession()) return;
  setStatus("Saving report and checking for matches...");

  try {
    const data = new FormData(itemForm);
    if (selectedPhoto) data.set("image", selectedPhoto);
    await fetchJson("/api/items", {
      method: "POST",
      body: data,
    });
    itemForm.reset();
    syncContact();
    setStatus("Saved privately in My reports.");
    await loadNotifications();
  } catch (error) {
    setStatus(error.message, true);
  }
});

myItemsEl.addEventListener("submit", async (event) => {
  const form = event.target.closest("[data-edit-id]");
  if (!form) return;

  event.preventDefault();
  setMyStatus("Saving changes...");

  try {
    await fetchJson(`/api/items/${form.dataset.editId}`, {
      method: "PATCH",
      body: new FormData(form),
    });
    setMyStatus("Report updated.");
    await loadMyItems();
    await loadNotifications();
  } catch (error) {
    setMyStatus(error.message, true);
  }
});

myItemsEl.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-delete-id]");
  if (!button) return;

  const confirmed = window.confirm("Delete this report from Recovr?");
  if (!confirmed) return;

  setMyStatus("Deleting report...");
  try {
    await fetchJson(`/api/items/${button.dataset.deleteId}`, {
      method: "DELETE",
    });
    setMyStatus("Report deleted.");
    await loadMyItems();
    await loadNotifications();
  } catch (error) {
    setMyStatus(error.message, true);
  }
});

const notifications = document.querySelector("#alert-list");
let requestId = 0;

async function loadNotifications() {
  if (!currentUser) return;
  const user = currentUser;
  const id = ++requestId;
  try {
    const data = await fetchJson("/api/notifications");
    if (currentUser !== user || id !== requestId) return;
    const alerts = data.notifications;
    document.querySelector("#alert-count").textContent = alerts.length;
    const html = alerts.map(({ title, finder, contact, lost_id, found_id, score }) => `
      <article>
        <h3>${escapeHtml(title)}
          ${Number.isFinite(score) ? `<span class="pill">${(score * 100).toFixed(2)}% match</span>` : ""}
        </h3>
        <p>Your item may have been found by <strong>${escapeHtml(finder)}</strong>.</p>
        <p>Contact: <bdi>${escapeHtml(contact)}</bdi></p>
        <a class="report-link" target="_blank" rel="noopener"
           href="/api/items/${encodeURIComponent(lost_id)}/report?found_id=${encodeURIComponent(found_id)}">View rapport</a>
      </article>`).join("") || "<p>No matches yet. We’ll notify you here when a found item matches your lost report.</p>";
    if (notifications.innerHTML !== html) notifications.innerHTML = html;
  } catch {
    if (id === requestId && currentUser === user) {
      notifications.textContent = "Could not refresh notifications.";
      document.querySelector("#alert-count").textContent = "–";
    }
  }
}

function syncContact() {
  document.querySelector("#contact-note").textContent = itemForm.elements.kind.value === "found"
    ? "Your name and contact will be shared with people whose lost reports match."
    : "Your contact stays private. Check Notifications for the finder’s details.";
}
itemForm.addEventListener("change", syncContact);
syncContact();
setInterval(() => {
  if (!document.hidden && currentUser) loadNotifications();
}, 20000);

setAuthMode("login");
refreshSession().finally(() => setView(currentUser ? "app" : "landing"));
