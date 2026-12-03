# The HTTP API

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. This section will cover `router` in
> `crates/catalog-api/src/lib.rs` at git `473b2d5`: the routes, write
> auth (`NOETL_INTERNAL_API_TOKEN`, 503 when unset, 403 on a bad
> header), and full-set reads. The README's route list omits `DELETE`,
> `/restore`, `/ingest` and `/constraints`; the router registers them.
> That gap is named in [Chapter 16](ch16-00-distributed-catalog.md).
