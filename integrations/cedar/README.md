# Local Cedar authorization for cookbook search

Authorization for the optional local cookbook search service (`integrations/opensearch/s12_api.py`). The policies run in a maintained open-source Cedar runtime on this computer. There is no Amazon Verified Permissions call, no network access and no account system.

| Path | Purpose |
| --- | --- |
| `policies.cedar` | Three policies: owner may use its own live collection with consented fields only; nothing but revoke after revocation; the server janitor may delete only revoked or expired collections. Everything else is denied. |
| `schema.cedarschema.json` | Cedar JSON schema: `Virasat::Session`, `Virasat::Collection`, `Virasat::Service` and six actions. Policies are validated against it when an evaluator loads. |
| `virasat_cedar.py` | Adapter. `CedarPyEvaluator` (cedarpy) and `CedarCliEvaluator` (cedar-policy-cli), `load_evaluator()`, and the fail-closed `Authorizer`. Standard library only. |
| `policy_mirror.py` | SIMULATED Python reading of the policies for offline tests. Marked `genuine = False`; the service refuses it unless a test opts in. |
| `test_virasat_cedar.py` | Shared decision table (simulated and, when enabled, genuine), fail-closed and file checks. |

## Runtime setup (not installed by this project)

Either runtime works. Cedar 3.0 or later is required (the policies use `is`).

- cedarpy: `pip install cedarpy` into the Python environment that runs `server.py`. Source: <https://github.com/k9securityio/cedar-py>. It embeds the `cedar-policy` Rust crate.
- cedar-policy-cli: `cargo install cedar-policy-cli`, then set `VIRASAT_CEDAR_CLI` to the absolute path of `cedar.exe`. Source: <https://github.com/cedar-policy/cedar>.

`VIRASAT_CEDAR` picks the runtime: `auto` (default; cedarpy, then the CLI), `cedarpy`, `cli` or `off`. If none is usable, the search service answers `503 no_evaluator` and nothing is indexed.

## Tests

From the repository root:

```powershell
.\local.ps1 -m unittest discover -s integrations/cedar -v
# Genuine Cedar (opt-in, after installing a runtime as above):
$env:VIRASAT_CEDAR_LIVE = "1"
.\local.ps1 -m unittest discover -s integrations/cedar -v
.\local.ps1 -m unittest discover -s integrations/opensearch -v   # GenuineCedarService runs too
Remove-Item Env:VIRASAT_CEDAR_LIVE
```

Without a runtime the `GenuineCedar` tests skip with the reason, and only the simulated mirror and mocked failure tests run. Those do not show that Cedar itself authorizes correctly.

## Scope

The principal is a random session id bound server-side to a random 256-bit capability. This keeps one browser tab's copy apart from another's on the same computer. It is not multi-user security: anyone who can read that tab's memory, or who controls the local machine or the OpenSearch node, is outside this model.
