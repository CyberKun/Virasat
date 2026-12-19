import { useId, useRef, useState } from "react";
import { formatTime } from "../lib/media";
import type { Step } from "../lib/api";

interface Props {
  onNote?: (value: string) => void;
  question: string;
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

// RecipeView keys this component by clip and step. Only explicit answers
// enter the family editor. A reminder never becomes a cooking instruction.
export function QuestionNote({ question, kind, storageKey, onNote, quote, replay, onReview }: Props) {
  const id = useId();
  const field = useRef<HTMLTextAreaElement>(null);
  const [value, setValue] = useState(() => read(storageKey));
  const [later, setLater] = useState(() => read(storageKey + ":later") === "yes");
  const quantity = !kind && /how much|how many|kitn[iaey]|कितन/i.test(question)
    && !/how much longer|how many minutes|कितनी देर|कितनी नरम|कितना सूख/i.test(question);
  const hint = kind ? {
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

  return (
    <section className="question" aria-labelledby={id + "-title"}>
      <h3 id={id + "-title"} className="andaaza-title">Dadi’s Andaaza <span lang="hi">दादी का अंदाज़ा</span></h3>
      {quote && <p className="andaaza-quote" dir="auto">“{quote}”</p>}
      {replay && <button type="button" className="andaaza-replay" onClick={() => replay.play(replay.at)}>
        <span aria-hidden="true">▶ </span>Replay at {formatTime(replay.at)}
      </button>}
      <label htmlFor={id} className="question__label">{question}</label>
      {quantity && <>
        <p className="fineprint">Choose only what the cook confirms. These are examples.</p>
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
      <textarea ref={field} id={id} className="question__field" rows={2} value={value} maxLength={500}
        placeholder={hint ?? (quantity ? "Write your family’s amount here" : "Write the cook’s answer here")}
        aria-describedby={id + "-hint"} onChange={e => change(e.target.value)} />
      {!value.trim() && <button type="button" className="btn btn--secondary"
        aria-pressed={later} onClick={() => defer(!later)}>
        {later ? "Undo reminder" : "Ask Dadi later"}
      </button>}
      {value.trim() && onReview && <button type="button" className="btn btn--primary"
        onClick={onReview}>Review &amp; save family copy</button>}
      <p id={id + "-hint"} className="fineprint" aria-live="polite">
        {later ? "Marked to ask Dadi in this tab. The question stays open." :
          onNote ? "Kept in this tab until you save a family copy." :
          "Saved only in this browser tab. It disappears when you close it."}
      </p>
    </section>
  );
}
