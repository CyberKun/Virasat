"""Opt-in smoke test against a preconfigured loopback OpenSearch instance. Synthetic data only.

From the repository root:

    $env:VIRASAT_OPENSEARCH_URL = "https://127.0.0.1:9200"
    $env:VIRASAT_OPENSEARCH_USER = "<local user>"        # optional, read from the environment
    $env:VIRASAT_OPENSEARCH_PASSWORD = "<local password>" # optional, never printed
    $env:VIRASAT_OPENSEARCH_CA = "<path to the local CA>" # optional, for a self-signed local cert
    .\\local.ps1 integrations/opensearch/smoke.py --run

Plain http needs --allow-http and still only reaches loopback. The script creates one index
named virasat-s11-test-<random>, indexes the shared synthetic fixture, checks every case,
updates and deletes one document, and removes only that index. Exit codes: 0 pass, 1 mismatch
or engine error, 2 not configured (nothing was contacted).
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import virasat_search as vs  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "synthetic_cookbook.json"


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def run_smoke(transport: vs.Transport, fixture: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the parity scenario on a fresh disposable index. Always drops the index it created."""
    fx = fixture or load_fixture()
    index = vs.CookbookIndex(transport, vs.new_test_index_name())
    results: list[dict[str, Any]] = []
    report: dict[str, Any] = {"index": index.index, "results": results, "passed": False}
    try:
        started = time.perf_counter()
        index.create()
        index.put_all(fx["projections"])
        report["create_and_load_ms"] = round((time.perf_counter() - started) * 1000, 2)
        known = [p["id"] for p in fx["projections"]]
        for case in fx["cases"]:
            started = time.perf_counter()
            got = index.search(case["query"], known_ids=known)
            results.append({"query": case["query"], "expected": case["expected"], "got": got,
                            "ms": round((time.perf_counter() - started) * 1000, 3),
                            "ok": vs.same_ids(got, case["expected"])})
        if results:
            report["median_query_ms"] = statistics.median(row["ms"] for row in results)
        life = fx["lifecycle"]
        index.put(life["update"])
        got = index.search(life["afterUpdate"]["query"], known_ids=known)
        results.append({"step": "update", **life["afterUpdate"], "got": got,
                        "ok": vs.same_ids(got, life["afterUpdate"]["expected"])})
        removed = index.remove(life["delete"])
        got = index.search(life["afterDelete"]["query"], known_ids=known)
        results.append({"step": "delete", "removed": removed, **life["afterDelete"], "got": got,
                        "ok": removed and vs.same_ids(got, life["afterDelete"]["expected"])})
        results.append({"step": "delete-again", "ok": index.remove(life["delete"]) is False})
        report["passed"] = all(r["ok"] for r in results)
    finally:
        if index.created:
            index.drop()
        report["dropped"] = not index.created
    return report


def transport_from_env(allow_http: bool) -> vs.LoopbackTransport | None:
    url = os.environ.get("VIRASAT_OPENSEARCH_URL")
    if not url:
        return None
    return vs.LoopbackTransport(
        url,
        username=os.environ.get("VIRASAT_OPENSEARCH_USER") or None,
        password=os.environ.get("VIRASAT_OPENSEARCH_PASSWORD") or None,
        ca_file=os.environ.get("VIRASAT_OPENSEARCH_CA") or None,
        allow_http=allow_http,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", action="store_true", help="actually contact the configured loopback engine")
    parser.add_argument("--allow-http", action="store_true", help="permit plain http to a loopback engine")
    args = parser.parse_args(argv)
    if not args.run:
        print("Not run: pass --run to contact the configured loopback OpenSearch instance.")
        return 2
    try:
        transport = transport_from_env(args.allow_http)
    except vs.SearchError as err:
        print(f"Not run: {err}")
        return 2
    if transport is None:
        print("Not run: VIRASAT_OPENSEARCH_URL is not set. Real indexing remains unverified.")
        return 2
    try:
        report = run_smoke(transport)
    except vs.SearchError as err:
        print(f"Failed: {type(err).__name__}: {err}")
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] and report["dropped"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
