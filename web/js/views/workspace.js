import { get, put, del, post, patch } from "../api.js";
import { h, badges, toast, safeUrl } from "../dom.js";
import { openApp, removeApp } from "../actions.js";
import { applyTheme, state } from "../state.js";

export async function workspace({ render }) {
  const data = await get("/workspace");
  const byId = Object.fromEntries(data.apps.map((a) => [a.app.id, a]));
  const run = (fn) => async () => { try { await fn(); render(); } catch (e) { toast(e.message, "error"); } };
  const ids = data.apps.map((a) => a.app.id);

  const tile = (item, index) => h("article", { class: "card stack" },
    h("div", { class: "row between" }, h("h3", null, item.app.name),
      h("button", { class: "btn small", "aria-pressed": String(item.favorite),
        "aria-label": item.favorite ? `Unfavorite ${item.app.name}` : `Favorite ${item.app.name}`,
        onclick: run(() => (item.favorite ? del : put)(`/workspace/favorites/${item.app.id}`)) }, item.favorite ? "★ Favorite" : "☆ Favorite")),
    badges(item.app),
    item.app.published === false && h("p", { class: "muted" },
      "This app is no longer published. Remove it from the Apps page."),
    h("div", { class: "row" },
      h("button", { class: "btn primary small", disabled: item.app.published === false,
        onclick: run(() => openApp(item.app)) }, "Open"),
      h("button", { class: "btn small", disabled: index === 0, "aria-label": `Move ${item.app.name} earlier`,
        onclick: run(() => put("/workspace/order", { app_ids: move(ids, index, -1) })) }, "Move up"),
      h("button", { class: "btn small", disabled: index === ids.length - 1, "aria-label": `Move ${item.app.name} later`,
        onclick: run(() => put("/workspace/order", { app_ids: move(ids, index, 1) })) }, "Move down")));

  const layout = data.preferences.layout;
  const sections = [h("div", { class: "row between" }, h("h1", null, "Workspace"),
    h("button", { class: "btn small", onclick: run(() => put("/workspace/preferences",
      { ...data.preferences, layout: layout === "grid" ? "list" : "grid" })) }, layout === "grid" ? "Switch to list" : "Switch to grid"))];
  if (!data.apps.length) {
    sections.push(h("div", { class: "card" }, h("p", null, "Nothing here yet."),
      h("a", { class: "btn primary", href: "#/store" }, "Browse the store"), " ", h("a", { class: "btn orb", href: "#/surprise" }, "Surprise me")));
  } else {
    const favs = data.favorites.map((id) => byId[id]).filter(Boolean);
    const recent = data.recent.map((id) => byId[id]).filter(Boolean);
    if (favs.length) sections.push(h("h2", null, "Favorites"), h("div", { class: "chips" },
      ...favs.map((f) => h("button", { class: "chip", onclick: run(() => openApp(f.app)) }, f.app.name))));
    if (recent.length) sections.push(h("h2", null, "Recently opened"), h("div", { class: "chips" },
      ...recent.map((f) => h("button", { class: "chip", onclick: run(() => openApp(f.app)) }, f.app.name))));
    sections.push(h("h2", null, "All apps"), h("div", { class: layout === "grid" ? "grid" : "list" }, ...data.apps.map(tile)));
  }
  sections.push(h("h2", null, "Integration status"), h("p", { class: "muted" },
    "Whether Eco can actually talk to each Orb app. Without a registered adapter an app stays unconnected."),
    h("div", { class: "list" }, ...data.integrations.map((i) => h("div", { class: "card row between" },
      h("strong", null, i.name), h("span", { class: `badge ${i.state === "connected" ? "ok" : "warn"}` },
        i.state === "connected" ? "Connected" : i.state === "unhealthy" ? "Unhealthy" : "Not connected"),
      h("span", { class: "muted" }, i.detail)))));
  return h("div", { class: "stack" }, ...sections);
}

function move(ids, index, delta) {
  const next = ids.slice();
  [next[index], next[index + delta]] = [next[index + delta], next[index]];
  return next;
}

