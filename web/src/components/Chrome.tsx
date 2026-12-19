import { Link, useRouter } from "../lib/router";

export function SiteHeader() {
  const { path } = useRouter();
  const current = (to: string) => (path === to ? "page" : undefined);
  return (
    <header className="site-header">
      <div className="wrap site-header__inner">
        <Link to="/" className="brand" aria-label="Virasat, home">
          <span className="brand__mark" aria-hidden="true">
            <svg viewBox="0 0 64 64">
              <circle cx="32" cy="32" r="30" fill="#a8481f" />
              <circle cx="32" cy="32" r="21" fill="#f7f0e3" />
              <path d="M18 36c6-4 22-4 28 0" stroke="#e0a43a" strokeWidth="5" fill="none" strokeLinecap="round" />
              <path d="M22 28h20" stroke="#25472f" strokeWidth="4" strokeLinecap="round" />
            </svg>
          </span>
          <span className="brand__name">Virasat</span>
        </Link>
        <nav aria-label="Main" className="site-nav">
          <Link to="/recording" aria-current={current("/recording")}>
            Real clip
          </Link>
          <Link to="/demo" aria-current={current("/demo")}>
            Halwa
          </Link>
          <Link to="/upload" className="site-nav__upload" aria-current={current("/upload")}>
            Upload
          </Link>
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="wrap site-footer__inner">
        <p className="site-footer__brand">
          <span className="serif">Virasat</span> · <span lang="hi">विरासत</span> · heritage
        </p>
        <p className="muted">
          A photo check is a second opinion, not a guarantee that food is cooked or safe. Ask the cook when a step is
          unclear. The halwa sample is illustrated; the pasta clip is a real recording.
        </p>
        <p className="muted">Built for AWS Winter Hacks 2026. Runs on your own computer.</p>
        <Link to="/vault">Open my family vault</Link>
      </div>
    </footer>
  );
}
