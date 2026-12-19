"""Tests for the Sprint 12 local search service (s12_api.py).

Evidence levels, kept apart on purpose:
- Most classes run the real dispatch() code in-process against SimEngine, the in-memory
  OpenSearch subset simulator from test_virasat_search.py, and SimulatedPolicy, a Python mirror
  of the Cedar policies. Both are SIMULATED. They show the service logic, not real indexing or
  real Cedar decisions.
- GenuineCedarService (opt-in, VIRASAT_CEDAR_LIVE=1) swaps in a real local Cedar runtime.
- LiveOpenSearch (opt-in, VIRASAT_OPENSEARCH_LIVE=1 and VIRASAT_OPENSEARCH_URL) uses a real,
  disposable loopback node. Its full-service test also needs genuine Cedar.
Synthetic fixture data only. Nothing here contacts a network unless a live test is enabled.
"""
from __future__ import annotations

import json
import os
import threading
import unittest
from pathlib import Path
from typing import Any

import s12_api as api
import virasat_search as vs
import virasat_cedar as vc
from policy_mirror import SimulatedPolicy
from test_virasat_search import SimulatedEngine

FIXTURE = json.loads((Path(__file__).resolve().parent / "fixtures" / "synthetic_cookbook.json").read_text("utf-8"))
ALL = list(api.CONSENTABLE_FIELDS)
HOST = "127.0.0.1:8765"


class SimEngine(SimulatedEngine):
    """SIMULATED. Adds _meta storage, the read-only mapping listing and scripted outages."""

    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, Any] = {}
        self.down: set[str] = set()  # methods that fail with Unavailable
        self.calls: list[tuple[str, str]] = []
        self.on_put: Any = None

    def request(self, method: str, path: str, body: Any | None = None) -> tuple[int, Any]:
        self.calls.append((method, path))
        if method in self.down:
            raise vs.Unavailable("simulated outage")
        if method == "GET" and path == f"/{api.INDEX_PREFIX}*/_mapping":
            return 200, {n: {"mappings": {"_meta": self.meta[n]} if n in self.meta else {}}
                         for n in self.indices if n.startswith(api.INDEX_PREFIX)}
        route = path.split("?")[0].strip("/").split("/")
        if method == "PUT" and len(route) == 1 and route[0] not in self.indices:
            body = dict(body)
            meta = body["mappings"].get("_meta")
            if meta is not None:
                self.meta[route[0]] = meta
        if method == "PUT" and len(route) == 3 and self.on_put:
            self.on_put(body)
        if method == "DELETE" and len(route) == 1:
            self.meta.pop(route[0], None)
        return super().request(method, path, body)

    def session_indices(self) -> list[str]:
        return [n for n in self.indices if n.startswith(api.INDEX_PREFIX)]


class Clock:
    def __init__(self) -> None:
        self.t = 1_800_000_000.0

    def __call__(self) -> float:
        return self.t


def headers(cap: str | None = None, **over: str) -> dict[str, str]:
    h = {"X-Virasat": "1", "Host": HOST, "Origin": f"http://{HOST}", "Content-Type": "application/json",
         "Sec-Fetch-Site": "same-origin"}
    if cap:
        h["X-Virasat-Capability"] = cap
    h.update(over)
    return {k: v for k, v in h.items() if v != ""}


