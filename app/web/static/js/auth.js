const metaEl = document.querySelector('meta[name="firebase-config"]');
const firebaseConfig = metaEl ? JSON.parse(metaEl.getAttribute("content") || "{}") : {};

const userLabel = document.getElementById("auth-user-label");
const brandLink = document.getElementById("brand-link");
const profileChip = document.getElementById("auth-profile-chip");
const avatarImg = document.getElementById("auth-avatar-img");
const avatarFallback = document.getElementById("auth-avatar-fallback");
const profileName = document.getElementById("auth-profile-name");
const signInBtn = document.getElementById("auth-signin-btn");
const demoFinderBtn = document.getElementById("auth-demo-finder-btn");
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

let demoToken = sessionStorage.getItem("lf_demo_token");
let demoUid = sessionStorage.getItem("lf_demo_uid");

function startDemoSession(uid, token, email) {
  sessionStorage.setItem("lf_demo_token", token);
  sessionStorage.setItem("lf_demo_uid", uid);
  demoToken = token;
  demoUid = uid;
  updateAuthUI({
    uid,
    email,
    displayName: uid === "demo-owner" ? "Demo Owner" : "Demo Finder",
    photoURL: null,
    getIdToken: async () => token,
  });
}

export function onAuthReady(callback) {
  authListeners.add(callback);
  if (currentUser !== null) callback(currentUser);
}

export function getCurrentUid() {
  return currentUser ? currentUser.uid : null;
}

export async function getFreshToken() {
  if (demoToken) return demoToken;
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
  if (!firebaseConfig.apiKey || firebaseConfig.demoMode) {
    if (demoFinderBtn) {
      demoFinderBtn.classList.remove("hidden");
      demoFinderBtn.addEventListener("click", () => {
        const nextIsFinder = demoUid !== "demo-finder";
        startDemoSession(
          nextIsFinder ? "demo-finder" : "demo-owner",
          nextIsFinder ? "demo-finder-token" : "demo-owner-token",
          nextIsFinder ? "finder@demo.local" : "owner@demo.local"
        );
        demoFinderBtn.textContent = nextIsFinder ? "Switch to Owner" : "Switch to Finder";
      });
    }
    if (demoToken && demoUid) {
      startDemoSession(
        demoUid,
        demoToken,
        demoUid === "demo-owner" ? "owner@demo.local" : "finder@demo.local"
      );
      if (demoFinderBtn) {
        demoFinderBtn.textContent =
          demoUid === "demo-finder" ? "Switch to Owner" : "Switch to Finder";
      }
    } else if (userLabel) {
      userLabel.textContent = "Demo mode available (no Firebase key)";
    }
    document.querySelectorAll(".js-signin-trigger").forEach((btn) => {
      btn.textContent = "Try Demo (Owner)";
      btn.addEventListener("click", () =>
        startDemoSession("demo-owner", "demo-owner-token", "owner@demo.local")
      );
    });
    if (signOutBtn) {
      signOutBtn.addEventListener("click", () => {
        sessionStorage.removeItem("lf_demo_token");
        sessionStorage.removeItem("lf_demo_uid");
        demoToken = null;
        demoUid = null;
        updateAuthUI(null);
      });
    }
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
