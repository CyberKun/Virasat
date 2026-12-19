export const publicDemo = import.meta.env.MODE === "pages";
export const project = "https://github.com/CyberKun/Virasat";

export function sitePath() {
  if (!publicDemo) return location.pathname;
  const view = new URLSearchParams(location.search).get("view");
  return view ? "/" + view : "/";
}

export function siteHref(to: string) {
  if (!publicDemo || !to.startsWith("/")) return to;
  const [path, hash] = to.slice(1).split("#");
  return import.meta.env.BASE_URL + (path ? "?view=" + path : "") + (hash ? "#" + hash : "");
}
