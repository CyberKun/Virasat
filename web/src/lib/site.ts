export const publicDemo = import.meta.env.MODE === "pages";
export const project = "https://github.com/CyberKun/Virasat";

export function sitePath() {
  if (!publicDemo) return location.pathname;
  const view = new URLSearchParams(location.search).get("view");
  // Static hosts may serve index.html for a bookmarked local URL.
  if (!view) {
    const base = import.meta.env.BASE_URL;
    const path = location.pathname;
    if (path.startsWith(base)) {
      const local = path.slice(base.length).replace(/\/+$/, "");
      if (local === "upload" || local === "recipe") return "/" + local;
    }
  }
  return view ? "/" + view : "/";
}

export function siteHref(to: string) {
  if (!publicDemo || !to.startsWith("/")) return to;
  const [path, hash] = to.slice(1).split("#");
  return import.meta.env.BASE_URL + (path ? "?view=" + path : "") + (hash ? "#" + hash : "");
}
