// The distributed parts reassemble to the exact bytes used by the benchmark.
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const expected = "88ac54633c2f9f24ddd53ab8431dce5e8dd5a1b68da78725de0cbd1f12fabd14";
const target = new URL("./public/laura-pasta-75.webm", import.meta.url);
const hash = bytes => createHash("sha256").update(bytes).digest("hex");
if (existsSync(target)) {
  if (hash(readFileSync(target)) !== expected) throw Error("Unexpected recording in public/. Check it before continuing.");
} else {
  const bytes = Buffer.concat(Array.from({ length: 6 }, (_, i) =>
    readFileSync(new URL(`./recording/pasta-${i}.part`, import.meta.url))));
  if (hash(bytes) !== expected) throw Error("Recording checksum failed. Restore the six parts from Git.");
  // The benchmark directory is absent in a fresh checkout.
  mkdirSync(new URL("./public/", import.meta.url), { recursive: true });
  writeFileSync(target, bytes, { flag: "wx" });
}
