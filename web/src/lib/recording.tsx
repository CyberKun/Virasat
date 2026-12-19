import notes from "../../../contracts/pasta.json";
import { parseRecipe } from "./api";

// Legacy entries carry their own evidence. No playable clip is distributed.
export function useRecordingUrl(_enabled: boolean): string | undefined {
  return undefined;
}

// Contract fixture for reader tests only.
export const recording = /* @__PURE__ */ parseRecipe(notes);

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
