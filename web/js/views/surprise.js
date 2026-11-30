import { get, post } from "../api.js";
import { h, badges, toast } from "../dom.js";
import { state } from "../state.js";

const label = (id) => id.replace(/-/g, " ").replace(/^./, (c) => c.toUpperCase());

export async function surprise({ navigate }) {
  const options = await get("/surprise/options");
  let audience = null;
  const needs = new Set();
  const out = h("div", { class: "stack" });

  const chip = (text, pressed, onclick, count) => h("button", { class: "chip", type: "button", "aria-pressed": String(pressed), onclick },
    text, count !== undefined && h("small", null, ` ${count}`));
  const audienceBox = h("div", { class: "chips", role: "group", "aria-label": "Industry or usage" });
  const needBox = h("div", { class: "chips", role: "group", "aria-label": "Additional needs" });
  const draw = () => {
    audienceBox.replaceChildren(...options.audiences.map((a) => chip(label(a.id), audience === a.id,
      () => { audience = a.id; draw(); }, a.app_count)));
    needBox.replaceChildren(...options.needs.map((n) => chip(label(n), needs.has(n),
      () => { needs.has(n) ? needs.delete(n) : needs.add(n); draw(); })));
  };
  draw();

  const go = h("button", { class: "btn primary" }, "Show recommendations");
  go.addEventListener("click", async () => {
    if (!audience) { toast("Choose an industry or usage first.", "error"); return; }
    try { out.replaceChildren(await showPackage(await post("/surprise/recommend", { audience, needs: [...needs] }), navigate)); }
    catch (e) { toast(e.message, "error"); }
  });

  return h("div", { class: "stack" }, h("h1", null, "Surprise me"),
    h("p", null, "Pick what you do. Eco looks at the real catalog and proposes a package. You review it before anything is added. The number beside each choice is how many catalog apps serve it today."),
    h("h2", null, "Industry or usage"), audienceBox,
    options.needs.length ? [h("h2", null, "Anything specific? (optional)"), needBox] : null, go, out);
}

async function showPackage(pkg, navigate) {
  const chosen = new Set(pkg.items.filter((i) => i.actionable).map((i) => i.app.id));
  const summary = h("p", { class: "muted" });
  const apply = h("button", { class: "btn primary" }, "Approve and add");
  const results = h("div", { class: "list" });
  const update = () => {
    summary.textContent = `${chosen.size} selected. Nothing is added and no permissions are granted until you approve.`;
    apply.disabled = chosen.size === 0;
  };

  if (!pkg.items.length) {
    return h("div", { class: "card stack" }, h("h2", null, "No matches yet"),
      h("p", null, "No catalog app is tagged for this choice yet, so Eco has nothing honest to recommend. Try other needs or browse the store."),
      h("a", { class: "btn", href: "#/store" }, "Browse the store"));
  }
  const rows = pkg.items.map((item) => {
    const box = h("input", { type: "checkbox", id: `pk-${item.app.id}`, checked: item.actionable, disabled: !item.actionable });
    box.addEventListener("change", () => { box.checked ? chosen.add(item.app.id) : chosen.delete(item.app.id); update(); });
    return h("div", { class: "card row" }, box,
      h("div", { class: "stack" }, h("label", { for: `pk-${item.app.id}` }, item.app.name), badges(item.app),
        h("span", { class: "muted" }, item.reasons.join(" · ")),
        !item.actionable && h("span", { class: "muted" }, "Listed only. It cannot be added yet.")));
  });
  apply.addEventListener("click", async () => {
    if (!state.user) { navigate("login"); return; }
    try {
      const outcome = await post("/surprise/apply", { approved: true, app_ids: [...chosen] });
      results.replaceChildren(...outcome.map((r) => h("div", { class: "card" }, h("strong", null, r.app_id), ` ${r.status.replace("_", " ")}: ${r.detail}`)));
      apply.disabled = true;
    } catch (e) { toast(e.message, "error"); }
  });
  update();
  const notes = [];
  if (Object.keys(pkg.unresolved_dependencies).length) notes.push(h("p", { class: "notice" },
    "Some apps need dependencies that are missing from the catalog: " +
    Object.entries(pkg.unresolved_dependencies).map(([a, d]) => `${a} needs ${d.join(", ")}`).join("; ")));
  return h("div", { class: "stack" }, h("h2", null, "Your package"), ...rows, ...notes, summary, apply, results,
    state.user ? null : h("p", { class: "muted" }, "You will be asked to sign in before anything is added."));
}
