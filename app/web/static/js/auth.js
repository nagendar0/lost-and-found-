const metaEl = document.querySelector('meta[name="firebase-config"]');
const firebaseConfig = metaEl ? JSON.parse(metaEl.getAttribute("content") || "{}") : {};

const userLabel = document.getElementById("auth-user-label");
const brandLink = document.getElementById("brand-link");
const profileChip = document.getElementById("auth-profile-chip");
const avatarImg = document.getElementById("auth-avatar-img");
const avatarFallback = document.getElementById("auth-avatar-fallback");
const profileName = document.getElementById("auth-profile-name");
const signInBtn = document.getElementById("auth-signin-btn");
const signOutBtn = document.getElementById("auth-signout-btn");

let currentUser = null;
let authInstance = null;
let authProvider = null;
const authListeners = new Set();

function updateProfileChip(user) {
  if (!profileChip) return;
  if (!user) {
    profileChip.classList.add("hidden");
    return;
  }
  const label = user.displayName || user.email || "User";
  if (profileName) profileName.textContent = label;

  if (user.photoURL && avatarImg) {
    avatarImg.src = user.photoURL;
    avatarImg.alt = `${label} profile picture`;
    avatarImg.classList.remove("hidden");
    if (avatarFallback) avatarFallback.classList.add("hidden");
  } else if (avatarFallback) {
    avatarFallback.textContent = label.charAt(0).toUpperCase();
    avatarFallback.classList.remove("hidden");
    if (avatarImg) avatarImg.classList.add("hidden");
  }
  profileChip.classList.remove("hidden");
}

function updateAuthUI(user) {
  currentUser = user;
  const pageId = document.body ? document.body.dataset.page : "";
  if (user && pageId === "landing") {
    window.location.replace("/dashboard");
    return;
  }

  if (userLabel) {
    userLabel.textContent = user ? `Signed in: ${user.email || user.uid}` : "Signed out";
  }
  if (brandLink) {
    brandLink.setAttribute("href", user ? "/dashboard" : "/");
  }
  document.querySelectorAll("[data-nav]").forEach((link) => {
    const isCurrent = link.getAttribute("data-nav") === pageId;
    if (isCurrent) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });
  updateProfileChip(user);

  if (signInBtn) signInBtn.classList.toggle("hidden", Boolean(user));
  if (signOutBtn) signOutBtn.classList.toggle("hidden", !user);

  document.querySelectorAll(".requires-auth").forEach((el) => {
    el.classList.toggle("hidden", !user);
  });
  document.querySelectorAll(".signed-out-only").forEach((el) => {
    el.classList.toggle("hidden", Boolean(user));
  });

  authListeners.forEach((cb) => cb(user));
}

export function onAuthReady(callback) {
  authListeners.add(callback);
  if (currentUser !== null) callback(currentUser);
}

export function getCurrentUid() {
  return currentUser ? currentUser.uid : null;
}

export async function getFreshToken() {
  if (!currentUser) throw new Error("User is not signed in.");
  return currentUser.getIdToken();
}

export async function apiFetch(url, options = {}) {
  const token = await getFreshToken();
  const headers = new Headers(options.headers || {});
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...options, headers });
}

async function triggerSignIn() {
  if (!authInstance || !authProvider) return;
  try {
    await signInWithPopupFn(authInstance, authProvider);
  } catch (err) {
    if (userLabel) userLabel.textContent = `Sign-in error: ${err.code || err.message}`;
  }
}

let signInWithPopupFn = null;

async function initFirebase() {
  if (!firebaseConfig.apiKey) {
    if (userLabel) userLabel.textContent = "Firebase config not set";
    return;
  }

  try {
    const { initializeApp } = await import(
      "https://www.gstatic.com/firebasejs/11.0.2/firebase-app.js"
    );
    const {
      getAuth,
      GoogleAuthProvider,
      onAuthStateChanged,
      signInWithPopup,
      signOut,
    } = await import("https://www.gstatic.com/firebasejs/11.0.2/firebase-auth.js");

    const app = initializeApp(firebaseConfig);
    authInstance = getAuth(app);
    authProvider = new GoogleAuthProvider();
    signInWithPopupFn = signInWithPopup;

    onAuthStateChanged(authInstance, (user) => updateAuthUI(user));

    document.querySelectorAll(".js-signin-trigger").forEach((btn) => {
      btn.addEventListener("click", triggerSignIn);
    });

    if (signOutBtn) {
      signOutBtn.addEventListener("click", async () => {
        try {
          await signOut(authInstance);
        } catch (err) {
          if (userLabel) userLabel.textContent = `Sign-out error: ${err.code || err.message}`;
        }
      });
    }
  } catch (err) {
    if (userLabel) userLabel.textContent = `Auth init error: ${err.message}`;
  }
}

initFirebase();
