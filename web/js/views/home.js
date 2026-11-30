import { get } from "../api.js";
import { h } from "../dom.js";
import { state } from "../state.js";

function hero() {
  return h("section", { class: "hero" },
    h("img", { class: "orb-mark", src: "/favicon.svg", alt: "", "aria-hidden": "true" }),
    h("div", null,
      h("p", { class: "muted" }, "THE ORB ECOSYSTEM"),
      h("h1", null, "Your applications. One ecosystem."),
      h("p", null, "Explore the catalog, organize your workspace, and bring your applications together through Orb Eco."),
      h("div", { class: "row" },
        h("a", { class: "btn orb", href: "#/store" }, "Explore the store"),
        !state.user && h("a", { class: "btn", href: "#/register" }, "Create an Eco ID"))));
}

export async function home() {
  if (!state.user) {
    return h("div", { class: "stack" }, hero(),
      h("div", { class: "grid" },
        h("article", { class: "card stack" }, h("h3", null, "Discover applications"),
          h("p", { class: "muted" }, "Browse Orb, community, and external applications in one catalog."),
          h("a", { class: "btn", href: "#/store" }, "Browse catalog")),
        h("article", { class: "card stack" }, h("h3", null, "One Eco ID"),
          h("p", { class: "muted" }, "Create an account to build and manage your personal workspace."),
          h("a", { class: "btn", href: "#/register" }, "Create your account")),
        h("article", { class: "card stack" }, h("h3", null, "Your workspace"),
          h("p", { class: "muted" }, "Keep your selected applications and shortcuts organized."),
          h("a", { class: "btn", href: "#/login" }, "Sign in"))));
  }
  const apps = await get("/apps");
  const updates = apps.filter((a) => a.update_available).length;
  return h("div", { class: "stack" },
    hero(),
    h("div", { class: "row between" }, h("h2", null, `Welcome back, ${state.user.display_name}`),
      h("span", { class: "badge" }, "ECO ID")),
    h("div", { class: "grid" },
      h("article", { class: "card stack" }, h("h3", null, "Workspace"),
        h("p", null, apps.length ? `${apps.length} app${apps.length === 1 ? "" : "s"} in your workspace.` : "Your workspace is empty."),
        h("a", { class: "btn", href: "#/workspace" }, "Open workspace")),
      h("article", { class: "card stack" }, h("h3", null, "Updates"),
        h("p", null, updates ? `${updates} update${updates === 1 ? "" : "s"} available.` : "Everything integrated is up to date."),
        h("a", { class: "btn", href: "#/applications" }, "Manage applications")),
      h("article", { class: "card stack" }, h("h3", null, "Store"),
        h("p", null, "Find applications from Orb, the community, and external vendors."),
        h("a", { class: "btn", href: "#/store" }, "Browse the store"))));
}