def body(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode()


def consented(projection: dict[str, Any], fields: list[str]) -> dict[str, Any]:
    return {"id": projection["id"], **{f: projection[f] for f in fields}}


class Harness(unittest.TestCase):
    evaluator_factory: Any = SimulatedPolicy
    simulated = True

    def setUp(self) -> None:
        self.engine = SimEngine()
        self.clock = Clock()
        self.svc = self.make()

    def make(self, **kw: Any) -> api.LocalSearchService:
        auth = vc.Authorizer(self.evaluator_factory(), allow_simulated=self.simulated)
        args = dict(enabled=True, authorizer=auth, transport=self.engine, clock=self.clock)
        args.update(kw)
        return api.LocalSearchService(**args)

    def call(self, op: str, data: Any = None, cap: str | None = None, svc: api.LocalSearchService | None = None,
             **hdr: str) -> tuple[int, dict[str, Any]]:
        raw = data if isinstance(data, bytes) else body({} if data is None else data)
        return (svc or self.svc).dispatch("POST", api.ROUTE_PREFIX + op, headers(cap, **hdr), raw)

    def start(self, fields: list[str] | None = None, svc: api.LocalSearchService | None = None) -> str:
        status, reply = self.call("session", {"consent": {"version": 1, "fields": fields or ALL}}, svc=svc)
        self.assertEqual(status, 201, reply)
        self.assertEqual(reply["maxBodyBytes"], api.MAX_BODY_BYTES)
        return reply["capability"]

    def load(self, cap: str, fields: list[str] | None = None, svc: api.LocalSearchService | None = None) -> None:
        docs = [consented(p, fields or ALL) for p in FIXTURE["projections"]]
        status, reply = self.call("sync", {"docs": docs}, cap, svc=svc)
        self.assertEqual(status, 200, reply)
        self.assertEqual(reply["indexed"], [d["id"] for d in docs])

    def ids(self, cap: str, q: str, svc: api.LocalSearchService | None = None) -> list[str]:
        status, reply = self.call("query", {"q": q}, cap, svc=svc)
        self.assertEqual(status, 200, reply)
        return reply["ids"]


class SharedCases(Harness):
    """SIMULATED engine and policy. The 37 shared cases through the real service code."""

    def test_all_shared_cases(self) -> None:
        cap = self.start()
        self.load(cap)
        self.assertEqual(len(FIXTURE["cases"]), 37)
        for case in FIXTURE["cases"]:
            with self.subTest(query=case["query"]):
                self.assertTrue(vs.same_ids(self.ids(cap, case["query"]), case["expected"]))

    def test_edit_remove_and_repeat_remove(self) -> None:
        cap = self.start()
        self.load(cap)
        life = FIXTURE["lifecycle"]
        self.assertEqual(self.call("sync", {"docs": [life["update"]]}, cap)[0], 200)
        self.assertTrue(vs.same_ids(self.ids(cap, "cumin"), life["afterUpdate"]["expected"]))
        self.assertEqual(self.call("remove", {"ids": [life["delete"]]}, cap),
                         (200, {"removed": [life["delete"]], "missing": []}))
        self.assertEqual(self.call("remove", {"ids": [life["delete"]]}, cap),
                         (200, {"removed": [], "missing": [life["delete"]]}))
        self.assertEqual(self.ids(cap, "cumin"), life["afterDelete"]["expected"])

    def test_responses_never_contain_recipe_text(self) -> None:
        cap = self.start()
        self.load(cap)
        replies = [self.call("query", {"q": q}, cap)[1] for q in ("ghee", "winter", "पनीर", "")]
        text = json.dumps(replies, ensure_ascii=False)
        for word in ("ghee", "Nani", "winter", "पनीर", "carrot"):
            self.assertNotIn(word, text)


class Consent(Harness):
    def test_only_consented_fields_are_indexed(self) -> None:
        cap = self.start(["title", "cook"])
        status, reply = self.call("sync", {"docs": [FIXTURE["projections"][0]]}, cap)
        self.assertEqual(status, 403, reply)  # Cedar: answers, cues ... were not consented
        self.assertEqual(self.call("sync", {"docs": [{"id": "fx-halwa", "title": "Halwa"}]}, cap)[1]["code"],
                         "field_not_consented")
        self.load(cap, ["title", "cook"])
        (name,) = self.engine.session_indices()
        stored = self.engine.indices[name]["fx-halwa"]
        self.assertEqual(stored["ingredients"], [])
        self.assertEqual(stored["answers"], [])
        self.assertEqual(stored["memory"], "")
        self.assertEqual(self.ids(cap, "ghee"), [])  # only in ingredients and steps, not shared
        self.assertEqual(self.ids(cap, "नानी"), ["fx-halwa"])  # cook was shared
        self.assertEqual(self.engine.meta[name]["fields"], ["cook", "title"])

    def test_consent_shape_is_strict(self) -> None:
        for bad in ({}, {"consent": {"version": 1, "fields": []}}, {"consent": {"version": 2, "fields": ["title"]}},
                    {"consent": {"version": 1, "fields": ["title", "title"]}},
                    {"consent": {"version": 1, "fields": ["evidence"]}},
                    {"consent": {"version": 1, "fields": ["title"]}, "owner": "someone"},
                    {"consent": {"version": 1, "fields": ["title"], "index": "existing-user-index"}},
                    {"consent": {"version": 1, "fields": ["title"]}, "role": "admin"}):
            with self.subTest(bad=bad):
                self.assertEqual(self.call("session", bad)[0], 400)
        self.assertEqual(self.engine.session_indices(), [])

    def test_client_claims_and_forbidden_content_are_rejected(self) -> None:
        cap = self.start()
        good = FIXTURE["projections"][0]
        for bad in ({"docs": [good], "index": "existing-user-index"}, {"docs": [{**good, "evidence": ["x"]}]},
                    {"docs": [{**good, "owner": "b"}]}, {"docs": [{**good, "memory": "https://example.invalid"}]},
                    {"docs": [{**good, "id": "../x"}]}, {"docs": [{**good, "answers": ["blob:abc"]}]},
                    {"docs": []}, {"docs": [good] * (api.MAX_DOCS_PER_SYNC + 1)}):
            with self.subTest(bad=str(bad)[:60]):
                self.assertIn(self.call("sync", bad, cap)[0], (400, 403))
        self.assertEqual(self.engine.indices["existing-user-index"], {"keep": {}})
        self.assertEqual(self.engine.indices[self.engine.session_indices()[0]], {})


class Boundary(Harness):
    def test_headers_origin_and_limits(self) -> None:
        good = body({"consent": {"version": 1, "fields": ["title"]}})
        cases = [
            (headers(**{"X-Virasat": ""}), good, 403),
            (headers(**{"X-Virasat": "0"}), good, 403),
            (headers(Origin="http://evil.example"), good, 403),
            (headers(Origin="null"), good, 403),
            (headers(Origin=""), good, 403),
            (headers(Origin="https://127.0.0.1:8765"), good, 403),
            (headers(Host="evil.example:8765", Origin="http://evil.example:8765"), good, 403),
            (headers(Host="192.168.1.5:8765", Origin="http://192.168.1.5:8765"), good, 403),
            (headers(**{"Sec-Fetch-Site": "cross-site"}), good, 403),
            (headers(**{"X-Forwarded-For": "10.0.0.1"}), good, 403),
            (headers(Forwarded="for=10.0.0.1"), good, 403),
            (headers(**{"Content-Type": "text/plain"}), good, 415),
            (headers(**{"Content-Length": "5"}), good, 400),
            (headers(), b"x" * (api.MAX_BODY_BYTES + 1), 413),
            (headers(), b'{"consent": 1, "consent": 2}', 400),
            (headers(), b'{"q": NaN}', 400),
            (headers(), b"[1]", 400),
            (headers(), b"\xff", 400),
        ]
        for h, raw, status in cases:
            with self.subTest(h=h, size=len(raw)):
                self.assertEqual(self.svc.dispatch("POST", "/api/local-search/session", h, raw)[0], status)
        dup = list(headers().items()) + [("origin", f"http://{HOST}")]
        self.assertEqual(self.svc.dispatch("POST", "/api/local-search/session", dup, good)[0], 400)
        self.assertEqual(self.svc.dispatch("GET", "/api/local-search/session", headers(), good)[0], 405)
        for path in ("/api/local-search/session?x=1", "/api/local-search/../analyze", "/api/local-search/drop"):
            self.assertEqual(self.svc.dispatch("POST", path, headers(), good)[0], 404)
        self.assertEqual(self.engine.calls, [], "no rejected request reached the engine")
        lower = {k.lower(): v for k, v in headers().items()}
        upper = {k.upper(): v for k, v in headers().items()}
        self.assertEqual(self.svc.dispatch("POST", "/api/local-search/session", lower, good)[0], 201)
        self.assertEqual(self.svc.dispatch("POST", "/api/local-search/session", upper, good)[0], 201)

    def test_body_cap_is_inclusive(self) -> None:
        cap = self.start()
        q = {"q": "chai"}
        raw = body(q)
        raw = raw[:-1] + b" " * (api.MAX_BODY_BYTES - len(raw)) + b"}"
        self.assertEqual(len(raw), api.MAX_BODY_BYTES)
        self.assertEqual(self.call("query", raw, cap)[0], 200)

    def test_off_states_never_touch_the_engine(self) -> None:
        for svc, code in ((self.make(enabled=False), "disabled"), (self.make(authorizer=None), "no_evaluator"),
                          (self.make(transport=None), "not_configured")):
            status, reply = self.call("session", {"consent": {"version": 1, "fields": ["title"]}}, svc=svc)
            self.assertEqual((status, reply["code"]), (503, code))
            self.assertEqual(self.call("query", {"q": "chai"}, "x" * 43, svc=svc)[1]["code"], code)
        self.assertEqual(self.engine.calls, [])

    def test_simulated_policy_needs_explicit_test_opt_in(self) -> None:
        with self.assertRaises(vc.CedarUnavailable):
            vc.Authorizer(SimulatedPolicy())

    def test_constructor_refuses_remote_hosts_and_unbounded_ttl(self) -> None:
        for hosts in (("example.com:80",), ("0.0.0.0:8765",), ()):
            with self.assertRaises(ValueError):
                self.make(allowed_hosts=hosts)
        for ttl in (0, api.MAX_TTL_S + 1):
            with self.assertRaises(ValueError):
                self.make(ttl_s=ttl)

    def test_session_limit(self) -> None:
        for _ in range(api.MAX_SESSIONS):
            self.start(["title"])
        status, reply = self.call("session", {"consent": {"version": 1, "fields": ["title"]}})
        self.assertEqual((status, reply["code"]), (429, "busy"))


class Isolation(Harness):
    def test_cross_session_and_forged_capabilities(self) -> None:
        a, b = self.start(), self.start()
        self.load(a)
        self.assertEqual(self.ids(b, "chai"), [])
        self.assertEqual(self.call("remove", {"ids": ["fx-chai"]}, b)[1], {"removed": [], "missing": ["fx-chai"]})
        self.assertEqual(self.ids(a, "chai"), ["fx-chai"])
        for forged in ("A" * 43, a[:-1] + ("A" if a[-1] != "A" else "B"), "short", ""):
            self.assertEqual(self.call("query", {"q": "chai"}, forged)[0], 401)
        self.assertEqual(len(set(self.engine.session_indices())), 2)

    def test_cedar_denies_a_mismatched_binding(self) -> None:
        # Corrupt the stored binding: Cedar must deny even though the capability is valid.
        a = self.start()
        c = self.svc._by_cap[api._hash(a)]
        c.sid = "e" * 32
        status, reply = self.svc.dispatch("POST", "/api/local-search/query", headers(a), body({"q": "x"}))
        self.assertEqual((status, reply["code"]), (403, "denied"))

    def test_denial_from_a_broken_evaluator_blocks_every_operation(self) -> None:
        class Broken:
            genuine = True
            name = "broken"

            def is_authorized(self, *_: Any) -> bool:
                raise RuntimeError("policy failed to load")

        svc = self.make(authorizer=vc.Authorizer(Broken()))
        status, reply = self.call("session", {"consent": {"version": 1, "fields": ["title"]}}, svc=svc)
        self.assertEqual((status, reply["code"]), (403, "denied"))
        self.assertEqual(self.engine.session_indices(), [])
        # A working session whose evaluator then breaks cannot read, write or delete documents.
        cap = self.start()
        self.load(cap)
        self.svc.authorizer = vc.Authorizer(Broken())
        before = len(self.engine.calls)
        for op, data in (("query", {"q": "chai"}), ("sync", {"docs": [FIXTURE["projections"][0]]}),
                         ("remove", {"ids": ["fx-chai"]})):
            self.assertEqual(self.call(op, data, cap)[0], 403)
        self.assertEqual([c for c in self.engine.calls[before:] if "_doc" in c[1] or "_search" in c[1]], [])
        status, reply = self.call("revoke", {}, cap)
        self.assertEqual((status, reply["pending"]), (202, True), "cleanup is pending, not silently claimed")


class Lifecycle(Harness):
    def test_expiry_denies_and_cleans_up(self) -> None:
        cap = self.start()
        self.load(cap)
        self.clock.t += api.SESSION_TTL_S
        status, reply = self.call("query", {"q": "chai"}, cap)
        self.assertEqual((status, reply["code"], reply["erased"]), (410, "expired", True))
        self.assertEqual(self.engine.session_indices(), [])
        self.assertEqual(self.call("sync", {"docs": [FIXTURE["projections"][0]]}, cap)[0], 410)
        self.assertEqual(self.engine.session_indices(), [], "a late sync did not recreate the index")

    def test_sweep_removes_expired_sessions_without_requests(self) -> None:
        cap = self.start()
        self.load(cap)
        self.clock.t += api.SESSION_TTL_S + 1
        self.assertEqual(self.svc.sweep()["erased"], 1)
        self.assertEqual(self.engine.session_indices(), [])
        self.assertEqual(self.call("query", {"q": "chai"}, cap)[1]["code"], "expired")

    def test_revoke_then_late_sync_is_refused(self) -> None:
        cap = self.start()
        self.load(cap)
        self.assertEqual(self.call("revoke", {}, cap), (200, {"erased": True, "found": True}))
        self.assertEqual(self.engine.session_indices(), [])
        for op, data in (("sync", {"docs": [FIXTURE["projections"][0]]}), ("query", {"q": "chai"}),
                         ("remove", {"ids": ["fx-chai"]})):
            self.assertEqual(self.call(op, data, cap)[0], 410)
        self.assertEqual(self.engine.session_indices(), [])
        self.assertEqual(self.call("revoke", {}, cap)[0], 200)

    def test_revoke_during_an_in_flight_sync(self) -> None:
        cap = self.start()
        entered, release = threading.Event(), threading.Event()
        first = []

        def hold(_: Any) -> None:
            if not first:
                first.append(1)
                entered.set()
                release.wait(5)

        self.engine.on_put = hold
        out: dict[str, Any] = {}
        docs = [consented(p, ALL) for p in FIXTURE["projections"]]
        t = threading.Thread(target=lambda: out.update(r=self.call("sync", {"docs": docs}, cap)))
        t.start()
        self.assertTrue(entered.wait(5))
        r = threading.Thread(target=lambda: out.update(v=self.call("revoke", {}, cap)))
        r.start()
        while not self.svc._by_cap[api._hash(cap)].revoked:
            pass
        release.set()
        t.join(5)
        r.join(5)
        self.assertEqual(out["r"][0], 410)
        self.assertEqual(out["r"][1]["indexed"], ["fx-halwa"], "it stopped after the document in progress")
        self.assertEqual(out["v"][0], 200)
        self.assertEqual(self.engine.session_indices(), [])

    def test_pending_cleanup_and_retry(self) -> None:
        cap = self.start()
        self.load(cap)
        self.engine.down.add("DELETE")
        status, reply = self.call("revoke", {}, cap)
        self.assertEqual((status, reply["erased"], reply["pending"]), (202, False, True))
        self.assertEqual(self.call("query", {"q": "chai"}, cap)[0], 410, "no reads while cleanup is pending")
        self.engine.down.clear()
        self.assertEqual(self.call("revoke", {}, cap), (200, {"erased": True, "found": True}))
        self.assertEqual(self.engine.session_indices(), [])

    def test_engine_outage_reports_unavailable(self) -> None:
        cap = self.start()
        self.engine.down.add("PUT")
        status, reply = self.call("sync", {"docs": [FIXTURE["projections"][0]]}, cap)
        self.assertEqual((status, reply["code"], reply["indexed"]), (503, "unavailable", []))
        self.engine.down = {"POST"}
        self.assertEqual(self.call("query", {"q": "chai"}, cap)[1]["code"], "unavailable")

    def test_restart_revocation_and_orphan_sweep_leave_foreign_indices_alone(self) -> None:
        old = self.start()
        self.load(old)
        other = self.start(["title"])
        foreign = api.INDEX_PREFIX + "f" * 24
        self.engine.indices[foreign] = {"x": {}}  # matches the pattern but carries no tag
        restarted = self.make()
        self.assertEqual(self.call("query", {"q": "chai"}, old, svc=restarted)[1]["code"], "unknown_session")
        self.assertEqual(self.call("revoke", {}, old, svc=restarted), (200, {"erased": True, "found": True}))
        self.assertEqual(len(self.engine.session_indices()), 2)
        self.assertEqual(self.call("revoke", {}, "Z" * 43, svc=restarted), (200, {"erased": True, "found": False}))
        self.assertEqual(restarted.sweep()["orphans"], 0, "the other session is still live")
        self.clock.t += api.SESSION_TTL_S + 1
        self.assertEqual(restarted.sweep()["orphans"], 1)
        self.assertEqual(self.engine.session_indices(), [foreign])
        self.assertIn("existing-user-index", self.engine.indices)
        self.assertEqual(self.call("query", {"q": "chai"}, other, svc=restarted)[1]["code"], "unknown_session")

    def test_session_index_keeps_ownership_rules(self) -> None:
        for bad in ("existing-user-index", vs.TEST_INDEX_PREFIX + "x", api.INDEX_PREFIX + "../x",
                    api.INDEX_PREFIX + "A" * 24):
            with self.assertRaises(vs.RefusedOperation):
                api.SessionIndex(self.engine, bad, {})
        with self.assertRaises(vs.RefusedOperation):
            vs.CookbookIndex(self.engine, api.INDEX_PREFIX + "a" * 24)
        idx = api.SessionIndex(self.engine, api.INDEX_PREFIX + "a" * 24, {"tag": api.META_TAG})
        with self.assertRaises(vs.RefusedOperation):
            idx.drop()


class Wiring(unittest.TestCase):
    def test_from_env_keeps_indexing_off_without_every_piece(self) -> None:
        svc = api.from_env({})
        self.assertFalse(svc.available)
        self.assertEqual(svc.dispatch("POST", "/api/local-search/session", headers(),
                                      body({"consent": {"version": 1, "fields": ["title"]}}))[1]["code"], "disabled")
        svc = api.from_env({"VIRASAT_LOCAL_SEARCH": "1", "VIRASAT_CEDAR": "off",
                            "VIRASAT_OPENSEARCH_URL": "https://127.0.0.1:9200"})
        self.assertIsNone(svc.authorizer)
        self.assertIn("off", svc.reason)
        svc = api.from_env({"VIRASAT_LOCAL_SEARCH": "1", "VIRASAT_CEDAR": "off",
                            "VIRASAT_OPENSEARCH_URL": "https://search.example.com:9200"})
        self.assertIsNone(svc.transport)
        with self.assertRaises(ValueError):
            api.from_env({"VIRASAT_LOCAL_SEARCH_HOSTS": "example.com:80"})

    def test_module_dispatch_signature(self) -> None:
        self.assertTrue(callable(api.dispatch))
        self.assertEqual(api.MAX_BODY_BYTES, 262_144)


def _genuine() -> tuple[Any, str]:
    if os.environ.get("VIRASAT_CEDAR_LIVE") != "1":
        return None, "Genuine Cedar not requested (VIRASAT_CEDAR_LIVE=1); service ran with the simulated policy only."
    ev, why = vc.load_evaluator()
    return (ev, why) if ev else (None, f"No local Cedar runtime: {why}")


_EV, _EV_WHY = _genuine()


@unittest.skipIf(_EV is None, _EV_WHY)
class GenuineCedarService(SharedCases, Isolation, Lifecycle, Consent):
    """Real Cedar runtime with the simulated engine. Real authorization, simulated indexing."""

    evaluator_factory = staticmethod(lambda: _EV)
    simulated = False


_LIVE = os.environ.get("VIRASAT_OPENSEARCH_LIVE") == "1" and bool(os.environ.get("VIRASAT_OPENSEARCH_URL"))
_LIVE_WHY = ("No disposable local OpenSearch configured (VIRASAT_OPENSEARCH_LIVE=1 and VIRASAT_OPENSEARCH_URL); "
             "real per-session indexing remains unverified.")


@unittest.skipUnless(_LIVE, _LIVE_WHY)
class LiveOpenSearch(unittest.TestCase):
    """Real loopback node. Creates only virasat-s12-session-<hex> indices and removes them."""

    def transport(self) -> vs.LoopbackTransport:
        import smoke
        t = smoke.transport_from_env(os.environ.get("VIRASAT_OPENSEARCH_ALLOW_HTTP") == "1")
        assert t is not None
        return t

    def test_session_index_on_a_real_node(self) -> None:
        import secrets
        t = self.transport()
        name = api.INDEX_PREFIX + secrets.token_hex(12)
        meta = {"tag": api.META_TAG, "v": 1, "owner": "0" * 64, "sid": "a" * 32, "expiresAt": 1, "fields": ALL}
        idx = api.SessionIndex(t, name, meta)
        try:
            idx.create()
            self.assertEqual(api.list_session_indices(t).get(name), meta)
            idx.put_all(FIXTURE["projections"])
            for case in FIXTURE["cases"]:
                with self.subTest(query=case["query"]):
                    self.assertTrue(vs.same_ids(idx.search(case["query"]), case["expected"]))
        finally:
            if idx.created:
                idx.drop()
        self.assertNotIn(name, api.list_session_indices(t))

    @unittest.skipIf(_EV is None, _EV_WHY)
    def test_full_service_with_genuine_cedar(self) -> None:
        clock = Clock()
        import time
        clock.t = time.time()
        svc = api.LocalSearchService(enabled=True, authorizer=vc.Authorizer(_EV), transport=self.transport(),
                                     clock=clock)
        h = Harness("run")
        h.svc = svc
        cap = h.start()
        try:
            h.load(cap)
            for case in FIXTURE["cases"]:
                self.assertTrue(vs.same_ids(h.ids(cap, case["query"]), case["expected"]), case["query"])
        finally:
            self.assertEqual(h.call("revoke", {}, cap)[0], 200)


if __name__ == "__main__":
    unittest.main()
