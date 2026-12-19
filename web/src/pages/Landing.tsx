import { useState } from "react";
import { SourceBadge } from "../components/Evidence";
import { RecordedMoment } from "../components/RecordedMoment";
import { SugarDemo } from "../components/SugarDemo";
import { PanIllustration } from "../illustrations/PanIllustration";
import { PhoneSpot, RecordSpot, SpoonSpot } from "../illustrations/Spot";
import { SteamWisps, WinterWindow } from "../illustrations/WinterWindow";
import { Link } from "../lib/router";
import { publicDemo } from "../lib/site";
import "./winter-landing.css";

/** What each illustrated stage shows, and what a cook should take from it. */
const STAGES = {
  wet: {
    label: "More milk",
    caption: "Milk still pools around the carrots.",
    look: "Milk runs back into the gap. Keep stirring.",
  },
  ready: {
    label: "Reduced",
    caption: "The spatula leaves a trail.",
    look: "The trail stays open. This is the moment for sugar.",
  },
} as const;

/** A woven cloth edge, drawn in CSS. Decorative. */
const Cloth = () => <div className="wl-cloth" aria-hidden="true" />;

/** The winter kitchen scene around the working pan comparison. */
function PanScene() {
  const [late, setLate] = useState(false);
  const stage = late ? STAGES.ready : STAGES.wet;
  return (
    <figure className="wl-scene" aria-labelledby="wl-scene-caption">
      <div className="wl-scene__room" data-state={late ? "ready" : "wet"}>
        <WinterWindow className="wl-scene__window" />
        <div className="wl-scene__counter" aria-hidden="true">
          <Cloth />
        </div>
        <div className="wl-scene__pan">
          <SteamWisps className="wl-scene__steam" />
          <PanIllustration
            state={late ? "ready" : "wet"}
            progress={late ? 90 : 32}
            title={late ? "Illustration of a trail in thickened halwa" : "Illustration of carrots cooking in milk"}
          />
        </div>
        <span className="wl-scene__tag">Illustration</span>
      </div>

      <div className="wl-compare">
        <div role="group" aria-label="Illustrated pan comparison" className="wl-compare__toggle">
          <button type="button" aria-pressed={!late} onClick={() => setLate(false)}>
            {STAGES.wet.label}
          </button>
          <button type="button" aria-pressed={late} onClick={() => setLate(true)}>
            {STAGES.ready.label}
          </button>
        </div>
        <figcaption id="wl-scene-caption" aria-live="polite" className="wl-compare__caption">
          <strong>{stage.caption}</strong>
          <span>{stage.look}</span>
        </figcaption>
      </div>
    </figure>
  );
}

/** Public demo hero: the winter kitchen with the halwa pan. */
function WinterHero() {
  return (
    <section className="wl-hero wl-hero--public" aria-labelledby="hero-title">
      <div className="wrap wl-hero__grid">
        <div className="wl-hero__copy">
          <p className="eyebrow wl-eyebrow">
            Winter kitchen · <span lang="hi">गाजर का हलवा</span>
          </p>
          <h1 className="display wl-hero__title" id="hero-title">
            Dadi, when do I add the sugar?
          </h1>
          <p className="wl-hero__lede">A timer tells you when to look. Your grandmother knows what to look for.</p>
          <p className="wl-hero__body">
            Follow 14 steps from Kabita’s Kitchen for gajar ka halwa, a winter carrot pudding.
            Check the milk before adding sugar, then save how your family does it.
          </p>
        </div>

        <div className="wl-hero__actions">
          <div className="cta-row">
            <Link to="/winter" className="btn btn--primary btn--lg">
              Explore gajar ka halwa
            </Link>
            <Link to="/recording" className="btn btn--secondary">
              Play the pasta clip
            </Link>
          </div>
          <p className="fineprint">We analysed the Hindi video in advance. Your notes stay in this browser.</p>
        </div>
        <PanScene />
      </div>
      <Cloth />
    </section>
  );
}

