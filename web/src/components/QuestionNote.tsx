import { useEffect, useId, useState } from "react";

interface Props {
  onNote?: (value: string) => void;
  question: string;
  /** Unique per recipe and step, used for this tab's sessionStorage only. */
  storageKey: string;
}

function read(key: string): string {
  try {
    return sessionStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

/** Missing information the video didn't give. Notes live only in this browser tab. */
export function QuestionNote({ question, storageKey, onNote }: Props) {
  const id = useId();
  const [value, setValue] = useState(() => read(storageKey));

  useEffect(() => setValue(read(storageKey)), [storageKey]);

  const change = (next: string) => {
    setValue(next);
    onNote?.(next);
    try {
      if (next) sessionStorage.setItem(storageKey, next);
      else sessionStorage.removeItem(storageKey);
    } catch {
      // Storage can be unavailable (private mode); the note still works in memory.
    }
  };

  return (
    <div className="question">
      <p className="kicker kicker--missing">Not said in the video</p>
      <label htmlFor={id} className="question__label">
        {question}
      </label>
      <textarea
        id={id}
        className="question__field"
        rows={2}
        value={value}
        maxLength={500}
        placeholder="Ask the cook, then write it here (optional)"
        aria-describedby={`${id}-hint`}
        onChange={(e) => change(e.target.value)}
      />
      <p id={`${id}-hint`} className="fineprint">
        {onNote ? "Kept in this tab until you save a family copy." :
          "Saved only in this browser tab. It disappears when you close it."}
      </p>
    </div>
  );
}
