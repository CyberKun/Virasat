export const publicDemo = import.meta.env.MODE === "pages";
export const project = "https://github.com/CyberKun/Virasat";

export function sitePath() {
  const view = new URLSearchParams(location.search).get("view");
  if (!publicDemo) {
    if (location.pathname === "/" && view && /^(winter|demo|recording)$/.test(view)) return "/" + view;
    return location.pathname;
  }
  // Static hosts may serve index.html for a bookmarked local URL.
  if (!view) {
    const base = import.meta.env.BASE_URL;
    const path = location.pathname;
    if (path.startsWith(base)) {
      const local = path.slice(base.length).replace(/\/+$/, "");
      if (local && local !== "index.html") return "/" + local;
    }
  }
  return view ? "/" + view : "/";
}

export function siteHref(to: string) {
  if (!publicDemo || !to.startsWith("/")) return to;
  const [path, hash] = to.slice(1).split("#");
  return import.meta.env.BASE_URL + (path ? "?view=" + path : "") + (hash ? "#" + hash : "");
}