/** Local hero: the same winter light, with the real recording and upload. */
function LocalHero() {
  return (
    <section className="wl-hero wl-hero--local" aria-labelledby="hero-title">
      <div className="wrap wl-hero__grid wl-hero__grid--local">
        <div className="wl-hero__copy">
          <p className="eyebrow wl-eyebrow">
            Virasat · <span lang="hi">विरासत</span> · family recipes, kept
          </p>
          <h1 id="hero-title" className="display wl-hero__title">
            Every family has a recipe that was never written down.
          </h1>
        </div>

        <div className="wl-hero__actions">
          <p className="wl-hero__lede wl-hero__lede--small">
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
          <Link to="/upload" className="btn btn--primary btn--lg">
            Upload your video
          </Link>
        </div>
        <RecordedMoment />
      </div>
      <Cloth />
    </section>
  );
}

export function Landing() {
  return (
    <div className="wl">
      {publicDemo ? <WinterHero /> : <LocalHero />}

      <section className="wl-chapter wl-chapter--capture" aria-labelledby="capture-title">
        <div className="wrap wl-chapter__inner">
          <RecordSpot className="wl-chapter__art" />
          <div>
            <p className="wl-chapter__num">
              <span aria-hidden="true">1</span> Capture
            </p>
            <h2 id="capture-title" className="h2">
              Film Dadi cooking, once, in her own words
            </h2>
            <p className="wl-chapter__text">
              {publicDemo
                ? "Each note links back to the moment it was said, so nothing is passed on second-hand."
                : "Hindi, English and Hinglish are fine. Each note links back to the moment it was said."}
            </p>
          </div>
        </div>
      </section>

      <section className="band band--paper wl-chapter wl-chapter--cue" aria-labelledby="halwa-title">
        <div className="wrap halwa">
          <div className="halwa__intro">
            <p className="wl-chapter__num">
              <span aria-hidden="true">2</span> Read the cue
            </p>
            <p className="eyebrow">Illustrated sample · gajar ka halwa</p>
            <h2 id="halwa-title" className="h2">
              What does <em>ready</em> look like?
            </h2>
            <p className="lede">
              Family recipes hide the real instruction in moments like <span lang="hi-Latn">“jab aisa ho jaaye”</span>.
              Is this halwa ready for sugar?
            </p>
            <p className="wl-chapter__text">
              {publicDemo
                ? "Try four illustrated examples to see when to wait, move on or fix a mistake."
                : "Try the illustrated examples first. Local photo checks are experimental and cannot establish food safety."}
            </p>
            <Link to="/demo" className="btn btn--primary btn--lg">
              {publicDemo ? "Try the illustrated pan check" : "Try the halwa sample"}
            </Link>
            {!publicDemo && (
              <p>
                <Link to="/winter">Explore the Hindi winter recording notes</Link>
              </p>
            )}
          </div>
          <SugarDemo />
        </div>
      </section>

      <section className="wl-chapter" aria-labelledby="ask-title">
        <div className="wrap wl-pair">
          <article className="wl-pair__item">
            <SpoonSpot className="wl-chapter__art wl-chapter__art--small" />
            <p className="wl-chapter__num">
              <span aria-hidden="true">3</span> Ask Dadi
            </p>
            <h2 id="ask-title" className="h2 wl-pair__title">
              Ask what wasn’t said
            </h2>
            <p className="wl-chapter__text">
              <span lang="hi-Latn">“Bas itni si cheeni”</span> isn’t a measurement. Virasat asks instead of guessing,
              so you can ask Dadi while she is still beside you.
            </p>
          </article>
          <article className="wl-pair__item">
            <PhoneSpot className="wl-chapter__art wl-chapter__art--small" />
            <p className="wl-chapter__num">
              <span aria-hidden="true">4</span> Keep it
            </p>
            <h2 className="h2 wl-pair__title">Save her answers for the next winter</h2>
            <p className="wl-chapter__text">
              Keep corrections and answers in the family vault in this browser, then cook along one step at a time in
              large type.
            </p>
            <Link to="/vault" className="btn btn--secondary">
              Open the family vault
            </Link>
          </article>
        </div>
      </section>
    </div>
  );
}
