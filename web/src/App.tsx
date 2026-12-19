import { SiteFooter, SiteHeader } from "./components/Chrome";
import { DemoPage } from "./pages/DemoPage";
import { Landing } from "./pages/Landing";
import { RecipePage } from "./pages/RecipePage";
import { UploadPage } from "./pages/UploadPage";
import { Link, RouterProvider, useRouter } from "./lib/router";
import { SessionProvider } from "./lib/session";
import { RecordingPage } from "./pages/RecordingPage";
import { VaultPage } from "./pages/VaultPage";
import { FamilyBook, SavedRecipe } from "./components/FamilyBook";
import { project, publicDemo } from "./lib/site";
import { parseRecipe } from "./lib/api";
import winter from "../../contracts/winter.json";

function NotFound() {
  return (
    <div className="wrap page-state">
      <div className="empty">
        <h1 className="h2">This page isn’t in the cookbook</h1>
        <div className="cta-row cta-row--center">
          <Link to="/" className="btn btn--primary">
            Go to the home page
          </Link>
        </div>
      </div>
    </div>
  );
}

function LocalAnalysisGuide() {
  return (
    <section className="wrap local-guide" aria-labelledby="local-title">
      <p className="eyebrow">Virasat on your computer</p>
      <h1 className="h1" id="local-title">Your family video stays with you.</h1>
      <p className="lede">
        This demo lets you explore recipes we’ve already analysed. To turn your own
        recording into cooking notes, run Virasat on your computer. Your video stays on that device.
      </p>
      <div className="cta-row">
        <a className="btn btn--primary" href={project + "#running-the-real-pipeline-locally"}>View local setup on GitHub</a>
        <Link className="btn btn--secondary" to="/winter">Explore gajar ka halwa</Link>
      </div>
    </section>
  );
}

function Routes() {
  const { path } = useRouter();
  const clean = path.replace(/\/+$/, "") || "/";
  const saved = /^\/vault\/([a-zA-Z0-9_-]{1,100})$/.exec(clean);
  if (saved) return <SavedRecipe id={saved[1]} />;
  switch (clean) {
    case "/winter":
      return <FamilyBook source="winter" recipe={parseRecipe(winter)} notesKey="winter-halwa" initialStepId="s5"
        subtitle="गाजर का हलवा · Kabita’s Kitchen" />;
    case "/vault":
      return <VaultPage />;
    case "/":
      return <Landing />;
    case "/demo":
      return <DemoPage />;
    case "/recording":
      return <RecordingPage />;
    case "/upload":
      return publicDemo ? <LocalAnalysisGuide /> : <UploadPage />;
    case "/recipe":
      return publicDemo ? <LocalAnalysisGuide /> : <RecipePage />;
    default:
      return <NotFound />;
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
