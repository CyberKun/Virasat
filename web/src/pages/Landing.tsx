import { SourceBadge } from "../components/Evidence";
import { RecordedMoment } from "../components/RecordedMoment";
import { SugarDemo } from "../components/SugarDemo";
import { PhoneSpot, RecordSpot, SpoonSpot } from "../illustrations/Spot";
import { Link } from "../lib/router";
import { publicDemo } from "../lib/site";
import { PanIllustration } from "../illustrations/PanIllustration";
import { useState } from "react";

function WinterHero() {
  const [late, setLate] = useState(false);
  return <section className="hero" aria-labelledby="hero-title">
    <div className="wrap hero__grid winter-hero">
      <div className="hero__title">
        <p className="eyebrow">Winter kitchen · <span lang="hi">गाजर का हलवा</span></p>
        <h1 className="display" id="hero-title">Dadi, when do I add the sugar?</h1>
      </div>
      <figure className="winter-pan">
        <PanIllustration state={late ? "ready" : "wet"} progress={late ? 90 : 32}
          title={late ? "Illustration of a trail in thickened halwa" : "Illustration of carrots cooking in milk"} />
        <figcaption aria-live="polite">{late ? "The spatula leaves a trail." : "Milk still pools around the carrots."}</figcaption>
        <div role="group" aria-label="Illustrated pan comparison">
          <button type="button" aria-pressed={!late} onClick={() => setLate(false)}>More milk</button>
          <button type="button" aria-pressed={late} onClick={() => setLate(true)}>Reduced</button>
        </div>
        <small>Illustration · compare the two stages</small>
      </figure>
      <div className="hero__more">
        <p className="lede">A timer can tell you when to look. Dadi can tell you what to look for.</p>
        <p>Explore 14 notes from a Hindi halwa video by Kabita’s Kitchen. Check the original moments, then add your family’s answers.</p>
        <div className="cta-row">
          <Link to="/winter" className="btn btn--primary btn--lg">Explore gajar ka halwa</Link>
          <Link to="/recording" className="btn btn--secondary">Play the pasta clip</Link>
        </div>
        <p className="fineprint">Analysed locally in advance. Your family notes stay in this browser.</p>
      </div>
    </div>
  </section>;
}

export function Landing() {
  return (
    <>
      {publicDemo ? <WinterHero /> : <section className="hero" aria-labelledby="hero-title">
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
            <Link to={publicDemo ? "/recording" : "/upload"} className="btn btn--secondary btn--lg">
              {publicDemo ? "Explore the recorded recipe" : "Upload your video"}
            </Link>
            {publicDemo && <p className="fineprint">Interactive demo · The clip was analysed locally with AWS Strands Agents.</p>}
          </div>
        </div>
      </section>}

      <section className="band band--paper" aria-labelledby="halwa-title">
        <div className="wrap halwa">
          <div className="halwa__intro">
            <p className="eyebrow">Illustrated sample · gajar ka halwa</p>
            <h2 id="halwa-title" className="h2">
              What does <em>ready</em> look like?
            </h2>
            <p className="lede">
              Family recipes hide the real instruction in moments like <span lang="hi-Latn">“jab aisa ho jaaye”</span>.
              Is this halwa ready for sugar?
            </p>
            <Link to="/demo" className="btn btn--primary btn--lg">
              {publicDemo ? "Try the illustrated pan check" : "Try the halwa sample"}
            </Link>
            {!publicDemo && <p><Link to="/winter">Explore the Hindi winter recording notes</Link></p>}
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
              <p>{publicDemo ? "Try four illustrated examples to see when to wait, move on or fix a mistake." :
                "Take a photo. Hear keep going, move on, fix this, or retake. Never a food safety promise."}</p>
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
