"""Offline tests for the optional OpenSearch adapter.

Nothing here contacts a network. FakeTransport scripts replies; SimulatedEngine is an
in-memory evaluator of only the query subset the adapter emits. It proves the query logic
and normalization agree with the browser fixture. It is not OpenSearch and passing it does
not verify real indexing (see test_live_local.py).
"""
from __future__ import annotations

import json
import re
import socket
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

import smoke
import virasat_search as vs

FIXTURE = json.loads((Path(__file__).resolve().parent / "fixtures" / "synthetic_cookbook.json").read_text("utf-8"))
INDEX = vs.TEST_INDEX_PREFIX + "unit"


class FakeTransport:
    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str, Any]] = []

    def request(self, method: str, path: str, body: Any | None = None) -> tuple[int, Any]:
        self.calls.append((method, path, body))
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


def _wildcard_match(pattern: str, value: str) -> bool:
    out, i = [], 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "\\" and i + 1 < len(pattern):
            out.append(re.escape(pattern[i + 1]))
            i += 2
            continue
        out.append(".*" if ch == "*" else "." if ch == "?" else re.escape(ch))
        i += 1
    return re.fullmatch("".join(out), value, re.DOTALL) is not None


class SimulatedEngine:
    """In-memory stand-in for the DSL subset used by the adapter. Labelled simulated, never live."""

    def __init__(self) -> None:
        self.indices: dict[str, dict[str, dict[str, Any]]] = {"existing-user-index": {"keep": {}}}
        self.properties: set[str] = set()

    def request(self, method: str, path: str, body: Any | None = None) -> tuple[int, Any]:
        route = path.split("?")[0].strip("/").split("/")
        name = route[0]
        if method == "PUT" and len(route) == 1:
            if name in self.indices:
                return 400, {"error": {"type": "resource_already_exists_exception"}}
            self.properties = set(body["mappings"]["properties"])
            self.indices[name] = {}
            return 200, {"acknowledged": True}
        if name not in self.indices:
            return 404, {"error": {"type": "index_not_found_exception"}}
        docs = self.indices[name]
        if method == "DELETE" and len(route) == 1:
            del self.indices[name]
            return 200, {"acknowledged": True}
        if method == "PUT" and route[1] == "_doc":
            if not set(body) <= self.properties:
                return 400, {"error": {"type": "strict_dynamic_mapping_exception"}}
            result = "updated" if route[2] in docs else "created"
            docs[route[2]] = body
            return (200 if result == "updated" else 201), {"result": result}
        if method == "DELETE" and route[1] == "_doc":
            if docs.pop(route[2], None) is None:
                return 404, {"result": "not_found"}
            return 200, {"result": "deleted"}
        if method == "POST" and route[1] == "_search":
            hits = [{"_id": i} for i, d in docs.items() if self._eval(body["query"], d)]
            return 200, {"hits": {"hits": hits[: body["size"]]}}
        return 400, {"error": {"type": "unsupported"}}

    def _eval(self, q: dict[str, Any], doc: dict[str, Any]) -> bool:
        (kind, arg), = q.items()
        if kind == "match_all":
            return True
        if kind == "terms":
            (field, values), = arg.items()
            have = doc[field] if isinstance(doc[field], list) else [doc[field]]
            return any(v in have for v in values)
        if kind == "wildcard":
            (field, spec), = arg.items()
            return _wildcard_match(spec["value"], doc[field])
        if kind == "multi_match":
            return True  # scoring only
        if kind == "bool":
            required = arg.get("filter", []) + arg.get("must", [])
            if not all(self._eval(c, doc) for c in required):
                return False
            should = arg.get("should", [])
            least = arg.get("minimum_should_match", 0 if required else 1)
            return sum(self._eval(c, doc) for c in should) >= (least if should else 0)
        raise AssertionError(f"unexpected query clause {kind}")


class NormalizationParity(unittest.TestCase):
    def test_aliases_match_the_browser_fixture(self) -> None:
        self.assertEqual([list(g) for g in vs.ALIASES], FIXTURE["aliases"])
        for group in vs.ALIASES:
            for word in group:
                self.assertEqual(vs.tokens(word), [word], word)

    def test_tokens_match_the_browser_fixture(self) -> None:
        for doc in FIXTURE["projections"]:
            self.assertEqual(vs.projection_tokens(doc), FIXTURE["tokens"][doc["id"]], doc["id"])

    def test_normalization_keeps_vowel_marks_and_folds_safe_variants(self) -> None:
        self.assertEqual(vs.tokens("ज़ीरा"), ["जीरा"])
        self.assertNotEqual(vs.tokens("चीनी"), vs.tokens("चिनी"))
        self.assertEqual(vs.tokens("२ कप, Nani’s  GHEE!!"), ["2", "कप", "nanis", "ghee"])
        self.assertEqual(vs.tokens("pa\u200dneer"), ["paneer"])
        self.assertEqual(vs.tokens("unsalted"), ["unsalted"])


