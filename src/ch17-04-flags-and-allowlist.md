# Flags and the Fail-Closed Allowlist

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. This section will list every switch the two sides
> need, in enable order, with its default and its prod value:
> `NOETL_CATALOG_CAS` and `NOETL_CATALOG_PINNING` (prerequisites),
> `NOETL_CATALOG_DISCOVERY` with `NOETL_CATALOG_PEER_KEY_FILE`,
> `NOETL_CATALOG_PEERS` and `NOETL_CATALOG_SELF_URL` (the peer key and
> registration), `NOETL_INSTANCE_TRUSTED_IDS` on both sides (trust is
> mutual), then `NOETL_CATALOG_REMOTE_CALLS` and
> `NOETL_CATALOG_REMOTE_MODE` on the caller and
> `NOETL_CATALOG_REMOTE_SERVE` and `NOETL_CATALOG_REMOTE_SERVE_ALLOW` on
> the owner. The allowlist is path globs and fails closed: with none,
> every peer execute is refused, and a `peer/…` path is never served
> onward. Flags are strict `"true"`. Facts from `noetl/server`
> `src/services/catalog_remote.rs` at v3.165.5.
>
> Since server v4.7.0 the allowlist is not the only way in:
> `NOETL_INSTANCE_TRUST=enroll` trusts ids enrolled with a token
> (default one use, configurable up to 100) as well, and since v4.8.1
> the catalog peer lookup skips a peer that is not trusted now. Those,
> and the other instance flags added in v4.5.0–v4.8.0
> (`NOETL_INSTANCE_STORE`, `NOETL_INSTANCE_PUSH`,
> `NOETL_INSTANCE_PUSH_ORIGINS`, `NOETL_INSTANCE_PUSH_CONCURRENCY`),
> are listed in [17.1](ch17-01-instance-registry.md#the-flags-in-one-place),
> checked at server v4.9.0. The durable inbox, enrollment and push
> features are off by default; the v4.8.1 filter is on whenever the
> registry is mounted. `NOETL_INSTANCE_PUSH_CONCURRENCY` defaults to 32
> when push is on.
