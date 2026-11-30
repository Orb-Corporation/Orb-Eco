export const state = { user: null };

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme || "system";
  try { localStorage.setItem("eco-theme", theme || "system"); } catch { /* storage unavailable */ }
}