class SimulatedParity(unittest.TestCase):
    """Browser rule versus adapter DSL on the same fixture, evaluated in memory."""

    def setUp(self) -> None:
        self.engine = SimulatedEngine()
        self.index = vs.CookbookIndex(self.engine, INDEX)
        self.index.create()
        self.index.put_all(FIXTURE["projections"])

    def test_every_fixture_case(self) -> None:
        for case in FIXTURE["cases"]:
            with self.subTest(query=case["query"]):
                self.assertTrue(vs.same_ids(self.index.search(case["query"]), case["expected"]))

    def test_update_delete_and_stale_ids(self) -> None:
        life = FIXTURE["lifecycle"]
        self.index.put(life["update"])
        self.assertTrue(vs.same_ids(self.index.search("cumin"), life["afterUpdate"]["expected"]))
        self.assertTrue(self.index.remove(life["delete"]))
        self.assertFalse(self.index.remove(life["delete"]))
        self.assertEqual(self.index.search("cumin"), life["afterDelete"]["expected"])
        # A browser that already removed fx-chai drops it from engine results.
        self.assertEqual(self.index.search("winter", known_ids=["fx-halwa"]), ["fx-halwa"])

    def test_smoke_scenario_drops_only_its_own_index(self) -> None:
        engine = SimulatedEngine()
        report = smoke.run_smoke(engine, FIXTURE)
        self.assertTrue(report["passed"], report)
        self.assertTrue(report["dropped"])
        self.assertEqual(set(engine.indices), {"existing-user-index"})


class AdapterSafety(unittest.TestCase):
    def test_mapping_is_strict_without_stemming_or_stop_words(self) -> None:
        body = vs.index_body()
        self.assertEqual(body["mappings"]["dynamic"], "strict")
        text = json.dumps(body)
        for banned in ("stemmer", "stop", "english", "fuzzy", "ngram"):
            self.assertNotIn(banned, text)
        self.assertEqual(body["mappings"]["properties"]["tokens"], {"type": "keyword"})

    def test_queries_are_bounded_and_structured(self) -> None:
        body = vs.build_search("chai OR *:* \\ ?")
        text = json.dumps(body)
        self.assertNotIn("query_string", text)
        self.assertLessEqual(body["size"], vs.MAX_RESULTS)
        wildcard = body["query"]["bool"]["filter"][0]["bool"]["should"][0]["wildcard"]["legacy"]["value"]
        self.assertEqual(wildcard, "*chai or \\*:\\* \\\\ \\?*")
        self.assertEqual(vs.build_search("   ")["query"], {"match_all": {}})
        with self.assertRaises(vs.QueryTooLarge):
            vs.build_search("x" * (vs.MAX_QUERY_CHARS + 1))
        with self.assertRaises(vs.QueryTooLarge):
            vs.build_search(" ".join(f"w{i}" for i in range(vs.MAX_TERMS + 1)))
        with self.assertRaises(vs.QueryTooLarge):
            vs.build_search("chai", size=vs.MAX_RESULTS + 1)

    def test_oversized_query_never_reaches_the_engine(self) -> None:
        fake = FakeTransport((200, {"acknowledged": True}))
        index = vs.CookbookIndex(fake, INDEX)
        index.create()
        with self.assertRaises(vs.QueryTooLarge):
            index.search("chai " * 40)
        self.assertEqual(len(fake.calls), 1)

    def test_refuses_foreign_or_existing_indices(self) -> None:
        for name in ("existing-user-index", "virasat", "Virasat-s11-test-x", vs.TEST_INDEX_PREFIX + "../x"):
            with self.assertRaises(vs.RefusedOperation):
                vs.CookbookIndex(FakeTransport(), name)
        fake = FakeTransport((400, {"error": {"type": "resource_already_exists_exception"}}))
        index = vs.CookbookIndex(fake, INDEX)
        with self.assertRaises(vs.IndexExists):
            index.create()
        for action in (lambda: index.put(FIXTURE["projections"][0]), lambda: index.search("chai"),
                       lambda: index.remove("fx-chai"), index.drop):
            with self.assertRaises(vs.RefusedOperation):
                action()
        self.assertEqual(len(fake.calls), 1, "nothing after the refused create")
        self.assertTrue(vs.new_test_index_name().startswith(vs.TEST_INDEX_PREFIX))
        self.assertNotEqual(vs.new_test_index_name(), vs.new_test_index_name())

    def test_rejects_documents_beyond_the_projection(self) -> None:
        good = dict(FIXTURE["projections"][0])
        bad_cases = [
            {**good, "evidence": ["x"]},
            {**good, "id": "../x"},
            {**good, "memory": "see https://example.invalid/card"},
            {**good, "answers": ["blob:abc"]},
            {**good, "cook": "x" * 121},
            {**good, "cues": [""]},
            {k: v for k, v in good.items() if k != "cues"},
        ]
        for doc in bad_cases:
            with self.assertRaises(vs.InvalidDocument):
                vs.to_index_document(doc)
        indexed = vs.to_index_document(good)
        self.assertEqual(indexed["legacy"], "nani's gajar halwa नानी winter mornings in lucknow gajar ka halwa")

    def test_engine_failures_become_clear_errors(self) -> None:
        cases = [
            (ConnectionResetError("reset"), vs.Unavailable),
            (socket.timeout("slow"), vs.SearchTimeout),
            ((200, {"hits": "nope"}), vs.InvalidResponse),
            ((200, {"hits": {"hits": [{"_id": "../etc"}]}}), vs.InvalidResponse),
            ((200, None), vs.InvalidResponse),
            ((500, {"error": {"type": "x"}}), vs.InvalidResponse),
            (("200", {}), vs.InvalidResponse),
        ]
        for reply, error in cases:
            with self.subTest(reply=repr(reply)):
                index = vs.CookbookIndex(FakeTransport((200, {"acknowledged": True}), reply), INDEX)
                index.create()
                with self.assertRaises(error):
                    index.search("chai")

    def test_stale_and_duplicate_ids_are_dropped(self) -> None:
        reply = (200, {"hits": {"hits": [{"_id": "fx-chai"}, {"_id": "fx-gone"}, {"_id": "fx-chai"}]}})
        index = vs.CookbookIndex(FakeTransport((200, {"acknowledged": True}), reply), INDEX)
        index.create()
        self.assertEqual(index.search("chai", known_ids=["fx-chai", "fx-halwa"]), ["fx-chai"])

    def test_parse_body_limits(self) -> None:
        with self.assertRaises(vs.InvalidResponse):
            vs.parse_body(b"x" * (vs.MAX_RESPONSE_BYTES + 1))
        with self.assertRaises(vs.InvalidResponse):
            vs.parse_body(b"<html>")
        self.assertIsNone(vs.parse_body(b""))


