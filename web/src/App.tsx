import { useEffect, useRef } from "react";
import { SiteFooter, SiteHeader } from "./components/Chrome";
import { Landing } from "./pages/Landing";
import { Walkthrough } from "./pages/Walkthrough";
import { RecipePage } from "./pages/RecipePage";
import { UploadPage } from "./pages/UploadPage";
import { Link, RouterProvider, useRouter } from "./lib/router";
import { SessionProvider } from "./lib/session";
import { VaultPage } from "./pages/VaultPage";
import { SavedRecipe } from "./components/FamilyBook";
import { project, publicDemo } from "./lib/site";

function Recovery({ retired = false }: { retired?: boolean }) {
  return (
    <section className="wrap shell-message">
      <h1 className="h1">{retired ? "This example has been retired" : "We couldn’t find this page"}</h1>
      <p className="lede">
        {retired ? "If you saved a copy, look in My cookbook using the same browser and site where you saved it."
          : "Check the address or open your cookbook to find a saved recipe."}
      </p>
      <div className="cta-row">
        <Link to="/vault" className="btn btn--primary">My cookbook</Link>
        <Link to="/upload" className="btn btn--secondary">Create recipe</Link>
      </div>
    </section>
  );
}

function LocalAnalysisGuide() {
  return (
    <section className="wrap shell-message">
      <h1 className="h1">Create recipes on your computer</h1>
      <p className="lede">
        This website can’t process videos. Run Virasat locally to upload a narrated video,
        choose the language and review your recipe.
      </p>
      <div className="cta-row">
        <a className="btn btn--primary" href={project + "#running-the-real-pipeline-locally"}>View setup on GitHub</a>
        <Link className="btn btn--secondary" to="/walkthrough">See how it works</Link>
        <Link className="btn btn--secondary" to="/vault">My cookbook</Link>
      </div>
      <p className="fineprint">Cookbooks stay in the browser where you save them. The local app and this site have separate cookbooks.</p>
    </section>
  );
}

function Routes() {
  const { path } = useRouter();
  const clean = path.replace(/\/+$/, "") || "/";
  const saved = /^\/vault\/([a-zA-Z0-9_-]{1,100})$/.exec(clean);
  const previous = useRef(path);
  useEffect(() => {
    // Keep private recipe titles out of browser history.
    const title = clean.startsWith("/vault/") ? "Saved recipe"
      : clean === "/recipe" ? "Review recipe" : document.querySelector("main h1")?.textContent?.trim();
    document.title = clean === "/" ? "Virasat · Family recipes, kept" : (title || "Cookbook") + " · Virasat";
    const main = document.getElementById("main");
    if (previous.current !== path && !location.hash && !main?.contains(document.activeElement)) {
      main?.focus({ preventScroll: true });
    }
    previous.current = path;
  }, [path, clean]);

  if (saved) return <SavedRecipe id={saved[1]} />;
  switch (clean) {
    case "/walkthrough":
      return <Walkthrough />;
    case "/winter":
    case "/demo":
    case "/recording":
      return <Recovery retired />;
    case "/vault":
      return <VaultPage />;
    case "/":
      return <Landing />;
    case "/upload":
      return publicDemo ? <LocalAnalysisGuide /> : <UploadPage />;
    case "/recipe":
      return publicDemo ? <LocalAnalysisGuide /> : <RecipePage />;
    default:
      return <Recovery />;
  }
}

export function App() {
  return (
    <RouterProvider>
      <SessionProvider>
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        <SiteHeader />
        <main id="main" tabIndex={-1}>
          <Routes />
        </main>
        <SiteFooter />
      </SessionProvider>
    </RouterProvider>
  );
}
