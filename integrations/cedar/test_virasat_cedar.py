"""Tests for the local Cedar adapter.

- DecisionTable* run one shared table of authorization requests.
  SimulatedDecisionTable uses policy_mirror.SimulatedPolicy (simulated, not Cedar).
  GenuineCedar runs the same table through a real local Cedar runtime and is opt-in:
  set VIRASAT_CEDAR_LIVE=1 and install cedarpy or point VIRASAT_CEDAR_CLI at cedar-policy-cli.
- The remaining classes check fail-closed behaviour with scripted evaluators (mocked).
Nothing here contacts a network.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import virasat_cedar as vc  # noqa: E402
from policy_mirror import SimulatedPolicy  # noqa: E402

NOW = 1_800_000_000_000
LATER = NOW + 60_000
A, B = "a" * 32, "b" * 32
CA, CB = "c" * 24, "d" * 24
FIELDS = ["title", "ingredients"]


def entities(owner: str = A, coll: str = CA, expires: int = LATER, revoked: bool = False,
             fields: list[str] | None = None, extra_principal: str | None = None) -> list[dict[str, Any]]:
    ents = vc.collection_entities(session_id=owner, collection_id=coll, expires_at_ms=expires, revoked=revoked,
                                  fields=FIELDS if fields is None else fields)
    if extra_principal:
        ents.append({"uid": {"type": "Virasat::Session", "id": extra_principal}, "attrs": {"expiresAt": expires},
                     "parents": []})
    return ents


def req(action: str, principal: tuple[str, str] = ("Session", A), coll: str = CA, now: int = NOW,
        fields: list[str] | None = None) -> dict[str, Any]:
    return vc.build_request(action, principal=principal, resource_id=coll, now_ms=now, fields=fields or [])


# (name, request, entities, expected)
TABLE: list[tuple[str, dict[str, Any], list[dict[str, Any]], bool]] = [
    *[(f"owner may {a}", req(a), entities(), True) for a in vc.SESSION_ACTIONS],
    ("owner may sync consented fields", req("sync", fields=["title"]), entities(), True),
    ("unconsented field is denied", req("sync", fields=["title", "answers"]), entities(), False),
    ("create needs every requested field in the binding", req("create", fields=["cues"]), entities(), False),
    *[(f"other session may not {a}", req(a, principal=("Session", B)), entities(extra_principal=B), False)
      for a in vc.SESSION_ACTIONS],
    ("forged collection id is denied", req("query", coll=CB), entities(), False),
    ("other session's collection is denied", req("query", coll=CB), entities() + entities(owner=B, coll=CB), False),
    *[(f"expired capability may not {a}", req(a, now=LATER), entities(), False) for a in vc.SESSION_ACTIONS],
    *[(f"after revocation no {a}", req(a), entities(revoked=True), False) for a in ("create", "sync", "query", "remove")],
    ("revoke may be retried after revocation", req("revoke"), entities(revoked=True), True),
    ("janitor may not expire a live collection", req("expire", principal=("Service", "janitor")), entities(), False),
    ("janitor may expire an expired collection", req("expire", principal=("Service", "janitor"), now=LATER),
     entities(), True),
    ("janitor may expire a revoked collection", req("expire", principal=("Service", "janitor")),
     entities(revoked=True), True),
    ("janitor may not query", req("query", principal=("Service", "janitor")), entities(), False),
    ("session may not use the janitor action", req("expire", now=LATER), entities(revoked=True), False),
    ("unknown principal entity is denied", req("query", principal=("Session", B)), entities(), False),
]


class DecisionTableMixin:
    evaluator: Any

    def test_decision_table(self) -> None:
        for name, request, ents, expected in TABLE:
            with self.subTest(name):  # type: ignore[attr-defined]
                self.assertIs(self.evaluator.is_authorized(request, ents), expected)  # type: ignore[attr-defined]


class SimulatedDecisionTable(DecisionTableMixin, unittest.TestCase):
    """SIMULATED: a Python mirror of the policies. Not evidence that Cedar authorizes correctly."""

    def setUp(self) -> None:
        self.evaluator = SimulatedPolicy()


def _live_evaluator() -> tuple[Any, str]:
    if os.environ.get("VIRASAT_CEDAR_LIVE") != "1":
        return None, ("Genuine Cedar not requested (set VIRASAT_CEDAR_LIVE=1 with cedarpy installed or "
                      "VIRASAT_CEDAR_CLI set); real Cedar authorization remains unverified.")
    ev, why = vc.load_evaluator()
    if ev is None:
        return None, f"No local Cedar runtime: {why} Real Cedar authorization remains unverified."
    return ev, why


_LIVE, _LIVE_WHY = _live_evaluator()


@unittest.skipIf(_LIVE is None, _LIVE_WHY)
class GenuineCedar(DecisionTableMixin, unittest.TestCase):
    """Runs only with a real Cedar runtime on this computer."""

    def setUp(self) -> None:
        self.evaluator = _LIVE

    def test_runtime_is_genuine_and_policies_validated(self) -> None:
        self.assertTrue(self.evaluator.genuine)
        self.assertIn(self.evaluator.name, ("cedarpy", "cedar-cli"))

    def test_policy_error_denies(self) -> None:
        broken = "permit (principal, action, resource) when { principal.nope.nope };\npermit ("
        if self.evaluator.name == "cedarpy":
            ev = vc.CedarPyEvaluator(policies=broken, validate=False)
            with self.assertRaises(vc.CedarUnavailable):
                vc.CedarPyEvaluator(policies=broken)
        else:
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "broken.cedar"
                path.write_text(broken, encoding="utf-8")
                with self.assertRaises(vc.CedarUnavailable):
                    vc.CedarCliEvaluator(self.evaluator._exe, policy_file=path)
                ev = vc.CedarCliEvaluator(self.evaluator._exe, policy_file=path, validate=False)
                self.assertFalse(ev.is_authorized(req("query"), entities()))
                return
        self.assertFalse(ev.is_authorized(req("query"), entities()))

    def test_runtime_error_in_condition_denies(self) -> None:
        # A collection without the attributes the policy reads is an evaluation error, so deny.
        ents = entities()
        ents[1]["attrs"] = {}
        self.assertFalse(self.evaluator.is_authorized(req("query"), ents))

    def test_authorizer_with_real_cedar(self) -> None:
        auth = vc.Authorizer(self.evaluator)
        args = dict(owner_id=A, collection_id=CA, expires_at_ms=LATER, revoked=False, fields=FIELDS, now_ms=NOW)
        self.assertTrue(auth.check("query", principal_id=A, **args))
        self.assertFalse(auth.check("query", principal_id=B, **args))
        self.assertFalse(auth.check("sync", principal_id=A, request_fields=["answers"], **args))
        self.assertFalse(auth.check("expire", principal_id=None, **args))


class FailClosed(unittest.TestCase):
    """MOCKED evaluators: shows the wrapper turns every failure into a deny."""

    def test_only_a_genuine_runtime_is_accepted(self) -> None:
        with self.assertRaises(vc.CedarUnavailable):
            vc.Authorizer(SimulatedPolicy())
        self.assertFalse(vc.Authorizer(SimulatedPolicy(), allow_simulated=True).genuine)

    def test_exceptions_and_odd_answers_deny(self) -> None:
        class Raising:
            genuine = True
            name = "raising"

            def is_authorized(self, *_: Any) -> bool:
                raise RuntimeError("boom")

        class Truthy:
            genuine = True
            name = "truthy"

            def is_authorized(self, *_: Any) -> Any:
                return "yes"

        args = dict(principal_id=A, owner_id=A, collection_id=CA, expires_at_ms=LATER, revoked=False,
                    fields=FIELDS, now_ms=NOW)
        for ev in (Raising(), Truthy()):
            auth = vc.Authorizer(ev)
            self.assertFalse(auth.check("query", **args))
        bad = vc.Authorizer(SimulatedPolicy(), allow_simulated=True)
        self.assertFalse(bad.check("query", **{**args, "collection_id": "../x"}))
        self.assertFalse(bad.check("nonsense", **args))
        self.assertEqual(bad.errors, 2)

    def test_absent_runtime_reports_why(self) -> None:
        with mock.patch.dict(sys.modules, {"cedarpy": None}):
            ev, why = vc.load_evaluator({"VIRASAT_CEDAR": "cedarpy"})
            self.assertIsNone(ev)
            self.assertIn("cedarpy", why)
            ev, why = vc.load_evaluator({})
            self.assertIsNone(ev)
            self.assertIn("VIRASAT_CEDAR_CLI is not set", why)
            ev, why = vc.load_evaluator({"VIRASAT_CEDAR": "cli", "VIRASAT_CEDAR_CLI": "cedar.exe"})
            self.assertIsNone(ev)
            self.assertIn("absolute path", why)
        self.assertIsNone(vc.load_evaluator({"VIRASAT_CEDAR": "off"})[0])
        self.assertIsNone(vc.load_evaluator({"VIRASAT_CEDAR": "cloud"})[0])

    def test_cli_failure_modes_deny(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "cedar.exe"
            exe.write_bytes(b"")
            completed = lambda code, out: mock.Mock(returncode=code, stdout=out, stderr="")  # noqa: E731
            with mock.patch.object(vc.subprocess, "run", return_value=completed(0, "cedar 4\n")):
                ev = vc.CedarCliEvaluator(str(exe))
            for code, out, expected in ((0, "ALLOW\n", True), (2, "DENY\n", False), (0, "DENY\n", False),
                                        (1, "ALLOW\n", False), (0, "", False), (0, "ALLOWED\n", False)):
                with self.subTest(code=code, out=out), \
                        mock.patch.object(vc.subprocess, "run", return_value=completed(code, out)):
                    self.assertIs(ev.is_authorized(req("query"), entities()), expected)
            with mock.patch.object(vc.subprocess, "run", side_effect=vc.subprocess.TimeoutExpired("cedar", 5)):
                self.assertFalse(ev.is_authorized(req("query"), entities()))
            with mock.patch.object(vc.subprocess, "run", return_value=completed(3, "")), \
                    self.assertRaises(vc.CedarUnavailable):
                vc.CedarCliEvaluator(str(exe))

    def test_cedarpy_binding_errors_deny(self) -> None:
        Allow, Deny = object(), object()

        def fake_module(result: Any, valid: bool = True) -> Any:
            return mock.Mock(Decision=mock.Mock(Allow=Allow, Deny=Deny),
                             validate_policies=mock.Mock(return_value=mock.Mock(validation_passed=valid)),
                             is_authorized=mock.Mock(return_value=result), __version__="x")

        ok = mock.Mock(decision=Allow, allowed=True, diagnostics=mock.Mock(errors=[]))
        with_errors = mock.Mock(decision=Allow, allowed=True, diagnostics=mock.Mock(errors=["e"]))
        deny = mock.Mock(decision=Deny, allowed=False, diagnostics=mock.Mock(errors=[]))
        for result, expected in ((ok, True), (with_errors, False), (deny, False)):
            with mock.patch.dict(sys.modules, {"cedarpy": fake_module(result)}):
                self.assertIs(vc.CedarPyEvaluator().is_authorized(req("query"), entities()), expected)
        with mock.patch.dict(sys.modules, {"cedarpy": fake_module(ok, valid=False)}), \
                self.assertRaises(vc.CedarUnavailable):
            vc.CedarPyEvaluator()


class PolicyFiles(unittest.TestCase):
    def test_schema_declares_every_action_and_policies_have_no_blanket_permit(self) -> None:
        schema = json.loads(vc.schema_text())
        self.assertEqual(set(schema["Virasat"]["actions"]), set(vc.ACTIONS))
        text = vc.policy_text()
        statements = [s for s in re.split(r";\s*", re.sub(r"//[^\n]*", "", text)) if s.strip()]
        self.assertEqual(len(statements), 3)
        for s in statements:
            if "permit" in s:
                self.assertIn("when", s, "every permit must be conditional")
        self.assertNotIn("verifiedpermissions", text.lower() + vc.schema_text().lower())

    def test_requests_reject_injected_ids(self) -> None:
        for bad in ('x" || true', "", "a" * 101, "../c"):
            with self.assertRaises(ValueError):
                vc.build_request("query", principal=("Session", bad), resource_id=CA, now_ms=NOW)
            with self.assertRaises(ValueError):
                vc.collection_entities(session_id=A, collection_id=bad, expires_at_ms=LATER, revoked=False, fields=[])


if __name__ == "__main__":
    unittest.main()
