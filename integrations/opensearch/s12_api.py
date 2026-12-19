"""Sprint 12: optional local search service for the local cookbook page.

Codex mounts this in server.py. The browser never talks to OpenSearch. Five same-origin routes:

    POST /api/local-search/session   {"consent": {"version": 1, "fields": [...]}}
    POST /api/local-search/sync      {"docs": [{"id": ..., <consented fields only>}, ...]}
    POST /api/local-search/query     {"q": "..."}
    POST /api/local-search/remove    {"ids": ["...", ...]}
    POST /api/local-search/revoke    {}

Every route needs `X-Virasat: 1`, `Content-Type: application/json`, a Host from the allowed
loopback list, `Origin: http://<that host>`, no proxy headers and a body of at most
MAX_BODY_BYTES. All routes except `session` also need `X-Virasat-Capability: <capability>`,
the random token returned by `session`.

The server derives the principal (a random session id) and its one collection (a random id and
an index named virasat-s12-session-<hex>) from the capability. Clients cannot name an owner,
role, namespace or index; unknown body keys are rejected. Every operation is authorized by a
genuine local Cedar runtime (integrations/cedar) and denied by default. If Cedar or OpenSearch
is missing, or VIRASAT_LOCAL_SEARCH is not 1, every route answers 503 and nothing is indexed.

Collections expire after SESSION_TTL_S. Revocation marks the collection closed before deleting
it, so a late sync cannot restore it. If the engine cannot confirm deletion the answer is 202
with "pending": true and the client may retry. sweep() deletes revoked and expired collections,
including ones a previous server process left behind (found by their _meta owner hash).

dispatch() returns (status, JSON-compatible dict). It never raises for client input, never
follows redirects or proxies, and never returns document text.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

HERE = Path(__file__).resolve().parent
for _p in (HERE, HERE.parent / "cedar"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import virasat_search as vs  # noqa: E402
import virasat_cedar as vc  # noqa: E402

ROUTE_PREFIX = "/api/local-search/"
ROUTES = ("session", "sync", "query", "remove", "revoke")
MAX_BODY_BYTES = 262_144
MAX_DOCS_PER_SYNC = 25
MAX_REMOVE_IDS = 100
MAX_SESSIONS = 16
SESSION_TTL_S = 1800
MAX_TTL_S = 7200
SWEEP_EVERY_S = 30
ORPHAN_SWEEP_EVERY_S = 300
TOMBSTONE_S = 600
CONSENT_VERSION = 1
CONSENTABLE_FIELDS = vs.FIELDS
INDEX_PREFIX = "virasat-s12-session-"
META_TAG = "virasat-s12-session"
CAPABILITY_HEADER = "x-virasat-capability"
DEFAULT_HOSTS = ("127.0.0.1:8765", "localhost:8765", "127.0.0.1:5173", "localhost:5173",
                 "127.0.0.1:4173", "localhost:4173")

_CAP = re.compile(r"^[A-Za-z0-9_-]{43}$")
_HEX = re.compile(r"^[0-9a-f]+$")
_INDEX_NAME = re.compile(r"^virasat-s12-session-[0-9a-f]{24}$")
_HOST = re.compile(r"^(localhost|127\.\d{1,3}\.\d{1,3}\.\d{1,3}|\[::1\]):\d{1,5}$")
_PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "via", "x-real-ip")


class SessionIndex(vs.CookbookIndex):
    """One per-session index. Reuses CookbookIndex put/remove/search/drop and its ownership rule
    (only an index this object created, or adopted after its _meta proved ownership).
    CookbookIndex itself keeps its virasat-s11-test-* restriction unchanged."""

    def __init__(self, transport: vs.Transport, index: str, meta: Mapping[str, Any]) -> None:
        if not isinstance(index, str) or not _INDEX_NAME.match(index):
            raise vs.RefusedOperation("Session index names must be virasat-s12-session-<24 hex>.")
        self._t = transport
        self.index = index
        self.created = False
        self.meta = dict(meta)

    def create(self) -> None:
        if self.created:
            return
        body = copy.deepcopy(vs.index_body())
        body["mappings"]["_meta"] = self.meta
        status, reply = self._call("PUT", f"/{self.index}", body)
        if status == 200 and isinstance(reply, dict) and reply.get("acknowledged") is True:
            self.created = True
            return
        if status == 400 and vs._error_type(reply) == "resource_already_exists_exception":
            raise vs.IndexExists("That index already exists; it was left untouched.")
        raise vs.InvalidResponse(f"Index creation failed with status {status}.")

    def adopt(self) -> None:
        """Only after list_session_indices() showed this index carries our _meta."""
        self.created = True

    def drop(self) -> None:
        self._owned()
        status, reply = self._call("DELETE", f"/{self.index}")
        if status == 404 or (status == 200 and isinstance(reply, dict) and reply.get("acknowledged") is True):
            self.created = False
            return
        raise vs.InvalidResponse(f"Index removal failed with status {status}.")


def list_session_indices(transport: vs.Transport) -> dict[str, dict[str, Any]]:
    """Name -> _meta for indices that match our pattern and carry our tag. Read-only."""
    status, body = transport.request("GET", f"/{INDEX_PREFIX}*/_mapping")
    if status == 404:
        return {}
    if status != 200 or not isinstance(body, dict):
        raise vs.InvalidResponse("Listing session indices failed.")
    found: dict[str, dict[str, Any]] = {}
    for name, info in body.items():
        if not isinstance(name, str) or not _INDEX_NAME.match(name) or not isinstance(info, dict):
            continue
        meta = (info.get("mappings") or {}).get("_meta") if isinstance(info.get("mappings"), dict) else None
        if (isinstance(meta, dict) and meta.get("tag") == META_TAG and isinstance(meta.get("owner"), str)
                and isinstance(meta.get("sid"), str) and isinstance(meta.get("expiresAt"), int)
                and isinstance(meta.get("fields"), list)):
            found[name] = meta
    return found


@dataclass
class _Collection:
    principal: str  # session id bound to the capability
    sid: str  # owner recorded on the collection
    cid: str
    owner_hash: str
    fields: frozenset[str]
    expires_ms: int
    index: SessionIndex
    revoked: bool = False
    erased: bool = False
    ended_ms: int = 0
    ids: set[str] = field(default_factory=set)
    lock: threading.Lock = field(default_factory=threading.Lock)


def _hash(capability: str) -> str:
    return hashlib.sha256(capability.encode("ascii")).hexdigest()


def _err(status: int, code: str, message: str, **extra: Any) -> tuple[int, dict[str, Any]]:
    return status, {"error": message, "code": code, **extra}


def _headers(raw: Any) -> dict[str, str] | None:
    """Case-insensitive view. Duplicate values for one name are refused (None)."""
    items: Iterable[tuple[Any, Any]]
    if raw is None:
        items = ()
    elif hasattr(raw, "items"):
        items = raw.items()
    else:
        items = raw
    out: dict[str, str] = {}
    for k, v in items:
        if not isinstance(k, str) or not isinstance(v, str):
            return None
        key = k.strip().lower()
        if key in out:
            return None
        out[key] = v.strip()
    return out


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    seen: dict[str, Any] = {}
    for k, v in pairs:
        if k in seen:
            raise ValueError("duplicate key")
        seen[k] = v
    return seen


def _reject_constant(_: str) -> Any:
    raise ValueError("non-finite number")


class LocalSearchService:
    def __init__(self, *, enabled: bool, authorizer: vc.Authorizer | None, transport: vs.Transport | None,
                 allowed_hosts: Iterable[str] = DEFAULT_HOSTS, clock: Callable[[], float] = time.time,
                 ttl_s: int = SESSION_TTL_S, reason: str = "") -> None:
        hosts = tuple(h.lower() for h in allowed_hosts)
        if not hosts or not all(_HOST.match(h) for h in hosts):
            raise ValueError("Allowed hosts must be loopback host:port values.")
        if not 60 <= ttl_s <= MAX_TTL_S:
            raise ValueError(f"The session lifetime must be between 60 and {MAX_TTL_S} seconds.")
        self.enabled = bool(enabled)
        self.authorizer = authorizer
        self.transport = transport
        self.hosts = frozenset(hosts)
        self.clock = clock
        self.ttl_s = ttl_s
        self.reason = reason
        self._by_cap: dict[str, _Collection] = {}
        self._lock = threading.Lock()
        self._last_sweep = float("-inf")
        self._last_orphan_sweep = float("-inf")

    # --- helpers ---------------------------------------------------------------------------

    def _now_ms(self) -> int:
        return int(self.clock() * 1000)

    def _allowed(self, c: _Collection, action: str, principal: str | None, request_fields: Iterable[str] = ()) -> bool:
        assert self.authorizer is not None
        return self.authorizer.check(action, principal_id=principal, owner_id=c.sid, collection_id=c.cid,
                                     expires_at_ms=c.expires_ms, revoked=c.revoked, fields=sorted(c.fields),
                                     now_ms=self._now_ms(), request_fields=sorted(request_fields))

    def _erase(self, c: _Collection) -> bool:
        """Delete a revoked or expired collection if Cedar's janitor rule allows it."""
        if c.erased:
            return True
        if not self._allowed(c, "expire", None):
            return False
        try:
            c.index.drop()
        except vs.SearchError:
            return False
        c.erased = True
        c.ids.clear()
        return True

    @property
    def available(self) -> bool:
        return self.enabled and self.authorizer is not None and self.transport is not None

    def sessions(self) -> int:
        with self._lock:
            return sum(1 for c in self._by_cap.values() if not c.erased)

    # --- janitor -----------------------------------------------------------------------------

    def sweep(self, *, orphans: bool = True) -> dict[str, int]:
        """Delete revoked or expired collections. Also safe to call from a timer or at shutdown."""
        report = {"erased": 0, "pending": 0, "orphans": 0}
        if self.authorizer is None or self.transport is None:
            return report
        now = self._now_ms()
        with self._lock:
            items = list(self._by_cap.items())
        for cap_hash, c in items:
            if not c.revoked and now >= c.expires_ms:
                c.revoked = True
            if c.revoked and not c.erased:
                if not c.ended_ms:
                    c.ended_ms = now
                with c.lock:
                    if self._erase(c):
                        report["erased"] += 1
                    else:
                        report["pending"] += 1
            if c.erased and now - max(c.ended_ms, c.expires_ms) > TOMBSTONE_S * 1000:
                with self._lock:
                    self._by_cap.pop(cap_hash, None)
        if orphans:
            self._last_orphan_sweep = self.clock()
            try:
                found = list_session_indices(self.transport)
            except vs.SearchError:
                return report
            with self._lock:
                known = {c.index.index for c in self._by_cap.values()}
            for name, meta in found.items():
                if name in known or meta["expiresAt"] > now:
                    continue
                c = self._from_meta(name, meta)
                c.revoked = True
                if self._erase(c):
                    report["orphans"] += 1
        return report

    def _maybe_sweep(self) -> None:
        now = self.clock()
        if now - self._last_sweep < SWEEP_EVERY_S:
            return
        self._last_sweep = now
        self.sweep(orphans=now - self._last_orphan_sweep >= ORPHAN_SWEEP_EVERY_S)

    def _from_meta(self, name: str, meta: Mapping[str, Any]) -> _Collection:
        assert self.transport is not None
        index = SessionIndex(self.transport, name, meta)
        index.adopt()
        fields = frozenset(f for f in meta["fields"] if f in CONSENTABLE_FIELDS)
        return _Collection(principal=meta["sid"], sid=meta["sid"], cid=name[len(INDEX_PREFIX):], owner_hash=meta["owner"],
                           fields=fields, expires_ms=meta["expiresAt"], index=index)

    # --- entry point -------------------------------------------------------------------------

    def dispatch(self, method: str, path: str, headers: Any, body: bytes | None) -> tuple[int, dict[str, Any]]:
        try:
            return self._dispatch(method, path, headers, body)
        except Exception:  # never leak internals or document text
            return _err(500, "internal", "Local search failed.")

    def _dispatch(self, method: str, path: str, headers: Any, body: bytes | None) -> tuple[int, dict[str, Any]]:
        if not isinstance(path, str) or not path.startswith(ROUTE_PREFIX) or path[len(ROUTE_PREFIX):] not in ROUTES:
            return _err(404, "not_found", "Unknown route.")
        op = path[len(ROUTE_PREFIX):]
        if method != "POST":
            return _err(405, "method", "Use POST.")
        h = _headers(headers)
        if h is None:
            return _err(400, "bad_headers", "Each header may appear once.")
        if h.get("x-virasat") != "1":
            return _err(403, "forbidden", "Missing local client header.")
        host = h.get("host", "").lower()
        if host not in self.hosts or h.get("origin") != f"http://{host}":
            return _err(403, "forbidden", "Local search only answers this computer's Virasat page.")
        if h.get("sec-fetch-site", "same-origin") != "same-origin":
            return _err(403, "forbidden", "Local search only answers same-origin requests.")
        if any(p in h for p in _PROXY_HEADERS):
            return _err(403, "forbidden", "Local search does not accept proxied requests.")
        ctype = h.get("content-type", "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return _err(415, "media_type", "Send JSON.")
        if body is None:
            body = b""
        if not isinstance(body, (bytes, bytearray)) or len(body) > MAX_BODY_BYTES:
            return _err(413, "too_large", f"Requests are limited to {MAX_BODY_BYTES} bytes.")
        length = h.get("content-length")
        if length is not None and (not length.isdecimal() or int(length) != len(body)):
            return _err(400, "bad_length", "Content-Length does not match the body.")
        try:
            data = json.loads(bytes(body).decode("utf-8"), object_pairs_hook=_no_duplicates,
                              parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError, RecursionError):
            return _err(400, "bad_json", "The request was not valid JSON.")
        if not isinstance(data, dict):
            return _err(400, "bad_request", "The request must be a JSON object.")
        if not self.enabled:
            return _err(503, "disabled", "Local search is turned off on this computer.")
        if self.authorizer is None:
            return _err(503, "no_evaluator", "Local search needs a Cedar runtime on this computer.")
        if self.transport is None:
            return _err(503, "not_configured", "No local OpenSearch is configured.")
        self._maybe_sweep()
        if op == "session":
            return self._session(data)
        cap = h.get(CAPABILITY_HEADER, "")
        if not _CAP.match(cap):
            return _err(401, "unknown_session", "Start a new local search session.")
        cap_hash = _hash(cap)
        with self._lock:
            c = self._by_cap.get(cap_hash)
        if op == "revoke":
            return self._revoke(c, cap_hash, data)
        if c is None:
            return _err(401, "unknown_session", "Start a new local search session.")
        if c.revoked or self._now_ms() >= c.expires_ms:
            code = "expired" if self._now_ms() >= c.expires_ms else "revoked"
            c.revoked = True
            c.ended_ms = c.ended_ms or self._now_ms()
            with c.lock:
                erased = self._erase(c)
            return _err(410, code, "This local search session has ended.", erased=erased)
        return {"sync": self._sync, "query": self._query, "remove": self._remove}[op](c, data)

    # --- routes ------------------------------------------------------------------------------

    def _session(self, data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        consent = data.get("consent")
        if set(data) != {"consent"} or not isinstance(consent, dict) or set(consent) != {"version", "fields"}:
            return _err(400, "bad_request", "Send only {consent: {version, fields}}.")
        fields = consent["fields"]
        if consent["version"] != CONSENT_VERSION or not isinstance(fields, list) or not fields \
                or len(set(map(str, fields))) != len(fields) \
                or not all(isinstance(f, str) and f in CONSENTABLE_FIELDS for f in fields):
            return _err(400, "bad_consent", "Choose at least one listed field.")
        if self.sessions() >= MAX_SESSIONS:
            self.sweep(orphans=False)
            if self.sessions() >= MAX_SESSIONS:
                return _err(429, "busy", "Too many local search sessions. Try again later.")
        assert self.transport is not None
        capability = secrets.token_urlsafe(32)
        sid, cid = secrets.token_hex(16), secrets.token_hex(12)
        expires = self._now_ms() + self.ttl_s * 1000
        meta = {"tag": META_TAG, "v": 1, "owner": _hash(capability), "sid": sid, "expiresAt": expires,
                "fields": sorted(fields)}
        c = _Collection(principal=sid, sid=sid, cid=cid, owner_hash=meta["owner"], fields=frozenset(fields), expires_ms=expires,
                        index=SessionIndex(self.transport, INDEX_PREFIX + cid, meta))
        if not self._allowed(c, "create", c.principal, fields):
            return _err(403, "denied", "Local search is not allowed.")
        try:
            c.index.create()
        except vs.SearchTimeout:
            return _err(503, "timeout", "Local OpenSearch timed out.")
        except vs.SearchError:
            return _err(503, "unavailable", "Local OpenSearch is not available.")
        with self._lock:
            self._by_cap[meta["owner"]] = c
        return 201, {"capability": capability, "expiresAt": expires, "fields": sorted(fields),
                     "maxBodyBytes": MAX_BODY_BYTES, "maxDocs": MAX_DOCS_PER_SYNC}

    def _sync(self, c: _Collection, data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        docs = data.get("docs")
        if set(data) != {"docs"} or not isinstance(docs, list) or not 1 <= len(docs) <= MAX_DOCS_PER_SYNC:
            return _err(400, "bad_request", f"Send 1 to {MAX_DOCS_PER_SYNC} documents.")
        used: set[str] = set()
        for doc in docs:
            if not isinstance(doc, dict) or "id" not in doc:
                return _err(400, "bad_request", "Each document needs an id.")
            extra = set(doc) - {"id"} - set(CONSENTABLE_FIELDS)
            if extra:
                return _err(400, "bad_request", "Documents may contain only search fields.")
            used |= set(doc) - {"id"}
        if not self._allowed(c, "sync", c.principal, used):
            return _err(403, "denied", "These fields were not shared.")
        clean: list[dict[str, Any]] = []
        for doc in docs:
            if set(doc) != {"id"} | c.fields:
                return _err(400, "field_not_consented", "Send exactly the shared fields.")
            padded = {"id": doc["id"], **{f: ("" if f in vs.TEXT_FIELDS else []) for f in CONSENTABLE_FIELDS}}
            padded.update(doc)
            try:
                vs.validate_projection(padded)
            except vs.InvalidDocument:
                return _err(400, "bad_document", "A document was not valid search text.")
            clean.append(padded)
        done: list[str] = []
        with c.lock:
            for doc in clean:
                if c.revoked:  # revocation won the race; stop, nothing more is written
                    return _err(410, "revoked", "This local search session has ended.", indexed=done)
                try:
                    c.index.put(doc)
                except vs.SearchTimeout:
                    return _err(503, "timeout", "Local OpenSearch timed out.", indexed=done)
                except vs.SearchError:
                    return _err(503, "unavailable", "Local OpenSearch is not available.", indexed=done)
                c.ids.add(doc["id"])
                done.append(doc["id"])
        return 200, {"indexed": done}

    def _query(self, c: _Collection, data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        q = data.get("q")
        if set(data) != {"q"} or not isinstance(q, str) or len(q) > vs.MAX_QUERY_CHARS:
            return _err(400, "bad_request", f"Queries are text up to {vs.MAX_QUERY_CHARS} characters.")
        if not self._allowed(c, "query", c.principal):
            return _err(403, "denied", "Searching is not allowed.")
        with c.lock:
            if c.revoked:
                return _err(410, "revoked", "This local search session has ended.")
            try:
                ids = c.index.search(q, known_ids=set(c.ids))
            except vs.QueryTooLarge:
                return _err(400, "bad_request", "The query is too long.")
            except vs.SearchTimeout:
                return _err(503, "timeout", "Local OpenSearch timed out.")
            except vs.SearchError:
                return _err(503, "unavailable", "Local OpenSearch is not available.")
        return 200, {"ids": ids}

    def _remove(self, c: _Collection, data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        ids = data.get("ids")
        if set(data) != {"ids"} or not isinstance(ids, list) or not 1 <= len(ids) <= MAX_REMOVE_IDS \
                or not all(isinstance(i, str) and vs._ID.match(i) for i in ids):
            return _err(400, "bad_request", f"Send 1 to {MAX_REMOVE_IDS} recipe ids.")
        if not self._allowed(c, "remove", c.principal):
            return _err(403, "denied", "Removing is not allowed.")
        removed: list[str] = []
        missing: list[str] = []
        with c.lock:
            for doc_id in dict.fromkeys(ids):
                try:
                    (removed if c.index.remove(doc_id) else missing).append(doc_id)
                except vs.SearchError:
                    return _err(503, "unavailable", "Local OpenSearch is not available.", removed=removed)
                c.ids.discard(doc_id)
        return 200, {"removed": removed, "missing": missing}

    def _revoke(self, c: _Collection | None, cap_hash: str, data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        if data:
            return _err(400, "bad_request", "Send an empty object.")
        if c is None:
            # After a server restart: find the index whose _meta names this capability's hash.
            assert self.transport is not None
            try:
                match = [(n, m) for n, m in list_session_indices(self.transport).items()
                         if secrets.compare_digest(m["owner"], cap_hash)]
            except vs.SearchError:
                return _err(202, "pending", "Deletion could not be confirmed yet.", erased=False, pending=True)
            if not match:
                return 200, {"erased": True, "found": False}
            c = self._from_meta(*match[0])
            with self._lock:
                self._by_cap[cap_hash] = c
        c.revoked = True  # first, so an in-flight sync stops before its next write
        c.ended_ms = c.ended_ms or self._now_ms()
        with c.lock:
            if not c.erased:
                if self._allowed(c, "revoke", c.principal) or self._allowed(c, "expire", None):
                    try:
                        c.index.drop()
                        c.erased = True
                        c.ids.clear()
                    except vs.SearchError:
                        pass
        if c.erased:
            return 200, {"erased": True, "found": True}
        return _err(202, "pending", "Deletion could not be confirmed yet.", erased=False, pending=True)


# --- environment wiring ------------------------------------------------------------------------

def from_env(environ: Mapping[str, str] | None = None, *, allowed_hosts: Iterable[str] | None = None) -> LocalSearchService:
    env = os.environ if environ is None else environ
    enabled = env.get("VIRASAT_LOCAL_SEARCH") == "1"
    hosts = tuple(allowed_hosts) if allowed_hosts is not None else tuple(
        h.strip() for h in env.get("VIRASAT_LOCAL_SEARCH_HOSTS", ",".join(DEFAULT_HOSTS)).split(",") if h.strip())
    if not enabled:
        return LocalSearchService(enabled=False, authorizer=None, transport=None, allowed_hosts=hosts,
                                  reason="VIRASAT_LOCAL_SEARCH is not 1.")
    evaluator, why = vc.load_evaluator(env)
    authorizer = vc.Authorizer(evaluator) if evaluator is not None else None
    transport = None
    url = env.get("VIRASAT_OPENSEARCH_URL")
    if url:
        try:
            transport = vs.LoopbackTransport(
                url, username=env.get("VIRASAT_OPENSEARCH_USER") or None,
                password=env.get("VIRASAT_OPENSEARCH_PASSWORD") or None,
                ca_file=env.get("VIRASAT_OPENSEARCH_CA") or None,
                allow_http=env.get("VIRASAT_OPENSEARCH_ALLOW_HTTP") == "1", timeout=3.0)
        except vs.SearchError:
            transport = None
    reason = why if authorizer is None else ("" if transport else "VIRASAT_OPENSEARCH_URL is missing or not loopback.")
    ttl = env.get("VIRASAT_LOCAL_SEARCH_TTL", "")
    return LocalSearchService(enabled=True, authorizer=authorizer, transport=transport, allowed_hosts=hosts,
                              ttl_s=int(ttl) if ttl.isdecimal() else SESSION_TTL_S, reason=reason)


_service: LocalSearchService | None = None
_service_lock = threading.Lock()


def service() -> LocalSearchService:
    global _service
    with _service_lock:
        if _service is None:
            _service = from_env()
        return _service


def dispatch(method: str, path: str, headers: Any, body: bytes | None) -> tuple[int, dict[str, Any]]:
    """Mount point for server.py. See the module docstring for the protocol."""
    return service().dispatch(method, path, headers, body)