export async function applications({ render }) {
  const [apps, mine] = await Promise.all([get("/apps"), get("/submissions")]);
  const run = (fn) => async () => { try { await fn(); render(); } catch (e) { toast(e.message, "error"); } };

  const permissionEditor = (item) => {
    if (item.state !== "enabled") return h("span", { class: "muted" }, "External app");
    if (!item.app.permissions.length) return h("span", { class: "muted" }, "No permissions requested");
    const controls = item.app.permissions.map((scope, index) => {
      const id = `scope-${item.app.id}-${index}`;
      const checkbox = h("input", {
        id, type: "checkbox", checked: item.granted_scopes.includes(scope),
        "aria-label": scope
      });
      return { checkbox, label: h("label", { class: "scope-option", for: id }, checkbox, scope) };
    });
    const save = h("button", { class: "btn small", type: "button" }, "Save permissions");
    save.addEventListener("click", async () => {
      save.disabled = true;
      try {
        const scopes = controls.filter((entry) => entry.checkbox.checked).map((entry) =>
          entry.checkbox.getAttribute("aria-label"));
        await put(`/apps/${item.app.id}/grants`, { scopes });
        toast("Permissions saved.");
        render();
      } catch (err) {
        toast(err.message, "error");
      } finally {
        save.disabled = false;
      }
    });
    return h("details", { class: "permissions-editor" },
      h("summary", null, `Manage permissions (${item.granted_scopes.length}/${item.app.permissions.length})`),
      h("div", { class: "scope-options" }, ...controls.map((entry) => entry.label)),
      save);
  };

  const row = (item) => h("tr", null,
    h("td", null, h("a", { href: `#/store/app/${item.app.id}` }, item.app.name)),
    h("td", null, item.state === "enabled" ? "Integrated" : "External shortcut"),
    h("td", null, item.installed_version ? `v${item.installed_version}` : "Not managed by Eco"),
    h("td", null, item.granted_scopes.length ? item.granted_scopes.join(", ") : "None"),
    h("td", { class: "row" },
      item.update_available && h("button", { class: "btn small primary", onclick: run(() => post(`/apps/${item.app.id}/update`)) }, "Update"),
      permissionEditor(item),
      h("button", { class: "btn small danger", onclick: run(() => removeApp(item.app)) }, "Remove")));

  const table = apps.length
    ? h("div", { class: "table-wrap" }, h("table", null,
        h("thead", null, h("tr", null, ...["App", "Type", "Version", "Saved permission choices", "Actions"].map((t) => h("th", null, t)))),
        h("tbody", null, ...apps.map(row))))
    : h("p", null, "No applications yet. ", h("a", { href: "#/store" }, "Browse the store"), ".");

  const manifest = h("textarea", { id: "sub-m", spellcheck: "false", placeholder: '{"id": "my-app", "name": "My App", "version": "1.0.0", "availability": "external", "summary": "...", "publisher": "...", "launch_url": "https://..."}' });
  const error = h("p", { class: "error", role: "alert" });
  const form = h("form", { class: "stack" }, h("label", { for: "sub-m" }, "Application manifest (JSON)"), manifest, error,
    h("button", { class: "btn primary", type: "submit" }, "Submit for review"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault(); error.textContent = "";
    try { await post("/submissions", { manifest: JSON.parse(manifest.value) }); toast("Submitted. A reviewer must approve it before it appears in the store."); render(); }
    catch (err) { error.textContent = err.message; }
  });
  return h("div", { class: "stack" }, h("h1", null, "Applications"),
    h("p", { class: "notice" }, "Permission choices are stored by Eco, but runtime enforcement and cross-app authorization are not implemented yet. Do not treat these settings as a security boundary."), table,
    h("h2", null, "Submit an application"),
    h("p", { class: "muted" }, "Submissions are checked against the manifest rules and reviewed by a person. They never publish automatically and cannot mark themselves verified."),
    form,
    mine.length ? h("div", { class: "list" }, h("h2", null, "Your submissions"), ...mine.map((m) =>
      h("div", { class: "card row between" }, h("strong", null, m.app_id), h("span", { class: "badge" }, m.status), m.note && h("span", { class: "muted" }, m.note)))) : null);
}