class TransportSafety(unittest.TestCase):
    def test_only_loopback_addresses_with_tls_by_default(self) -> None:
        for url in ("https://search.example.com:9200", "https://10.0.0.5:9200", "http://127.0.0.1:9200",
                    "https://user:pw@127.0.0.1:9200", "https://127.0.0.1:9200/other", "ftp://127.0.0.1",
                    "https://127.0.0.1:9200?x=1", "https://0.0.0.0:9200"):
            with self.subTest(url=url), self.assertRaises(vs.RefusedOperation):
                vs.LoopbackTransport(url)
        vs.LoopbackTransport("https://127.0.0.1:9200")
        vs.LoopbackTransport("https://[::1]:9200")
        vs.LoopbackTransport("http://localhost:9200", allow_http=True)
        with self.assertRaises(vs.RefusedOperation):
            vs.LoopbackTransport("https://127.0.0.1:9200", username="admin")

    def test_credentials_are_not_shown(self) -> None:
        t = vs.LoopbackTransport("https://127.0.0.1:9200", username="u", password="secret-pw")
        self.assertNotIn("secret", repr(t))

    def test_network_errors_map_to_adapter_errors(self) -> None:
        t = vs.LoopbackTransport("https://127.0.0.1:9200", timeout=1)
        for raised, error in ((urllib.error.URLError(ConnectionRefusedError()), vs.Unavailable),
                              (urllib.error.URLError(socket.timeout()), vs.SearchTimeout),
                              (TimeoutError(), vs.SearchTimeout),
                              (ConnectionResetError(), vs.Unavailable)):
            with self.subTest(raised=repr(raised)), mock.patch.object(t._opener, "open", side_effect=raised):
                with self.assertRaises(error):
                    t.request("GET", "/")
        with self.assertRaises(vs.RefusedOperation):
            t.request("GET", "//evil")

    def test_smoke_cli_does_nothing_unless_asked(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch("builtins.print"):
            self.assertEqual(smoke.main([]), 2)
            self.assertEqual(smoke.main(["--run"]), 2)
        with mock.patch.dict("os.environ", {"VIRASAT_OPENSEARCH_URL": "https://search.example.com"}, clear=True), \
                mock.patch("builtins.print"):
            self.assertEqual(smoke.main(["--run"]), 2)


if __name__ == "__main__":
    unittest.main()
