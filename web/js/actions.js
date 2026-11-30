import { post, del } from "./api.js";
import { toast, safeUrl } from "./dom.js";

export function installLabel(app) {
  if (app.availability === "listed_only") return "Not installable yet";
  return app.availability === "external" ? "Add to workspace" : "Install";
}

export async function addApp(app) {
  await post(`/apps/${app.id}/install`);
  toast(app.availability === "external"
    ? `${app.name} added as a shortcut. Install it from its website if you have not already.`
    : `${app.name} installed.`);
}

export async function removeApp(app) {
  await del(`/apps/${app.id}`);
  toast(`${app.name} removed from your workspace.`);
}

export async function openApp(app) {
  const result = await post(`/apps/${app.id}/launch`);
  if (result.mode === "external") {
    const url = safeUrl(result.url);
    if (!url) throw new Error("This application has no valid launch address.");
    window.open(url, "_blank", "noopener,noreferrer");
  } else {
    location.hash = result.route.replace(/^\/?#?\/?/, "#/");
  }
}
