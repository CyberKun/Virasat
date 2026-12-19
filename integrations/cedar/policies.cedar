// Virasat Sprint 12: authorization for the optional local cookbook search service.
//
// Everything is denied unless a permit below matches and no forbid matches.
// The server derives every principal and resource from a random session capability.
// No value in these entities comes from a browser claim about owner, role or index.

// A browser session may use only the one collection created for it, while both are live,
// and may write only the fields the person agreed to share.
@id("owner-uses-own-live-collection")
permit (
  principal is Virasat::Session,
  action in [
    Virasat::Action::"create",
    Virasat::Action::"sync",
    Virasat::Action::"query",
    Virasat::Action::"remove",
    Virasat::Action::"revoke"
  ],
  resource is Virasat::Collection
)
when {
  resource.owner == principal &&
  context.now < principal.expiresAt &&
  context.now < resource.expiresAt &&
  resource.fields.containsAll(context.fields)
};

// After revocation nothing may be added, read or changed. Revoke itself stays allowed so a
// failed deletion can be retried.
@id("nothing-after-revocation")
forbid (
  principal,
  action in [
    Virasat::Action::"create",
    Virasat::Action::"sync",
    Virasat::Action::"query",
    Virasat::Action::"remove"
  ],
  resource is Virasat::Collection
)
when { resource.revoked };

// The server's own cleanup may delete a collection only once it is revoked or expired.
@id("janitor-deletes-ended-collections")
permit (
  principal == Virasat::Service::"janitor",
  action == Virasat::Action::"expire",
  resource is Virasat::Collection
)
when { resource.revoked || context.now >= resource.expiresAt };
