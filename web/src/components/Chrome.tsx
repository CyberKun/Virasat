import { Link, useRouter } from "../lib/router";
import { publicDemo } from "../lib/site";

function Wordmark() {
  return (
    <Link to="/" className="brand" aria-label="Virasat, home">
      <img src={import.meta.env.BASE_URL + "favicon.svg"} alt="" width="42" height="42" />
      Virasat
      <span lang="hi">विरासत</span>
    </Link>
  );
}

export function SiteHeader() {
  const { path } = useRouter();
  const page = path.split("/")[1];
  return (
    <header className="site-header">
      <div className="wrap site-header__inner">
        <Wordmark />
        <nav aria-label="Main" className="site-nav">
          <Link to="/" aria-current={!page ? "page" : undefined}>Home</Link>
          <Link to="/vault" aria-current={page === "vault" ? "page" : undefined}>My cookbook</Link>
          <Link to="/upload" className="site-nav__create" aria-current={page === "upload" ? "page" : undefined}>
            <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
            Create recipe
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
        <Wordmark />
        <p>Recipes are saved in this browser. Videos and photos stay out of your cookbook.</p>
        {publicDemo && <a href={import.meta.env.BASE_URL + "licenses.txt"}>Credits and licenses</a>}
      </div>
    </footer>
  );
}
