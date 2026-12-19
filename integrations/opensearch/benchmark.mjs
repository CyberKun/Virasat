// Node 24+ with --expose-gc. Uses only the shared, synthetic cookbook.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { indexEntry, parseSearchQuery, matchRecord, projectEntry } from "../../web/src/lib/s11Search.ts";

const fixture = JSON.parse(readFileSync(new URL("./fixtures/synthetic_cookbook.json", import.meta.url)));
const { entries, cases } = fixture;
assert.deepEqual(entries.map(projectEntry), fixture.projections);
const fold = text => text.normalize("NFKC").toLocaleLowerCase();
function legacy(rows, query) {
  const q = fold(query.trim());
  return rows.filter(({ edits: e, original }) =>
    !q || fold([e.title, e.cook, e.memory, original.title].join(" ")).includes(q));
}
function current(rows, query) {
  const q = parseSearchQuery(query);
  return rows.filter(row => matchRecord(row, q).matched);
}
function score(rows, search) {
  return cases.filter(({query, expected}) =>
    JSON.stringify(search(rows, query).map(row => row.id)) === JSON.stringify(expected)).length;
}
const passed = score(entries.map(indexEntry), current);
console.log({legacy: score(entries, legacy), current: passed, total: cases.length});
assert.equal(passed, cases.length);
const rows = Array.from({length: 400}, (_, i) => ({...entries[i % entries.length], id: String(i)}));
function medianMs(fn) {
  const times = [];
  for (let i = 0; i < 25; i++) {
    const start = performance.now();
    fn();
    if (i >= 5) times.push(performance.now() - start);
  }
  times.sort((a,b) => a-b);
  return (times[9] + times[10]) / 2;
}
const buildMs = medianMs(() => rows.map(indexEntry));
global.gc();
const before = process.memoryUsage().heapUsed;
const records = rows.map(indexEntry);
global.gc();
const indexKiB = (process.memoryUsage().heapUsed - before) / 1024;
const perQuery = (data, search) =>
  medianMs(() => cases.forEach(c => search(data, c.query))) / cases.length;
console.log({rows: rows.length, buildMs, indexKiB, legacyMs: perQuery(rows, legacy),
  currentMs: perQuery(records, current)});
console.log({rows: entries.length, legacyMs: perQuery(entries, legacy),
  currentMs: perQuery(entries.map(indexEntry), current)});
