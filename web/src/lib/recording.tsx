import notes from "../../../contracts/pasta.json";
import { parseRecipe } from "./api";

// Recorded analysis of the licensed excerpt. Only the walkthrough loads media.
export const recording = /* @__PURE__ */ parseRecipe(notes);

export function RecordingCredit({ className = "fineprint" }: { className?: string }) {
  return (
    <p className={className}>
      First 75 seconds of{" "}
      <a href="https://commons.wikimedia.org/wiki/File:Cooking_with_Laura_Homemade_Pasta.webm">
        Cooking with Laura Homemade Pasta
      </a>{" "}
      by Northampton Community Television ·{" "}
      <a href="https://creativecommons.org/licenses/by/3.0/">CC BY 3.0</a>. Trimmed, transcoded and captioned.
    </p>
  );
}
