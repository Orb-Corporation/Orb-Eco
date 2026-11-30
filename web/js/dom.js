// Safe DOM helpers. All dynamic text goes through text nodes, never innerHTML.
export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

export function safeUrl(url) {
  return typeof url === "string" && /^https?:\/\//i.test(url) ? url : null;
}

export function toast(message, kind = "info") {
  const node = h("div", { class: `toast ${kind === "error" ? "error" : ""}` }, message);
  document.getElementById("toasts").append(node);
  setTimeout(() => node.remove(), 5000);
}

export const AVAILABILITY = {
  integrated: "Integrated",
  external: "Opens externally",
  listed_only: "Listed, not installable yet",
};
export const SOURCE = { orb_official: "Orb Official", community: "Community", external: "External" };

export function badges(app) {
  return h("div", { class: "row" },
    h("span", { class: `badge ${app.availability === "listed_only" ? "warn" : ""}` }, AVAILABILITY[app.availability]),
    h("span", { class: "badge" }, SOURCE[app.source]),
    app.published === false && h("span", { class: "badge warn" }, "No longer listed"),
    app.verified && h("span", { class: "badge ok" }, "Verified"),
    app.user_state === "enabled" && h("span", { class: "badge ok" }, "In workspace"),
    app.user_state === "linked" && h("span", { class: "badge ok" }, "Shortcut in workspace"));
}

export function ratingText(app) {
  return app.rating_count ? `${app.rating_average.toFixed(1)} / 5 (${app.rating_count})` : "No ratings yet";
}

export function field(label, input, id) {
  input.id = id;
  return h("div", null, h("label", { for: id }, label), input);
}
