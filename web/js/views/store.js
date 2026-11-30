import { get, put } from "../api.js";
import { h, badges, ratingText, safeUrl, toast, AVAILABILITY, SOURCE } from "../dom.js";
import { addApp, removeApp, installLabel } from "../actions.js";
import { state } from "../state.js";

function appCard(app) {
  return h("article", { class: "card stack" },
    h("div", null, h("h3", null, h("a", { href: `#/store/app/${app.id}` }, app.name)),
      h("span", { class: "muted" }, `${app.publisher} · v${app.version}`)),
    badges(app), h("p", null, app.summary), h("span", { class: "muted" }, ratingText(app)));
}

export async function storeList({ query }) {
  const filters = { q: query.get("q") || "", source: query.get("source") || "", availability: query.get("availability") || "",
    category: query.get("category") || "", audience: query.get("audience") || "",
    capability: query.get("capability") || "", sort: query.get("sort") || "name" };
  const facets = await get("/store/facets");
  const results = h("div", { class: "grid" });
  const status = h("p", { class: "muted", "aria-live": "polite" });
  const more = h("button", { class: "btn", hidden: true }, "Show more");
  let offset = 0, timer = null, requestVersion = 0;

  const select = (name, label, options) => {
    const el = h("select", { name, "aria-label": label },
      h("option", { value: "" }, label), ...options.map(([v, text]) => h("option", { value: v, selected: filters[name] === v }, text)));
    el.addEventListener("change", () => { filters[name] = el.value; load(true); });
    return el;
  };
  const search = h("input", { type: "search", placeholder: "Search apps", "aria-label": "Search apps", value: filters.q });
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { filters.q = search.value; load(true); }, 250); });

  async function load(reset) {
    const version = ++requestVersion;
    if (reset) { offset = 0; results.replaceChildren(); }
    const pageOffset = offset;
    const params = new URLSearchParams({ limit: "24", offset: String(pageOffset) });
    for (const [k, v] of Object.entries(filters)) if (v) params.set(k, v);
    more.disabled = true;
    try {
      const page = await get(`/store/apps?${params}`);
      if (version !== requestVersion) return;
      page.items.forEach((a) => results.append(appCard(a)));
      offset = pageOffset + page.items.length;
      more.hidden = offset >= page.total;
      status.textContent = page.total ? `${page.total} application${page.total === 1 ? "" : "s"}` : "No applications match these filters.";
    } catch (e) {
      if (version === requestVersion) status.textContent = e.message;
    } finally {
      if (version === requestVersion) more.disabled = false;
    }
  }
  more.addEventListener("click", () => load(false));
  load(true);
  return h("div", { class: "stack" }, h("h1", null, "Store"),
    h("p", { class: "muted" }, "Only real catalog entries are listed. Each one says whether Eco can install it, only open it, or just list it."),
    h("div", { class: "filters" }, search,
      select("source", "Any source", Object.keys(facets.sources).map((k) => [k, SOURCE[k] || k])),
      select("availability", "Any availability", Object.keys(facets.availability).map((k) => [k, AVAILABILITY[k] || k])),
      select("category", "Any category", Object.keys(facets.categories).map((k) => [k, k])),
      select("audience", "Any audience", Object.keys(facets.audiences).map((k) => [k, k])),
      select("capability", "Any capability", Object.keys(facets.capabilities).map((k) => [k, k])),
      select("sort", "Sort by", [["name", "Name"], ["rating", "Top rated"]])),
    status, results, more);
}

export async function storeDetail({ params, navigate, render }) {
  const app = await get(`/store/apps/${params.id}`);
  const mine = app.user_state !== null;
  const refresh = () => render();
  const guard = (fn) => async () => {
    if (!state.user) { navigate("login"); return; }
    try { await fn(); refresh(); } catch (e) { toast(e.message, "error"); }
  };
  const link = (label, url) => safeUrl(url) && h("li", null, h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, label));

  const actions = h("div", { class: "row" },
    mine
      ? h("button", { class: "btn danger", onclick: guard(() => removeApp(app)) }, "Remove from workspace")
      : h("button", { class: "btn primary", disabled: !app.can_install, onclick: guard(() => addApp(app)) }, installLabel(app)));

  const notes = {
    external: "Eco does not install or detect this app. Adding it keeps a shortcut that opens its website; install the software from the vendor.",
    listed_only: "This app is listed for discovery only. It cannot be installed or launched from Eco yet.",
    integrated: app.can_install ? "An integration adapter is registered for this app." : "This app is marked for integration, but it is not installable until a compatible adapter is registered.",
  };
  const parts = [
    h("p", { class: "muted" }, h("a", { href: "#/store" }, "Store"), " / ", app.name),
    h("h1", null, app.name), h("p", { class: "muted" }, `${app.publisher} · version ${app.version}`),
    badges(app), h("p", null, app.summary), h("p", { class: "notice" }, notes[app.availability]), actions,
    h("h2", null, "Compatibility"), h("p", null, `Requires Eco API version ${app.min_eco_api} or newer.`),
  ];
  if (app.dependencies.length) parts.push(h("h2", null, "Requires"),
    h("ul", null, ...app.dependencies.map((d) => h("li", null, h("a", { href: `#/store/app/${d}` }, d)))));
  parts.push(h("h2", null, "Permissions"));
  parts.push(app.permissions.length
    ? h("ul", null, ...app.permissions.map((p) => h("li", { class: "perm" }, p)))
    : h("p", null, "This app asks for no permissions."));
  const links = [link("Repository", app.repository_url), link("Website", app.website_url)].filter(Boolean);
  if (links.length) parts.push(h("h2", null, "Links"), h("ul", null, ...links));
  parts.push(h("h2", null, "Ratings"), h("p", null, ratingText(app)), await reviewsSection(app, mine, refresh));
  return h("div", { class: "stack" }, ...parts);
}

async function reviewsSection(app, mine, refresh) {
  const reviews = await get(`/store/apps/${app.id}/reviews`);
  const list = reviews.length
    ? h("div", { class: "list" }, ...reviews.map((r) => h("div", { class: "card" },
        h("strong", null, `${r.rating} / 5`), ` by ${r.username}`, r.body && h("p", null, r.body))))
    : h("p", { class: "muted" }, "No reviews yet.");
  if (!mine) return h("div", { class: "stack" }, list, h("p", { class: "muted" }, "Add the app to your workspace to review it."));
  const rating = h("select", { id: "rv-r" }, ...[5, 4, 3, 2, 1].map((n) => h("option", { value: n }, `${n} / 5`)));
  const body = h("textarea", { id: "rv-b", maxlength: 2000 });
  const form = h("form", { class: "form" },
    h("div", null, h("label", { for: "rv-r" }, "Rating"), rating),
    h("div", null, h("label", { for: "rv-b" }, "Review (optional)"), body),
    h("button", { class: "btn primary", type: "submit" }, "Save review"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try { await put(`/store/apps/${app.id}/reviews`, { rating: Number(rating.value), body: body.value }); refresh(); }
    catch (err) { toast(err.message, "error"); }
  });
  return h("div", { class: "stack" }, list, form);
}