export async function settings({ render, navigate }) {
  const [targets, prefs, sessions] = await Promise.all([
    get("/infra/targets"), get("/workspace/preferences"), get("/me/sessions")
  ]);
  const run = (fn, msg) => async (e) => {
    e && e.preventDefault();
    try { await fn(); if (msg) toast(msg); render(); } catch (err) { toast(err.message, "error"); }
  };
  const input = (id, props) => h("input", { id, ...props });
  const profile = h("form", { class: "form" },
    h("div", null, h("label", { for: "st-n" }, "Display name"), input("st-n", { value: state.user.display_name, maxlength: 64 })),
    h("button", { class: "btn primary", type: "submit" }, "Save profile"));
  profile.addEventListener("submit", run(async () => {
    state.user = await patch("/me", { display_name: profile.querySelector("#st-n").value });
  }, "Profile saved."));

  const emailStatus = state.user.pending_email
    ? `Pending verification: ${state.user.pending_email}. Your current address (${state.user.email}) remains active.`
    : state.user.email_verified
      ? `Verified: ${state.user.email}`
      : `Not verified: ${state.user.email}. Password recovery is unavailable until verification.`;
  const emailAddress = input("em-a", { type: "email", value: state.user.pending_email || state.user.email, autocomplete: "email", required: true });
  const emailPassword = input("em-p", { type: "password", autocomplete: "current-password", required: true });
  const emailForm = h("form", { class: "form" },
    h("p", { class: "muted" }, emailStatus),
    h("div", null, h("label", { for: "em-a" }, "New email address"), emailAddress),
    h("div", null, h("label", { for: "em-p" }, "Confirm with your current password"), emailPassword),
    h("button", { class: "btn", type: "submit" }, "Send verification link"));
  emailForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      state.user = await post("/me/email", { email: emailAddress.value, current_password: emailPassword.value });
      toast("Verification link sent if email delivery is configured.");
      render();
    } catch (error) {
      toast(error.message, "error");
    }
  });

  const resendVerification = (!state.user.email_verified || state.user.pending_email)
    ? h("button", { class: "btn small", type: "button", onclick: async () => {
        try {
          const result = await post("/auth/email-verification/request");
          toast(result.detail);
          render();
        } catch (error) {
          toast(error.message, "error");
        }
      } }, "Resend verification email")
    : null;

  const sessionList = sessions.length
    ? h("div", { class: "list" }, ...sessions.map((session) => {
        const device = session.current ? "This device" : (session.user_agent || "Unknown device");
        const created = new Date(session.created_at).toLocaleString();
        const lastSeen = new Date(session.last_seen_at).toLocaleString();
        return h("div", { class: "card stack" },
          h("div", { class: "row between" },
            h("strong", null, device),
            session.current ? h("span", { class: "badge" }, "Current session") : null),
          h("p", { class: "muted" }, `Signed in: ${created} · Last active: ${lastSeen}`),
          !session.current
            ? h("button", { class: "btn small danger", type: "button", onclick: async () => {
                try {
                  await del(`/me/sessions/${session.id}`);
                  toast("That device has been signed out.");
                  render();
                } catch (error) { toast(error.message, "error"); }
              } }, "Sign out this device")
            : null);
      }))
    : h("p", { class: "muted" }, "No active sessions were found.");

  const revokeOthers = sessions.some((session) => !session.current)
    ? h("button", { class: "btn small danger", type: "button", onclick: async () => {
        try {
          const result = await post("/me/sessions/revoke-others");
          toast(`${result.revoked} other session(s) signed out.`);
          render();
        } catch (error) { toast(error.message, "error"); }
      } }, "Sign out all other devices")
    : null;

  const password = h("form", { class: "form" },
    h("div", null, h("label", { for: "pw-c" }, "Current password"), input("pw-c", { type: "password", autocomplete: "current-password" })),
    h("div", null, h("label", { for: "pw-n" }, "New password"), input("pw-n", { type: "password", autocomplete: "new-password", minlength: 10 })),
    h("button", { class: "btn", type: "submit" }, "Change password"));
  password.addEventListener("submit", run(() => post("/me/password", {
    current_password: password.querySelector("#pw-c").value, new_password: password.querySelector("#pw-n").value }),
    "Password changed. Other devices were signed out."));

  const theme = h("select", { id: "th", "aria-label": "Theme" }, ...["system", "light", "dark"].map((t) =>
    h("option", { value: t, selected: prefs.theme === t }, t[0].toUpperCase() + t.slice(1))));
  theme.addEventListener("change", run(async () => {
    await put("/workspace/preferences", { ...prefs, theme: theme.value }); applyTheme(theme.value); }, null));

  const tName = input("tg-n", { maxlength: 64 }), tUrl = input("tg-u", { type: "url", placeholder: "https://" });
  const targetForm = h("form", { class: "form" },
    h("div", null, h("label", { for: "tg-n" }, "Name"), tName), h("div", null, h("label", { for: "tg-u" }, "Server address"), tUrl),
    h("button", { class: "btn", type: "submit" }, "Save server"));
  targetForm.addEventListener("submit", run(() => post("/infra/targets", { name: tName.value, endpoint: tUrl.value }), "Server saved."));

  const del_ = h("form", { class: "form" },
    h("div", null, h("label", { for: "dl-p" }, "Confirm with your password"), input("dl-p", { type: "password" })),
    h("button", { class: "btn danger", type: "submit" }, "Delete my Eco ID and all its data"));
  del_.addEventListener("submit", run(async () => {
    await del("/me", { password: del_.querySelector("#dl-p").value }); state.user = null; navigate("");
  }, null));

  return h("div", { class: "stack" }, h("h1", null, "Settings"),
    h("h2", null, "Profile"), profile,
    h("h2", null, "Email address"), emailForm, resendVerification,
    h("h2", null, "Password"), password,
    h("h2", null, "Active sessions"), sessionList, revokeOthers,
    h("h2", null, "Appearance"), h("div", { class: "form" }, h("label", { for: "th" }, "Theme"), theme),
    h("h2", null, "Your own infrastructure"),
    h("p", { class: "muted" }, "Saved servers are configuration only. Eco does not deploy to them or send your data to them yet, and Orb-hosted services do not exist yet."),
    targets.length ? h("div", { class: "list" }, ...targets.map((t) => h("div", { class: "card row between" },
      h("span", null, h("strong", null, t.name), " ", safeUrl(t.endpoint) ? h("span", { class: "muted" }, t.endpoint) : null),
      h("button", { class: "btn small danger", onclick: run(() => del(`/infra/targets/${t.id}`)) }, "Remove")))) : null,
    targetForm, h("h2", null, "Delete account"), del_);
}


