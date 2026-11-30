import { get, post } from "../api.js";
import { h, field, toast } from "../dom.js";
import { state } from "../state.js";

function authForm(title, fields, submitLabel, onSubmit) {
  const error = h("p", { class: "error", role: "alert" });
  const form = h("form", { class: "form", novalidate: true }, ...fields, error,
    h("button", { class: "btn primary", type: "submit" }, submitLabel));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    try { await onSubmit(new FormData(form)); } catch (e) { error.textContent = e.message; }
  });
  return h("div", { class: "card stack" }, h("h1", null, title), form);
}

const input = (name, type = "text", extra = {}) => h("input", { name, type, required: true, ...extra });

export async function login({ navigate }) {
  const card = authForm("Sign in to Eco", [
    field("Username or email", input("identifier", "text", { autocomplete: "username" }), "li-id"),
    field("Password", input("password", "password", { autocomplete: "current-password" }), "li-pw"),
  ], "Sign in", async (data) => {
    const result = await post("/auth/login", { identifier: data.get("identifier"), password: data.get("password") });
    state.user = result.user;
    navigate("");
  });
  return h("div", { class: "stack" }, card,
    h("p", null, h("a", { href: "#/register" }, "Create an Eco ID"), " · ", h("a", { href: "#/recover" }, "Forgot your password?")));
}

export async function register({ navigate }) {
  const card = authForm("Create your Eco ID", [
    field("Username", input("username", "text", { autocomplete: "username", minlength: 3, maxlength: 32 }), "rg-u"),
    field("Email address (for account verification and recovery)", input("email", "email", { autocomplete: "email" }), "rg-e"),
    field("Display name (optional)", h("input", { name: "display_name", maxlength: 64 }), "rg-d"),
    field("Password (10 characters or more)", input("password", "password", { autocomplete: "new-password", minlength: 10 }), "rg-p"),
  ], "Create Eco ID", async (data) => {
    const result = await post("/auth/register", {
      username: data.get("username"), email: data.get("email"),
      display_name: data.get("display_name") || null, password: data.get("password") });
    state.user = result.user;
    toast("Account created. Check your inbox to verify your email address.");
    navigate("settings");
  });
  return h("div", { class: "stack" }, card, h("p", null, h("a", { href: "#/login" }, "I already have an Eco ID")));
}

export async function recover() {
  const card = authForm("Recover your account", [
    field("Username or email", input("identifier"), "rc-id"),
  ], "Send recovery link", async (data) => {
    const result = await post("/auth/recovery/request", { identifier: data.get("identifier") });
    toast(result.detail);
  });
  return h("div", { class: "stack" }, card, h("p", { class: "muted" },
    "Password recovery is available only for verified email addresses. The server must have SMTP configured to deliver recovery messages."));
}

export async function reset({ query, navigate }) {
  const token = query.get("token");
  if (!token) return h("p", { class: "error" }, "This recovery link is incomplete.");
  return authForm("Choose a new password", [
    field("New password (10 characters or more)", input("password", "password", { autocomplete: "new-password", minlength: 10 }), "rs-p"),
  ], "Save password", async (data) => {
    await post("/auth/recovery/confirm", { token, new_password: data.get("password") });
    toast("Password updated. Sign in with your new password.");
    navigate("login");
  });
}

export async function verifyEmail({ query }) {
  const token = query.get("token");
  if (!token) return h("div", { class: "card stack" },
    h("h1", null, "Email verification"),
    h("p", { class: "error" }, "This verification link is incomplete."));
  try {
    const result = await post("/auth/email-verification/confirm", { token });
    const matchesSignedInAccount = state.user
      && (state.user.email === result.email || state.user.pending_email === result.email);
    if (matchesSignedInAccount) {
      try { state.user = await get("/me"); } catch { /* Session may have expired. */ }
    }
    return h("div", { class: "card stack" },
      h("h1", null, "Email verified"),
      h("p", null, result.detail),
      matchesSignedInAccount
        ? h("a", { class: "btn primary", href: "#/settings" }, "Return to settings")
        : h("a", { class: "btn primary", href: "#/login" }, "Sign in"));
  } catch (error) {
    return h("div", { class: "card stack" },
      h("h1", null, "Email verification"),
      h("p", { class: "error", role: "alert" }, error.message),
      h("a", { href: "#/login" }, "Sign in"));
  }
}
\n