"""SIMULATED stand-in for policies.cedar, for offline tests only.

This is a hand-written Python reading of the three policies. It is not Cedar and passing tests
with it does not verify authorization. It marks itself genuine = False, so the search service
refuses it unless a test passes allow_simulated=True. test_virasat_cedar.py runs the same
decision table through a real Cedar runtime when one is available, to show the two agree.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

_REF = re.compile(r'^Virasat::(Session|Collection|Service|Action)::"([A-Za-z0-9_-]{1,100})"$')
_OWNER_ACTIONS = {"create", "sync", "query", "remove", "revoke"}
_CLOSED_AFTER_REVOKE = {"create", "sync", "query", "remove"}


class SimulatedPolicy:
    name = "simulated-policy-mirror"
    genuine = False

    def __init__(self) -> None:
        self.calls = 0

    def is_authorized(self, request: Mapping[str, Any], entities: Sequence[Mapping[str, Any]]) -> bool:
        self.calls += 1
        try:
            p_kind, p_id = _REF.match(request["principal"]).groups()  # type: ignore[union-attr]
            a_kind, action = _REF.match(request["action"]).groups()  # type: ignore[union-attr]
            r_kind, r_id = _REF.match(request["resource"]).groups()  # type: ignore[union-attr]
            if a_kind != "Action" or r_kind != "Collection":
                return False
            store = {(e["uid"]["type"].split("::")[-1], e["uid"]["id"]): e["attrs"] for e in entities}
            res = store.get(("Collection", r_id))
            if res is None:
                return False
            ctx = request["context"]
            now = ctx["now"]
            if action in _CLOSED_AFTER_REVOKE and res["revoked"] is True:
                return False
            if action in _OWNER_ACTIONS and p_kind == "Session":
                principal = store.get(("Session", p_id))
                if principal is None:
                    return False
                owner = res["owner"]["__entity"]
                return (owner == {"type": "Virasat::Session", "id": p_id}
                        and now < principal["expiresAt"] and now < res["expiresAt"]
                        and set(ctx["fields"]) <= set(res["fields"]))
            if action == "expire" and p_kind == "Service" and p_id == "janitor":
                return res["revoked"] is True or now >= res["expiresAt"]
            return False
        except Exception:
            return False
