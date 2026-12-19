"""Optional local OpenSearch adapter for Virasat cookbook search (Sprint 11 proof).

This is a local proof of integration, not part of the product. Production search runs only in
the browser (web/src/lib/s11Search.ts). Nothing here is imported by the web bundle, started by
server.py or connected to real vault data.

Boundaries enforced in code:
- The cluster address comes from the operator's environment and must be a loopback host.
  HTTPS with certificate verification is the default; plain HTTP needs an explicit flag and is
  still loopback-only. Proxies and redirects are never followed.
- Only indices this object created are touched. Names must start with TEST_INDEX_PREFIX, and
  creation fails rather than reuses an existing index.
- Documents are the minimal projection from s11Search.ts. Unknown fields, URL-like text and
  invalid ids are rejected.
- Queries are bounded structured DSL (terms, wildcard on a pre-folded keyword, multi_match for
  ranking). User text is never passed to query_string.

Standard library only.
"""
from __future__ import annotations

import base64
import ipaddress
import json
import re
import secrets
import socket
import ssl
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable, Mapping, Protocol, Sequence

MAX_QUERY_CHARS = 120
MAX_TERMS = 16
MAX_RESULTS = 100
MAX_RESPONSE_BYTES = 1_000_000
TEST_INDEX_PREFIX = "virasat-s11-test-"

TEXT_FIELDS = ("title", "originalTitle", "cook", "memory")
LIST_FIELDS = ("ingredients", "instructions", "cues", "answers")
FIELDS = TEXT_FIELDS + LIST_FIELDS
_LIMITS = {"title": 2000, "originalTitle": 2000, "cook": 120, "memory": 1000}
_ITEM_LIMIT = 2000
_MAX_ITEMS = 100

# Must equal SEARCH_ALIASES in web/src/lib/s11Search.ts (checked against the shared fixture).
ALIASES: tuple[tuple[str, ...], ...] = (
    ("paneer", "पनीर"),
    ("chai", "chay", "चाय"),
    ("ghee", "घी"),
    ("dal", "daal", "दाल"),
    ("aloo", "alu", "आलू"),
    ("gajar", "carrot", "गाजर"),
    ("chini", "cheeni", "sugar", "चीनी"),
    ("doodh", "dudh", "milk", "दूध"),
    ("elaichi", "ilaichi", "cardamom", "इलायची"),
    ("jeera", "zeera", "cumin", "जीरा"),
    ("haldi", "turmeric", "हल्दी"),
    ("adrak", "ginger", "अदरक"),
    ("halwa", "halva", "हलवा"),
    ("kheer", "खीर"),
)
_ALIAS_OF = {word: group for group in ALIASES for word in group}

_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
_INDEX = re.compile(r"^[a-z0-9][a-z0-9_-]{0,200}$")
# Same pattern s11Search.ts strips; ASCII word boundaries match JavaScript's \b.
_URLISH = re.compile(r"\b(?:https?|blob|data|file):|\bwww\.", re.IGNORECASE | re.ASCII)
_TABLE = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff'\u2019\u02bc\u093c"}
_TABLE.update({0x0966 + i: str(i) for i in range(10)})


class SearchError(Exception):
    """Base class. Messages never include credentials, URLs or document text."""


class QueryTooLarge(SearchError, ValueError):
    pass


class InvalidDocument(SearchError, ValueError):
    pass


class Unavailable(SearchError):
    """The local engine could not be reached or dropped the connection."""


class SearchTimeout(Unavailable):
    pass


class InvalidResponse(SearchError):
    pass


class RefusedOperation(SearchError):
    """The adapter will not touch an index it did not create."""


class IndexExists(RefusedOperation):
    pass


# --- Normalization (mirror of s11Search.ts) -------------------------------------------------

def normalize_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower().translate(_TABLE)


def tokens(text: str) -> list[str]:
    words: list[str] = []
    current: list[str] = []
    for ch in normalize_text(text):
        if unicodedata.category(ch)[0] in "LMN":
            current.append(ch)
        elif current:
            words.append("".join(current))
            current = []
    if current:
        words.append("".join(current))
    return words


