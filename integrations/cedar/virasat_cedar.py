"""Local Cedar authorization for Virasat's optional cookbook search service (Sprint 12).

The policies (policies.cedar) and schema (schema.cedarschema.json) in this folder are evaluated by
a maintained open-source Cedar runtime on this computer. Nothing here calls Amazon Verified
Permissions or any other network service.

Supported runtimes, chosen by VIRASAT_CEDAR (default "auto"):
- "cedarpy": the cedarpy Python package (github.com/k9securityio/cedar-py), which embeds the
  cedar-policy Rust crate.
- "cli": the official cedar-policy-cli binary (crates.io/crates/cedar-policy-cli), named by the
  absolute path in VIRASAT_CEDAR_CLI.
- "auto": cedarpy if importable, otherwise the CLI if VIRASAT_CEDAR_CLI points at a file.

If neither is present, load_evaluator() returns None with a reason, and the search service keeps
external indexing off. There is no built-in fallback evaluator.

Every evaluator fails closed. Only an explicit Allow with no evaluation errors returns True. A
missing runtime, a policy or schema error, a timeout, malformed output or any exception is a deny.

Standard library only (the runtimes above are optional and not installed by this project).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

HERE = Path(__file__).resolve().parent
POLICY_FILE = HERE / "policies.cedar"
SCHEMA_FILE = HERE / "schema.cedarschema.json"
NAMESPACE = "Virasat"
ACTIONS = ("create", "sync", "query", "remove", "revoke", "expire")
SESSION_ACTIONS = ACTIONS[:-1]
JANITOR_ID = "janitor"
CLI_TIMEOUT_S = 5.0
_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


class CedarUnavailable(Exception):
    """No usable local Cedar runtime. Messages never include request data."""


def policy_text() -> str:
    return POLICY_FILE.read_text(encoding="utf-8")


def schema_text() -> str:
    return SCHEMA_FILE.read_text(encoding="utf-8")


# --- Request and entity construction ---------------------------------------------------------

def _uid(kind: str, ident: str) -> dict[str, str]:
    if kind not in ("Session", "Collection", "Service") or not _ID.match(ident):
        raise ValueError("Invalid Cedar entity reference.")
    return {"type": f"{NAMESPACE}::{kind}", "id": ident}


def _ref(kind: str, ident: str) -> str:
    _uid(kind, ident)
    return f'{NAMESPACE}::{kind}::"{ident}"'


def collection_entities(*, session_id: str, collection_id: str, expires_at_ms: int, revoked: bool,
                        fields: Sequence[str]) -> list[dict[str, Any]]:
    """Entities for one session and its one collection. All values come from server state."""
    if not isinstance(expires_at_ms, int) or isinstance(expires_at_ms, bool):
        raise ValueError("expiresAt must be an integer.")
    return [
        {"uid": _uid("Session", session_id), "attrs": {"expiresAt": expires_at_ms}, "parents": []},
        {"uid": _uid("Collection", collection_id), "parents": [], "attrs": {
            "owner": {"__entity": _uid("Session", session_id)},
            "expiresAt": expires_at_ms,
            "revoked": bool(revoked),
            "fields": sorted(set(fields)),
        }},
        {"uid": _uid("Service", JANITOR_ID), "attrs": {}, "parents": []},
    ]


def build_request(action: str, *, principal: tuple[str, str], resource_id: str, now_ms: int,
                  fields: Sequence[str] = ()) -> dict[str, Any]:
    if action not in ACTIONS:
        raise ValueError("Unknown action.")
    context: dict[str, Any] = {"now": int(now_ms)}
    if action != "expire":
        context["fields"] = sorted(set(fields))
    return {
        "principal": _ref(*principal),
        "action": f'{NAMESPACE}::Action::"{action}"',
        "resource": _ref("Collection", resource_id),
        "context": context,
    }


# --- Evaluators ------------------------------------------------------------------------------

class Evaluator(Protocol):
    name: str
    genuine: bool

    def is_authorized(self, request: Mapping[str, Any], entities: Sequence[Mapping[str, Any]]) -> bool:
        """True only for an explicit Allow without errors."""


class CedarPyEvaluator:
    """cedarpy (embeds the Rust cedar-policy crate). Policies are validated against the schema at load."""

    name = "cedarpy"
    genuine = True

    def __init__(self, policies: str | None = None, schema: str | None = None, *, validate: bool = True) -> None:
        try:
            import cedarpy  # type: ignore[import-not-found]
        except ImportError as err:
            raise CedarUnavailable("The cedarpy package is not installed.") from err
        self._cedar = cedarpy
        self._policies = policy_text() if policies is None else policies
        self._schema = schema_text() if schema is None else schema
        self.version = getattr(cedarpy, "__version__", "unknown")
        if validate:
            check = getattr(cedarpy, "validate_policies", None)
            if check is None:
                raise CedarUnavailable("This cedarpy build cannot validate policies.")
            result = check(self._policies, self._schema)
            if not getattr(result, "validation_passed", False):
                raise CedarUnavailable("The Cedar policies did not validate against the schema.")

    def is_authorized(self, request: Mapping[str, Any], entities: Sequence[Mapping[str, Any]]) -> bool:
        try:
            result = self._cedar.is_authorized(dict(request), self._policies, list(entities), schema=self._schema)
            diagnostics = getattr(result, "diagnostics", None)
            errors = getattr(diagnostics, "errors", None) if diagnostics is not None else None
            if errors:
                return False
            decision = getattr(result, "decision", None)
            allow = getattr(getattr(self._cedar, "Decision", None), "Allow", object())
            return decision == allow and getattr(result, "allowed", False) is True
        except Exception:  # fail closed on any runtime or binding error
            return False


class CedarCliEvaluator:
    """Official cedar-policy-cli. Exit code 0 with ALLOW on stdout is the only allow."""

    name = "cedar-cli"
    genuine = True

    def __init__(self, executable: str, *, policy_file: Path = POLICY_FILE, schema_file: Path = SCHEMA_FILE,
                 timeout: float = CLI_TIMEOUT_S, validate: bool = True) -> None:
        path = Path(executable)
        if not path.is_absolute() or not path.is_file():
            raise CedarUnavailable("VIRASAT_CEDAR_CLI must be the absolute path of the cedar executable.")
        if not 0 < timeout <= 30:
            raise CedarUnavailable("The Cedar timeout must be between 0 and 30 seconds.")
        self._exe = str(path)
        self._policy = Path(policy_file)
        self._schema = Path(schema_file)
        self._timeout = timeout
        self.version = self._run(["--version"]).stdout.strip()[:80] or "unknown"
        if validate:
            done = self._run(["validate", "--policies", str(self._policy), "--schema", str(self._schema),
                              "--schema-format", "json"])
            if done.returncode != 0:
                raise CedarUnavailable("The Cedar policies did not validate against the schema.")

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        env = {k: v for k, v in os.environ.items() if k.upper() in ("PATH", "SYSTEMROOT", "TEMP", "TMP")}
        try:
            return subprocess.run([self._exe, *args], capture_output=True, text=True, timeout=self._timeout,
                                  env=env, creationflags=flags, check=False, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as err:
            raise CedarUnavailable("The cedar executable could not be run.") from err

    def is_authorized(self, request: Mapping[str, Any], entities: Sequence[Mapping[str, Any]]) -> bool:
        try:
            with tempfile.TemporaryDirectory(prefix="virasat-cedar-") as folder:
                req = Path(folder) / "request.json"
                ent = Path(folder) / "entities.json"
                req.write_text(json.dumps(dict(request)), encoding="utf-8")
                ent.write_text(json.dumps(list(entities)), encoding="utf-8")
                done = self._run(["authorize", "--policies", str(self._policy), "--schema", str(self._schema),
                                  "--schema-format", "json", "--entities", str(ent), "--request-json", str(req)])
            return done.returncode == 0 and done.stdout.strip().splitlines()[:1] == ["ALLOW"]
        except Exception:  # fail closed
            return False


def load_evaluator(environ: Mapping[str, str] | None = None) -> tuple[Evaluator | None, str]:
    """Return (evaluator, description) or (None, reason). Never installs or downloads anything."""
    env = os.environ if environ is None else environ
    choice = env.get("VIRASAT_CEDAR", "auto").strip().lower()
    if choice not in ("auto", "cedarpy", "cli", "off"):
        return None, "VIRASAT_CEDAR must be auto, cedarpy, cli or off."
    if choice == "off":
        return None, "Cedar was turned off with VIRASAT_CEDAR=off."
    reasons: list[str] = []
    if choice in ("auto", "cedarpy"):
        try:
            ev = CedarPyEvaluator()
            return ev, f"cedarpy {ev.version}"
        except CedarUnavailable as err:
            reasons.append(str(err))
    if choice in ("auto", "cli"):
        exe = env.get("VIRASAT_CEDAR_CLI", "")
        if not exe:
            reasons.append("VIRASAT_CEDAR_CLI is not set.")
        else:
            try:
                ev2 = CedarCliEvaluator(exe)
                return ev2, f"cedar-policy-cli {ev2.version}"
            except CedarUnavailable as err:
                reasons.append(str(err))
    return None, " ".join(reasons) or "No Cedar runtime found."


class Authorizer:
    """Fail-closed wrapper used by the search service. Counts decisions for diagnostics only."""

    def __init__(self, evaluator: Evaluator, *, allow_simulated: bool = False) -> None:
        if not getattr(evaluator, "genuine", False) and not allow_simulated:
            raise CedarUnavailable("Only a genuine Cedar runtime may authorize the search service.")
        self.evaluator = evaluator
        self.allowed = 0
        self.denied = 0
        self.errors = 0

    @property
    def genuine(self) -> bool:
        return bool(getattr(self.evaluator, "genuine", False))

    def check(self, action: str, *, principal_id: str | None, owner_id: str, collection_id: str,
              expires_at_ms: int, revoked: bool, fields: Sequence[str], now_ms: int,
              request_fields: Sequence[str] = ()) -> bool:
        """principal_id comes from the capability; owner_id from the stored collection binding."""
        try:
            entities = collection_entities(session_id=owner_id, collection_id=collection_id,
                                           expires_at_ms=expires_at_ms, revoked=revoked, fields=fields)
            if action == "expire":
                principal = ("Service", JANITOR_ID)
            else:
                if not principal_id:
                    raise ValueError("No principal.")
                principal = ("Session", principal_id)
                if principal_id != owner_id:
                    # The principal is still described, so Cedar sees a session that owns nothing.
                    entities.append({"uid": _uid("Session", principal_id), "attrs": {"expiresAt": expires_at_ms},
                                     "parents": []})
            request = build_request(action, principal=principal, resource_id=collection_id, now_ms=now_ms,
                                    fields=request_fields)
            ok = self.evaluator.is_authorized(request, entities) is True
        except Exception:
            self.errors += 1
            ok = False
        if ok:
            self.allowed += 1
        else:
            self.denied += 1
        return ok
