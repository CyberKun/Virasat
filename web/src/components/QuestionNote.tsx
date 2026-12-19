import { useId, useRef, useState } from "react";
import { formatTime } from "../lib/media";
import type { Step } from "../lib/api";
import "./question-note.css";

interface Props {
  onNote?: (value: string) => void;
  question: string;
  /** The step instruction the question is about. Shown so the cook knows what is unclear. */
  instruction?: string;
  kind?: Step["questionKind"];
  quote: string;
  replay?: { at: number; play: (at: number) => void };
  onReview?: () => void;
  storageKey: string;
}

function read(key: string) {
  try { return sessionStorage.getItem(key) ?? ""; }
  catch { return ""; }
}

function remember(key: string, text: string) {
  try {
    if (text) sessionStorage.setItem(key, text);
    else sessionStorage.removeItem(key);
  } catch { /* The field still works in memory. */ }
}

const amounts = ["1 teaspoon", "1 tablespoon", "2 tablespoons"];
const LIMIT = 500;

/** What the video left unclear, by question kind. Describes the gap only, never an answer. */
const GAP: Record<NonNullable<Step["questionKind"]> | "quantity" | "other", string> = {
  amount: "The video didn’t make the amount clear.",
  quantity: "The video didn’t make the amount clear.",
  texture: "The video didn’t make clear how it should look or feel.",
  timing: "The video didn’t make clear how long, or how to tell it’s done.",
  heat: "The video didn’t make the heat level clear.",
  other: "The video didn’t make this part clear.",
};

/** Small original drawing: a folded recipe slip with a spoon. Decorative only. */
function NoteMark() {
  return (
    <svg className="qnote__mark" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <path d="M9 8h22l8 8v24H9z" fill="#fff" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M31 8v8h8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M14 21h15M14 26h18M14 31h11" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" opacity=".55" />
      <ellipse cx="36.5" cy="33" rx="3.6" ry="5.2" transform="rotate(35 36.5 33)" fill="#e6ede5" stroke="currentColor" strokeWidth="1.3" />
      <path d="M33.6 37.4 26 46" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  );
}

// RecipeView keys this component by clip and step. Only explicit answers
// enter the family editor. A reminder never becomes a cooking instruction.
export function QuestionNote({ question, instruction, kind, storageKey, onNote, quote, replay, onReview }: Props) {
  const id = useId();
  const field = useRef<HTMLTextAreaElement>(null);
  const [value, setValue] = useState(() => read(storageKey));
  const [later, setLater] = useState(() => read(storageKey + ":later") === "yes");
  const quantity = !kind && /how much|how many|kitn[iaey]|कितन/i.test(question)
    && !/how much longer|how many minutes|कितनी देर|कितनी नरम|कितना सूख/i.test(question);
  const devanagari = /[\u0900-\u097F]/.test(question);
  const hint = kind && !devanagari ? {
    texture: "Describe the colour, moisture or texture",
    timing: "How long, and what tells you it’s time?",
    heat: "What heat do you use and when do you change it?",
    amount: "Name each ingredient, amount and unit",
  }[kind] : kind ? {
    texture: "रंग, नमी या नरमपन से पहचान कैसे होती है?",
    timing: "समय और पकने की पहचान लिखें",
    heat: "आँच और उसे बदलने का सही समय लिखें",
    amount: "हर सामग्री की मात्रा और इकाई लिखें",
  }[kind] : undefined;

  function defer(next: boolean) {
    setLater(next);
    remember(storageKey + ":later", next ? "yes" : "");
  }

  function change(next: string) {
    if (later) defer(false);
    setValue(next);
    onNote?.(next);
    remember(storageKey, next);
  }

  const answered = value.trim().length > 0;
  const state = answered ? "answered" : later ? "later" : "open";
  const status = { answered: "Answered by family", later: "Ask Dadi later", open: "Needs an answer" }[state];
  const gap = GAP[kind ?? (quantity ? "quantity" : "other")];

  return (
    <section className={`question qnote qnote--${state}`} aria-labelledby={id + "-title"}
      aria-describedby={id + "-about"}>
      <header className="qnote__head">
        <NoteMark />
        <div className="qnote__heading">
          <h3 id={id + "-title"} className="andaaza-title">Dadi’s Andaaza <span lang="hi">दादी का अंदाज़ा</span></h3>
          <p id={id + "-about"} className="qnote__about">
            What does your grandmother look for? Add your family’s answer in their own words.
          </p>
        </div>
        <span className="qnote__status">{status}</span>
      </header>

      <div className="qnote__gap">
        <p className="qnote__gap-label">Question from the video · not an answer</p>
        {instruction && <p className="qnote__instruction" dir="auto">
          <span className="visually-hidden">In this step: </span>{instruction}</p>}
        <p className="qnote__gap-text">{gap}</p>
      </div>

      <label htmlFor={id} className="question__label" lang={devanagari ? "hi" : undefined} dir="auto">{question}</label>

      {(quote || replay) && <div className="qnote__heard">
        {quote && <p className="andaaza-quote" dir="auto"><span className="qnote__heard-label">The cook said</span>
          “{quote}”</p>}
        {replay && <button type="button" className="andaaza-replay" onClick={() => replay.play(replay.at)}>
          <span aria-hidden="true">▶ </span>Replay at {formatTime(replay.at)}
        </button>}
      </div>}

      {quantity && <>
        <p className="fineprint qnote__examples">Choose only what the cook confirms. These are examples.</p>
        <div className="andaaza-options" role="group" aria-label="Example amounts">
          {amounts.map(amount => <button type="button" key={amount}
            aria-pressed={value === amount} onClick={() => change(value === amount ? "" : amount)}>
            {amount}
          </button>)}
          <button type="button" onClick={() => { field.current?.focus(); field.current?.select(); }}>
            Other amount
          </button>
        </div>
      </>}

      <div className="qnote__answer">
        <span className="qnote__answer-label" aria-hidden="true">Family answer · <span lang="hi">परिवार का जवाब</span></span>
        <textarea ref={field} id={id} className="question__field" rows={3} value={value} maxLength={LIMIT}
          dir="auto" placeholder={hint ?? (quantity ? "Write your family’s amount here" : "Write the cook’s answer here")}
          aria-describedby={id + "-hint"} onChange={e => change(e.target.value)} />
        {answered && <span className="qnote__count" aria-hidden="true">{value.length}/{LIMIT}</span>}
      </div>

      <div className="qnote__actions">
        {!answered && <button type="button" className="btn btn--secondary"
          aria-pressed={later} onClick={() => defer(!later)}>
          {later ? "Undo reminder" : "Ask Dadi later"}
        </button>}
        {answered && onReview && <button type="button" className="btn btn--primary"
          onClick={onReview}>Review &amp; save family copy</button>}
      </div>
      <p id={id + "-hint"} className="fineprint qnote__hint" aria-live="polite">
        {later ? "Marked to ask Dadi in this tab. The question stays open." :
          onNote ? "Kept in this tab until you save a family copy." :
          "Saved only in this browser tab. It disappears when you close it."}
      </p>
    </section>
  );
}
