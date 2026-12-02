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
