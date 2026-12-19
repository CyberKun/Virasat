import { SiteFooter, SiteHeader } from "./components/Chrome";
import { DemoPage } from "./pages/DemoPage";
import { Landing } from "./pages/Landing";
import { RecipePage } from "./pages/RecipePage";
import { UploadPage } from "./pages/UploadPage";
import { Link, RouterProvider, useRouter } from "./lib/router";
import { SessionProvider } from "./lib/session";
import { RecordingPage } from "./pages/RecordingPage";
import { VaultPage } from "./pages/VaultPage";
import { SavedRecipe } from "./components/FamilyBook";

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

function Routes() {
  const { path } = useRouter();
  const clean = path.replace(/\/+$/, "") || "/";
  const saved = /^\/vault\/([a-zA-Z0-9_-]{1,100})$/.exec(clean);
  if (saved) return <SavedRecipe id={saved[1]} />;
  switch (clean) {
    case "/vault":
      return <VaultPage />;
    case "/":
      return <Landing />;
    case "/demo":
      return <DemoPage />;
    case "/recording":
      return <RecordingPage />;
    case "/upload":
      return <UploadPage />;
    case "/recipe":
      return <RecipePage />;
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
