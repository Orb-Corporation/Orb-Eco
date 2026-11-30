import { get } from "./api.js";
import { h, toast } from "./dom.js";
import { state, applyTheme } from "./state.js";
import { login, register, recover, reset, verifyEmail } from "./views/auth.js";
import { home } from "./views/home.js";
import { storeList, storeDetail } from "./views/store.js";
import { workspace, applications, settings, adminReview } from "./views/workspace.js";
import { surprise } from "./views/surprise.js";

const NAV = [["", "Home"], ["store", "Store"], ["workspace", "Workspace"], ["applications", "Apps"], ["settings", "Settings"]];
const PRIVATE = new Set(["workspace", "applications", "settings", "admin"]);

const routes = [
  [/^$/, home], [/^store$/, storeList], [/^store\/app\/([a-z0-9-]+)$/, storeDetail],
  [/^workspace$/, workspace], [/^applications$/, applications], [/^settings$/, settings], [/^admin$/, adminReview],
  [/^surprise$/, surprise], [/^login$/, login], [/^register$/, register],
  [/^recover$/, recover], [/^reset$/, reset], [/^verify-email$/, verifyEmail],
];

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, qs = ""] = raw.split("?");
  return { path, query: new URLSearchParams(qs) };
}

const navigate = (path) => { location.hash = `#/${path}`; };

function shell(content, path) {
  const top = path.split("/")[0];
  const navItems = [...NAV, ...(state.user?.is_admin ? [["admin", "Review"]] : [])];
  const nav = h("nav", { class: "nav", "aria-label": "Primary" },
    ...navItems.map(([p, text]) => h("a", { href: `#/${p}`, "aria-current": p === top ? "page" : null }, text)));
  const account = state.user
    ? h("button", { class: "btn small", onclick: async () => {
        try { await fetch("/api/auth/logout", { method: "POST", headers: { "X-Eco-Client": "web" } }); } finally { state.user = null; navigate(""); }
      } }, "Sign out")
    : h("a", { class: "btn small", href: "#/login" }, "Sign in");
  const verificationBanner = state.user && (!state.user.email_verified || state.user.pending_email)
    ? h("div", { class: "verification-banner", role: "status" },
        state.user.pending_email
          ? `Verify ${state.user.pending_email} to complete your email change. Your current address remains active.`
          : "Verify your email address to enable password recovery.",
        h("a", { href: "#/settings" }, "Manage email"))
    : null;
  return h("div", { class: "shell" },
    h("header", { class: "topbar" },
      h("a", { class: "brand", href: "#/", "aria-label": "Orb Eco home" },
        h("img", { class: "brand-icon", src: "/favicon.svg", alt: "" }),
        h("span", { class: "brand-word" },
          h("span", { class: "brand-orb" }, "Orb"),
          h("span", { class: "brand-eco" }, "Eco"))),
      nav,
      h("a", { class: "btn orb small", href: "#/surprise" }, "Discover apps"),
      account),
    verificationBanner,
    h("main", { id: "main", tabindex: "-1" }, content));
}

async function render() {
  const { path, query } = parseHash();
  const root = document.getElementById("app");
  if (PRIVATE.has(path) && !state.user) { navigate("login"); return; }
  if (path === "admin" && !state.user?.is_admin) { navigate(""); return; }
  const match = routes.map(([re, view]) => [re.exec(path), view]).find(([m]) => m);
  let content;
  try {
    content = match
      ? await match[1]({ params: { id: match[0][1] }, query, navigate, render })
      : h("p", null, "That page does not exist.");
  } catch (e) {
    content = h("div", { class: "card" }, h("p", { class: "error" }, e.status === 401 ? "Your session has ended. Sign in again." : e.message));
    if (e.status === 401) state.user = null;
  }
  root.replaceChildren(shell(content, path));
  document.title = path.startsWith("store") ? "Store · Orb Eco" :
    path === "workspace" ? "Workspace · Orb Eco" :
    path === "applications" ? "Applications · Orb Eco" :
    path === "settings" ? "Settings · Orb Eco" :
    path === "admin" ? "Submission review · Orb Eco" :
    path === "login" ? "Sign in · Orb Eco" :
    path === "register" ? "Create an Eco ID · Orb Eco" : "Orb Eco — One ecosystem";
  document.getElementById("main").focus({ preventScroll: true });
}

async function start() {
  try { applyTheme(localStorage.getItem("eco-theme") || "system"); } catch { /* storage unavailable */ }
  try {
    state.user = await get("/me");
    const prefs = await get("/workspace/preferences");
    applyTheme(prefs.theme);
  } catch { state.user = null; }
  window.addEventListener("hashchange", render);
  await render();
}

start().catch((e) => toast(e.message, "error"));
