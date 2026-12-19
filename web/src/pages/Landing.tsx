import { LandingStillLife } from "../illustrations/LandingStillLife";
import { Diya, KatoriSpoon, ShawlCorner } from "../illustrations/WinterAccents";
import { Link } from "../lib/router";
import { publicDemo } from "../lib/site";
import "./landing.css";

/** Small line icons for the three stages. Decorative. */
function StageIcon({ kind }: { kind: "upload" | "review" | "save" }) {
  return (
    <svg className="lp-stage__icon" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <g fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        {kind === "upload" && (
          <>
            <rect x="8" y="3" width="16" height="26" rx="3" />
            <path d="M13.5 12.5v7l6-3.5z" />
          </>
        )}
        {kind === "review" && (
          <>
            <path d="M7 8h18M7 14h18M7 20h11M7 26h8" />
            <circle cx="24" cy="23" r="4" />
            <path d="M27 26l2.5 2.5" />
          </>
        )}
        {kind === "save" && (
          <>
            <path d="M6 5h14a6 6 0 0 1 6 6v16H12a6 6 0 0 1-6-6z" />
            <path d="M12 5v22M16 12h6M16 17h6" />
          </>
        )}
      </g>
    </svg>
  );
}

/** A kantha-style running stitch used as a section rule. Decorative. */
const Stitch = ({ className = "" }: { className?: string }) => (
  <div className={`lp-stitch ${className}`} aria-hidden="true" />
);

const STAGES = [
  {
    kind: "upload" as const,
    title: "Record it while it cooks",
    text: "Prop up a phone on a winter evening and let them cook and talk the way they always do. Then upload the video.",
  },
  {
    kind: "review" as const,
    title: "Review ingredients and steps",
    text: "Each step links back to the moment in the video it came from, so you can check it yourself.",
  },
  {
    kind: "save" as const,
    title: "Add your family’s touch and save",
    text: "Correct the wording, fill in the amounts that were never said, and keep it in your cookbook.",
  },
];

const CAPABILITIES = [
  {
    title: "Hindi and Hinglish",
    text: "Review the Hindi or Hinglish transcript alongside the recording and correct any words it missed.",
  },
  {
    title: "On-screen measurements",
    text: "When Virasat confirms a repeated English label, it lists the measurement and the time it appears.",
  },
  {
    title: "Timestamped steps",
    text: "Every step carries the time it was said, one tap from the original moment.",
  },
  {
    title: "Visual evidence, where available",
    text: "When a frame shows the action, it is noted beside the step and labelled as a model’s observation.",
  },
  {
    title: "Dadi’s Andaaza questions",
    text: "Vague amounts become questions for you to answer, instead of guesses.",
  },
  {
    title: "An editable cookbook",
    text: "Fix any step, add family notes and keep your recipes saved in your browser.",
  },
];

