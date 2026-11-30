import { get } from "../api.js";
import { h } from "../dom.js";
import { state } from "../state.js";

export async function home() {
  const surprise = h("div", { class: "hero" },
    h("div", { class: "orb-mark", "aria-hidden": "true" }),
    h("div", null,
      h("h1", null, "Not sure what you need?"),
      h("p", null, "Tell Eco what you do. It suggests apps from the catalog, you edit the list, and nothing is added until you approve."),
      h("a", { class: "btn orb", href: "#/surprise" }, "Surprise me")));
  if (!state.user) {
    return h("div", { class: "stack" }, surprise,
      h("div", { class: "card" }, h("h2", null, "One identity for your apps"),
        h("p", null, "Browse the store without an account. Create an Eco ID to build a workspace."),
        h("a", { class: "btn primary", href: "#/register" }, "Create an Eco ID"), " ",
        h("a", { class: "btn", href: "#/store" }, "Browse the store")));
  }
  const apps = await get("/apps");
  const updates = apps.filter((a) => a.update_available).length;
  return h("div", { class: "stack" },
    h("h1", null, `Hello, ${state.user.display_name}`),
    h("div", { class: "grid" },
      h("div", { class: "card" }, h("h3", null, "Workspace"),
        h("p", null, apps.length ? `${apps.length} app${apps.length === 1 ? "" : "s"} in your workspace.` : "Your workspace is empty."),
        h("a", { class: "btn", href: "#/workspace" }, "Open workspace")),
      h("div", { class: "card" }, h("h3", null, "Updates"),
        h("p", null, updates ? `${updates} update${updates === 1 ? "" : "s"} available.` : "Everything integrated is up to date."),
        h("a", { class: "btn", href: "#/applications" }, "Manage applications")),
      h("div", { class: "card" }, h("h3", null, "Store"),
        h("p", null, "Find apps from Orb, the community and external vendors."),
        h("a", { class: "btn", href: "#/store" }, "Browse the store"))),
    surprise);
}
