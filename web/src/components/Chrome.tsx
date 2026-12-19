import { Link, useRouter } from "../lib/router";
import { project, publicDemo } from "../lib/site";

function KitchenMark() {
  return <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" width="40" height="40" className="brand__mark" />;
}

export function SiteHeader() {
  const { path } = useRouter();
  const current = (to: string) => (path.replace(/\/+$/, "") === to ? "page" : undefined);
  return (
    <header className="site-header">
      <div className="wrap site-header__inner">
        <Link to="/" className="brand" aria-label="Virasat, home">
          <KitchenMark />
          <span className="brand__name">Virasat</span>
          <span className="brand__hindi" lang="hi">विरासत</span>
        </Link>
        <nav aria-label="Main" className="site-nav">
          <Link to="/recording" aria-current={current("/recording")}>
            <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
              <rect x="2" y="5" width="20" height="14" rx="3" />
              <path d="M10 9l5 3-5 3z" fill="currentColor" />
            </svg>
            Real clip
          </Link>
          <Link to={publicDemo ? "/winter" : "/demo"} aria-current={current(publicDemo ? "/winter" : "/demo")}>
            <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M2 11h20M4 11a8 8 0 0 0 16 0M9 20h6M8 8c-3-2 2-3 0-5m4 5c-3-2 2-3 0-6m4 6c-3-2 2-3 0-5" />
            </svg>
            Halwa
          </Link>
          <Link to={publicDemo ? "/vault" : "/upload"} className="site-nav__upload" aria-current={current(publicDemo ? "/vault" : "/upload")}>
            <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
              {publicDemo ? <path d="M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14" />
                : <path d="M12 16V3m-5 5 5-5 5 5M3 15v5h18v-5" />}
            </svg>
            {publicDemo ? "Vault" : "Upload"}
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
        <div>
          <p className="site-footer__brand"><KitchenMark /> <span className="brand__name">Virasat</span> <span lang="hi">विरासत</span></p>
          <p>Built for AWS Winter Hacks 2026</p>
        </div>
        <div>
          <p>The winter notes link to Kabita’s Kitchen. The pan check is an illustrated example.</p>
          <p>A photo alone can’t establish doneness or food safety. Ask the cook when a step is unclear.</p>
        </div>
        <div className="site-footer__links">
          <Link to="/vault">Open my family vault</Link>
          {publicDemo && <a href={import.meta.env.BASE_URL + "licenses.txt"}>Credits and licenses</a>}
          {publicDemo ? <a href={project + "#running-the-real-pipeline-locally"}>Analyse videos locally</a>
            : <Link to="/winter">Explore the winter recipe</Link>}
        </div>
      </div>
    </footer>
  );
}
