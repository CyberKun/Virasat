/**
 * The saved real recording: a CC BY 3.0 pasta excerpt processed in advance by
 * the local pipeline (contracts/pasta.json). It is pasta, not halwa.
 */
import { useEffect, useState } from "react";
import notes from "../../../contracts/pasta.json";
import { parseRecipe } from "./api";
import { publicDemo } from "./site";

// The public host can ignore Range headers. A single document-scoped blob
// lets the player and frame thumbnails seek independently on those hosts.
let clip: Promise<string> | undefined;
export function useRecordingUrl(enabled = true) {
  const [url, setUrl] = useState<string | undefined>(publicDemo ? undefined : "/laura-pasta-75.webm");
  useEffect(() => {
    if (!publicDemo || !enabled) return;
    const src = import.meta.env.BASE_URL + "laura-pasta.mp4";
    clip ??= fetch(src).then(response => {
      if (!response.ok) throw new Error("Clip unavailable");
      return response.blob();
    }).then(blob => URL.createObjectURL(blob));
    let active = true;
    clip.then(value => { if (active) setUrl(value); }, () => {
      clip = undefined;
      if (active) setUrl(src);
    });
    return () => { active = false; };
  }, [enabled]);
  return enabled ? url : undefined;
}

/** The step whose spoken line and nearby frame agree ("Combine them." / stirring). */
export const RECORDING_START_STEP = "s4";
export const RECORDING_NOTES_KEY = "recording:laura-pasta-75";

export const recording = parseRecipe(notes);

export function RecordingCredit({ className = "fineprint" }: { className?: string }) {
  return (
    <p className={className}>
      First 75 seconds of{" "}
      <a href="https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm">
        Cooking with Laura Homemade Pasta
      </a>{" "}
      by Northampton Community Television ·{" "}
      <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>. {publicDemo ? "Trimmed, transcribed and compressed." : "Trimmed and transcribed."}
    </p>
  );
}