def legacy_fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).lower()


def validate_projection(doc: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(doc, Mapping) or set(doc) != {"id", *FIELDS}:
        raise InvalidDocument("A search document must have exactly the projected fields.")
    if not isinstance(doc["id"], str) or not _ID.match(doc["id"]):
        raise InvalidDocument("A search document id is invalid.")
    clean: dict[str, Any] = {"id": doc["id"]}
    for field in TEXT_FIELDS:
        value = doc[field]
        if not isinstance(value, str) or len(value) > _LIMITS[field] or _URLISH.search(value):
            raise InvalidDocument(f"Field {field} is not valid search text.")
        clean[field] = value
    for field in LIST_FIELDS:
        value = doc[field]
        if not isinstance(value, list) or len(value) > _MAX_ITEMS or not all(
            isinstance(v, str) and v and len(v) <= _ITEM_LIMIT and not _URLISH.search(v) for v in value
        ):
            raise InvalidDocument(f"Field {field} is not valid search text.")
        clean[field] = list(value)
    return clean


def projection_tokens(doc: Mapping[str, Any]) -> list[str]:
    words: set[str] = set()
    for field in FIELDS:
        value = doc[field]
        for text in [value] if isinstance(value, str) else value:
            words.update(tokens(text))
    return sorted(words)


def to_index_document(doc: Mapping[str, Any]) -> dict[str, Any]:
    clean = validate_projection(doc)
    clean["tokens"] = projection_tokens(clean)
    clean["legacy"] = legacy_fold(" ".join([clean["title"], clean["cook"], clean["memory"], clean["originalTitle"]]))
    return clean


# --- Mapping and queries ---------------------------------------------------------------------

def index_body() -> dict[str, Any]:
    """Explicit mapping. No stemming or stop words: "no sugar" must keep the word "no"."""
    def text() -> dict[str, Any]:
        return {"type": "text", "analyzer": "virasat_en", "fields": {"hi": {"type": "text", "analyzer": "virasat_hi"}}}

    return {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "analysis": {
                "analyzer": {
                    "virasat_en": {"type": "custom", "tokenizer": "standard", "filter": ["lowercase"]},
                    "virasat_hi": {
                        "type": "custom",
                        "tokenizer": "standard",
                        "filter": ["lowercase", "decimal_digit", "indic_normalization", "hindi_normalization"],
                    },
                }
            },
        },
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "id": {"type": "keyword"},
                **{field: text() for field in FIELDS},
                "tokens": {"type": "keyword"},
                "legacy": {"type": "keyword", "doc_values": False},
            },
        },
    }


def _wildcard_escape(text: str) -> str:
    return re.sub(r"([\\*?])", r"\\\1", text)


def query_terms(query: str) -> list[list[str]]:
    seen: set[str] = set()
    terms: list[list[str]] = []
    for word in tokens(query):
        if word in seen:
            continue
        seen.add(word)
        terms.append(sorted(_ALIAS_OF.get(word, (word,))))
    return terms


def build_search(query: str, size: int = MAX_RESULTS) -> dict[str, Any]:
    """Same matching rule as the browser: legacy substring OR every word (or alias) present."""
    if not isinstance(query, str):
        raise QueryTooLarge("The query must be text.")
    if len(query) > MAX_QUERY_CHARS:
        raise QueryTooLarge(f"Queries are limited to {MAX_QUERY_CHARS} characters.")
    if not isinstance(size, int) or not 1 <= size <= MAX_RESULTS:
        raise QueryTooLarge(f"Result size must be between 1 and {MAX_RESULTS}.")
    terms = query_terms(query)
    if len(terms) > MAX_TERMS:
        raise QueryTooLarge(f"Queries are limited to {MAX_TERMS} distinct words.")
    body: dict[str, Any] = {"size": size, "_source": False, "track_total_hits": False,
                            "sort": [{"_score": "desc"}, {"id": "asc"}]}
    legacy = legacy_fold(query.strip())
    if not legacy:
        body["query"] = {"match_all": {}}
        return body
    either: list[dict[str, Any]] = [{"wildcard": {"legacy": {"value": f"*{_wildcard_escape(legacy)}*"}}}]
    if terms:
        either.append({"bool": {"filter": [{"terms": {"tokens": term}} for term in terms]}})
    body["query"] = {
        "bool": {
            "filter": [{"bool": {"should": either, "minimum_should_match": 1}}],
            "should": [{
                "multi_match": {
                    "query": query.strip(),
                    "fields": ["title^3", "title.hi^3", "originalTitle", "originalTitle.hi", "cook", "cook.hi",
                               "memory", "memory.hi", "ingredients^2", "ingredients.hi^2", "instructions",
                               "instructions.hi", "cues", "cues.hi", "answers^2", "answers.hi^2"],
                    "operator": "or",
                }
            }],
        }
    }
    return body


