import { SourceBadge } from "../components/Evidence";
import { RecordedMoment } from "../components/RecordedMoment";
import { SugarDemo } from "../components/SugarDemo";
import { PhoneSpot, RecordSpot, SpoonSpot } from "../illustrations/Spot";
import { Link } from "../lib/router";

export function Landing() {
  return (
    <>
      <section className="hero" aria-labelledby="hero-title">
        <div className="wrap hero__grid">
          <div className="hero__title">
            <p className="eyebrow">
              Virasat · <span lang="hi">विरासत</span> · family recipes, kept
            </p>
            <h1 id="hero-title" className="display">
              Every family has a recipe that was never written down.
            </h1>
          </div>

          <RecordedMoment />

          <div className="hero__more">
            <p className="lede">
              Film it once. Virasat turns the video into steps you can replay, and keeps the cook’s words apart from
              what the camera saw.
            </p>
            <ul className="legend" aria-label="How evidence is marked">
              <li>
                <SourceBadge source="speech" />
                <span>The cook’s own words, from the transcript</span>
              </li>
              <li>
                <SourceBadge source="visual" />
                <span>What a model noticed in a frame. Worth checking.</span>
              </li>
            </ul>
            <Link to="/upload" className="btn btn--secondary btn--lg">
              Upload your video
            </Link>
          </div>
        </div>
      </section>

      <section className="band band--paper" aria-labelledby="halwa-title">
        <div className="wrap halwa">
          <div className="halwa__intro">
            <p className="eyebrow">Illustrated sample · gajar ka halwa</p>
            <h2 id="halwa-title" className="h2">
              Know <em>when</em>, not just what
            </h2>
            <p className="lede">
              Family recipes hide the real instruction in moments like <span lang="hi-Latn">“jab aisa ho jaaye”</span>.
              Try it: is this halwa ready for sugar?
            </p>
            <Link to="/demo" className="btn btn--primary btn--lg">
              Try the halwa sample
            </Link>
          </div>
          <SugarDemo />
        </div>
      </section>

      <section className="band" aria-labelledby="kitchen-title">
        <div className="wrap">
          <h2 id="kitchen-title" className="h2 center">
            Made for a phone by the stove
          </h2>
          <div className="features">
            <article className="feature">
              <RecordSpot className="feature__art" />
              <h3 className="h3">Cook along</h3>
              <p>One step at a time in large type. Swipe, tap or use the arrow keys.</p>
            </article>
            <article className="feature">
              <PhoneSpot className="feature__art" />
              <h3 className="h3">Check your pan, rescue a mistake</h3>
              <p>Take a photo. Hear keep going, move on, fix this, or retake. Never a food safety promise.</p>
            </article>
            <article className="feature">
              <SpoonSpot className="feature__art" />
              <h3 className="h3">Ask what wasn’t said</h3>
              <p>
                <span lang="hi-Latn">“Bas itni si cheeni”</span> isn’t a measurement. Virasat asks instead of
                guessing.
              </p>
            </article>
          </div>
        </div>
      </section>
    </>
  );
}
