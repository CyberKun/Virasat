/**
 * The saved real recording: a CC BY 3.0 pasta excerpt processed in advance by
 * the local pipeline (contracts/pasta.json). It is pasta, not halwa.
 */
import notes from "../../../contracts/pasta.json";
import { parseRecipe } from "./api";

export const RECORDING_SRC = "/laura-pasta-75.webm";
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
      <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>. Trimmed and transcribed.
    </p>
  );
}