# --- Transport -------------------------------------------------------------------------------

class Transport(Protocol):
    def request(self, method: str, path: str, body: Any | None = None) -> tuple[int, Any]:
        """Return (HTTP status, parsed JSON or None)."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class LoopbackTransport:
    """HTTP(S) client for a preconfigured local engine. Never follows proxies or redirects."""

    def __init__(self, base_url: str, *, username: str | None = None, password: str | None = None,
                 ca_file: str | None = None, allow_http: bool = False, timeout: float = 5.0) -> None:
        parts = urllib.parse.urlsplit(base_url)
        if parts.scheme not in ("https", "http") or (parts.scheme == "http" and not allow_http):
            raise RefusedOperation("Use https, or opt in to plain http on loopback.")
        if parts.username or parts.password or parts.query or parts.fragment or parts.path not in ("", "/"):
            raise RefusedOperation("The engine address must be scheme, loopback host and port only.")
        if not parts.hostname or not _loopback(parts.hostname):
            raise RefusedOperation("Only a loopback OpenSearch instance is allowed.")
        if not 0 < timeout <= 30:
            raise RefusedOperation("Timeout must be between 0 and 30 seconds.")
        self._base = f"{parts.scheme}://{parts.netloc}"
        self._timeout = timeout
        self._headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if username is not None or password is not None:
            if not username or not password:
                raise RefusedOperation("Give both a username and a password, or neither.")
            token = base64.b64encode(f"{username}:{password}".encode()).decode()
            self._headers["Authorization"] = f"Basic {token}"
        handlers: list[Any] = [urllib.request.ProxyHandler({}), _NoRedirect()]
        if parts.scheme == "https":
            handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=ca_file)))
        self._opener = urllib.request.build_opener(*handlers)

    def __repr__(self) -> str:  # never show credentials
        return f"LoopbackTransport({self._base!r})"

    def request(self, method: str, path: str, body: Any | None = None) -> tuple[int, Any]:
        if not path.startswith("/") or "//" in path or ".." in path:
            raise RefusedOperation("Invalid request path.")
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        req = urllib.request.Request(self._base + path, data=data, method=method, headers=self._headers)
        try:
            with self._opener.open(req, timeout=self._timeout) as resp:
                status, raw = resp.status, resp.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as err:
            status, raw = err.code, err.read(MAX_RESPONSE_BYTES + 1)
        except (socket.timeout, TimeoutError) as err:
            raise SearchTimeout("The local search engine timed out.") from err
        except urllib.error.URLError as err:
            if isinstance(err.reason, (socket.timeout, TimeoutError)):
                raise SearchTimeout("The local search engine timed out.") from err
            raise Unavailable("The local search engine is not reachable.") from err
        except (ConnectionError, OSError) as err:
            raise Unavailable("The connection to the local search engine failed.") from err
        return status, parse_body(raw)


def parse_body(raw: bytes) -> Any:
    if len(raw) > MAX_RESPONSE_BYTES:
        raise InvalidResponse("The search engine response was too large.")
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as err:
        raise InvalidResponse("The search engine response was not JSON.") from err


# --- Adapter ---------------------------------------------------------------------------------

def new_test_index_name() -> str:
    return TEST_INDEX_PREFIX + secrets.token_hex(6)


def _error_type(body: Any) -> str:
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        kind = body["error"].get("type")
        return kind if isinstance(kind, str) else ""
    return ""


class CookbookIndex:
    """One disposable index created and owned by this object."""

    def __init__(self, transport: Transport, index: str) -> None:
        if not isinstance(index, str) or not _INDEX.match(index) or not index.startswith(TEST_INDEX_PREFIX):
            raise RefusedOperation(f"Index names must start with {TEST_INDEX_PREFIX!r}.")
        self._t = transport
        self.index = index
        self.created = False

    def _call(self, method: str, path: str, body: Any | None = None) -> tuple[int, Any]:
        try:
            status, data = self._t.request(method, path, body)
        except SearchError:
            raise
        except (socket.timeout, TimeoutError) as err:
            raise SearchTimeout("The local search engine timed out.") from err
        except (ConnectionError, OSError) as err:
            raise Unavailable("The connection to the local search engine failed.") from err
        if not isinstance(status, int):
            raise InvalidResponse("The search engine returned no status.")
        return status, data

    def _owned(self) -> None:
        if not self.created:
            raise RefusedOperation("This adapter only uses an index it created.")

    def create(self) -> None:
        if self.created:
            return
        status, body = self._call("PUT", f"/{self.index}", index_body())
        if status == 200 and isinstance(body, dict) and body.get("acknowledged") is True:
            self.created = True
            return
        if status == 400 and _error_type(body) == "resource_already_exists_exception":
            raise IndexExists("That index already exists; it was left untouched.")
        raise InvalidResponse(f"Index creation failed with status {status}.")

    def put(self, doc: Mapping[str, Any]) -> None:
        """Index or fully replace one document."""
        self._owned()
        clean = to_index_document(doc)
        status, body = self._call("PUT", f"/{self.index}/_doc/{clean['id']}?refresh=wait_for", clean)
        if status not in (200, 201) or not isinstance(body, dict) or body.get("result") not in ("created", "updated"):
            raise InvalidResponse(f"Indexing failed with status {status}.")

    def put_all(self, docs: Iterable[Mapping[str, Any]]) -> None:
        for doc in docs:
            self.put(doc)

    def remove(self, doc_id: str) -> bool:
        """Delete one document from this index. False if it was already gone."""
        self._owned()
        if not isinstance(doc_id, str) or not _ID.match(doc_id):
            raise InvalidDocument("A search document id is invalid.")
        status, body = self._call("DELETE", f"/{self.index}/_doc/{doc_id}?refresh=wait_for")
        if status == 404:
            return False
        if status == 200 and isinstance(body, dict) and body.get("result") == "deleted":
            return True
        raise InvalidResponse(f"Delete failed with status {status}.")

    def search(self, query: str, *, known_ids: Iterable[str] | None = None, size: int = MAX_RESULTS) -> list[str]:
        """Matching ids, best first. Ids missing from known_ids (stale copies) are dropped."""
        self._owned()
        body = build_search(query, size)
        status, data = self._call("POST", f"/{self.index}/_search", body)
        if status != 200:
            raise InvalidResponse(f"Search failed with status {status}.")
        hits = data.get("hits") if isinstance(data, dict) else None
        rows = hits.get("hits") if isinstance(hits, dict) else None
        if not isinstance(rows, list) or len(rows) > size:
            raise InvalidResponse("The search response had no valid hits.")
        known = None if known_ids is None else set(known_ids)
        ids: list[str] = []
        for row in rows:
            doc_id = row.get("_id") if isinstance(row, dict) else None
            if not isinstance(doc_id, str) or not _ID.match(doc_id):
                raise InvalidResponse("The search response contained an invalid id.")
            if doc_id in ids or (known is not None and doc_id not in known):
                continue
            ids.append(doc_id)
        return ids

    def drop(self) -> None:
        """Delete the index, only if this object created it."""
        self._owned()
        status, body = self._call("DELETE", f"/{self.index}")
        if status == 200 and isinstance(body, dict) and body.get("acknowledged") is True:
            self.created = False
            return
        raise InvalidResponse(f"Index removal failed with status {status}.")


def same_ids(a: Sequence[str], b: Sequence[str]) -> bool:
    return sorted(a) == sorted(b)
