const metaEl = document.querySelector('meta[name="firebase-config"]');
const firebaseConfig = metaEl ? JSON.parse(metaEl.getAttribute("content") || "{}") : {};

const userLabel = document.getElementById("auth-user-label");
const signInBtn = document.getElementById("auth-signin-btn");
const signOutBtn = document.getElementById("auth-signout-btn");

let currentUser = null;
let authInstance = null;
const authListeners = new Set();

function updateAuthUI(user) {
  currentUser = user;
  if (userLabel) {
    userLabel.textContent = user ? `Signed in: ${user.email || user.uid}` : "Signed out";
  }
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
    const provider = new GoogleAuthProvider();

    onAuthStateChanged(authInstance, (user) => updateAuthUI(user));

    if (signInBtn) {
      signInBtn.addEventListener("click", async () => {
        try {
          await signInWithPopup(authInstance, provider);
        } catch (err) {
          if (userLabel) userLabel.textContent = `Sign-in error: ${err.code || err.message}`;
        }
      });
    }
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