export function Landing() {
  return (
    <div className="lp">
      <section className="lp-hero" aria-labelledby="lp-hero-title">
        <div className="lp-wrap lp-hero__grid">
          <div className="lp-hero__copy">
            <p className="lp-eyebrow">
              A winter kitchen · <span lang="hi">सर्दियों की रसोई</span>
            </p>
            <h1 id="lp-hero-title" className="lp-hero__title">
              Turn cooking videos into recipes worth keeping.
            </h1>
            <p className="lp-hero__lede">
              Capture ingredients, understand every step and preserve the little details that make a recipe yours.
            </p>
            <div className="lp-actions">
              <Link to="/upload" className="lp-btn lp-btn--primary">
                Create recipe
              </Link>
              <Link to="/walkthrough" className="lp-btn lp-btn--secondary">
                <svg aria-hidden="true" width="16" height="16" viewBox="0 0 16 16">
                  <path d="M4 2v12l10-6z" fill="currentColor" />
                </svg>
                See how it works
              </Link>
            </div>
            {publicDemo && (
              <p className="lp-note">
                Try the walkthrough here. To process your own videos, run Virasat on your computer.
              </p>
            )}
          </div>
          <div className="lp-hero__art">
            <LandingStillLife className="lp-hero__svg" />
          </div>
        </div>
        <Stitch className="lp-stitch--hero" />
      </section>

      <section className="lp-story" aria-labelledby="lp-story-title">
        <div className="lp-wrap lp-story__inner">
          <p className="lp-eyebrow lp-eyebrow--accent">
            Winter evenings · <span lang="hi">सर्दियों की शाम</span>
          </p>
          <h2 id="lp-story-title" className="lp-story__title">
            Some recipes are only ever written in someone’s hands.
          </h2>
          <div className="lp-story__body">
            <p>
              On cold evenings the kitchen is the warmest room in the house. Someone stirs, tastes, adds a pinch
              without measuring, and tells a story while it cooks.
            </p>
            <p>
              Those recipes are rarely written down. Virasat helps you keep them: their words, the moment each step
              happens, and the amounts your family only ever knew by feel.
            </p>
          </div>
        </div>
      </section>

      <section className="lp-section lp-section--frost" aria-labelledby="lp-how-title">
        <div className="lp-wrap">
          <p className="lp-eyebrow lp-eyebrow--winter">How it works</p>
          <h2 id="lp-how-title" className="lp-h2">
            From the stove to your cookbook
          </h2>
          <ol className="lp-stages">
            {STAGES.map((s, i) => (
              <li key={s.kind} className="lp-stage">
                <span className="lp-stage__num" aria-hidden="true">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <StageIcon kind={s.kind} />
                <h3 className="lp-stage__title">{s.title}</h3>
                <p className="lp-stage__text">{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="lp-section" aria-labelledby="lp-cap-title">
        <div className="lp-wrap lp-cap">
          <div className="lp-cap__intro">
            <p className="lp-eyebrow">What Virasat does</p>
            <h2 id="lp-cap-title" className="lp-h2">
              Built for the way home cooks actually talk
            </h2>
            <p className="lp-muted">
              Notes are a starting point to review, not a finished recipe. Anything unclear is marked so you can check
              it.
            </p>
          </div>
          <dl className="lp-cap__list">
            {CAPABILITIES.map((c) => (
              <div key={c.title} className="lp-cap__item">
                <dt>{c.title}</dt>
                <dd>{c.text}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="lp-andaaza" aria-labelledby="lp-andaaza-title">
        <div className="lp-wrap lp-andaaza__grid">
          <div className="lp-andaaza__card" aria-hidden="true">
            <ShawlCorner className="lp-andaaza__shawl" />
            <div className="lp-andaaza__phrases">
              <span className="lp-phrase lp-phrase--1" lang="hi-Latn">
                thoda sa
              </span>
              <span className="lp-phrase lp-phrase--2" lang="hi">
                स्वाद अनुसार
              </span>
              <span className="lp-phrase lp-phrase--3" lang="hi-Latn">
                ek mutthi
              </span>
              <span className="lp-phrase lp-phrase--4" lang="hi-Latn">
                andaaze se
              </span>
            </div>
            <KatoriSpoon className="lp-andaaza__katori" />
          </div>
          <div className="lp-andaaza__copy">
            <p className="lp-eyebrow lp-eyebrow--accent">
              Dadi’s Andaaza · <span lang="hi">दादी का अंदाज़ा</span>
            </p>
            <h2 id="lp-andaaza-title" className="lp-h2">
              “Thoda sa” is not a measurement. It’s a question.
            </h2>
            <p>
              Family recipes are full of <span lang="hi-Latn">thoda sa</span>,{" "}
              <span lang="hi-Latn">swaad anusaar</span> and a handful of this. When Virasat hears an amount like that,
              it doesn’t guess. It marks the step, lets you replay the moment, and asks how much your family really
              uses.
            </p>
            <p>
              Answer it now, or choose <strong>Ask Dadi later</strong> and ask her over a cup of chai.
            </p>
          </div>
        </div>
      </section>

      <section className="lp-closing" aria-labelledby="lp-closing-title">
        <div className="lp-closing__weave" aria-hidden="true" />
        <div className="lp-wrap lp-closing__inner">
          <Diya className="lp-closing__diya" />
          <h2 id="lp-closing-title" className="lp-closing__title">
            The recipes you grew up with deserve more than memory.
          </h2>
          <p className="lp-closing__text">
            This winter, record one dish from the person who taught you. Keep it for whoever cooks it next.
          </p>
          <div className="lp-actions lp-actions--center">
            <Link to="/upload" className="lp-btn lp-btn--light">
              Create recipe
            </Link>
            <Link to="/vault" className="lp-btn lp-btn--outline-light">
              My cookbook
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