export async function adminReview({ render }) {
  const submissions = await get("/admin/submissions");
  if (!submissions.length) {
    return h("div", { class: "stack" },
      h("h1", null, "Submission review"),
      h("p", { class: "muted" }, "There are no applications waiting for review."));
  }

  const cards = submissions.map((item) => {
    const note = h("textarea", {
      rows: 3,
      maxlength: 2000,
      placeholder: "Review note (optional)",
      "aria-label": `Review note for ${item.app_id}`
    });
    const status = h("p", { class: "muted", "aria-live": "polite" });
    const decide = async (decision) => {
      const verb = decision === "approve" ? "approve" : "reject";
      if (!window.confirm(`Are you sure you want to ${verb} ${item.app_id}?`)) return;
      try {
        await post(`/admin/submissions/${item.id}/review`, { decision, note: note.value });
        toast(`${item.app_id} ${decision === "approve" ? "approved" : "rejected"}.`);
        render();
      } catch (err) {
        status.textContent = err.message;
      }
    };
    return h("article", { class: "card stack" },
      h("div", { class: "row between" },
        h("div", null, h("h3", null, item.app_id),
          h("p", { class: "muted" }, `Submitted by ${item.submitted_by} · ${new Date(item.created_at).toLocaleString()}`)),
        h("span", { class: "badge" }, "Pending")),
      h("p", null, item.manifest.summary || "No summary provided."),
      h("details", null,
        h("summary", null, "Inspect application manifest"),
        h("pre", { class: "manifest-preview" }, JSON.stringify(item.manifest, null, 2))),
      h("div", null, h("label", null, "Review note"), note),
      status,
      h("div", { class: "row" },
        h("button", { class: "btn primary", onclick: () => decide("approve") }, "Approve and publish"),
        h("button", { class: "btn", onclick: () => decide("reject") }, "Reject")));
  });
  return h("div", { class: "stack" },
    h("div", { class: "row between" }, h("h1", null, "Submission review"),
      h("span", { class: "badge" }, `${submissions.length} pending`)),
    h("p", { class: "muted" }, "Review each manifest before publishing. Approval does not mark an application as verified."),
    h("div", { class: "list" }, ...cards));
}
