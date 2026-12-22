# The HTTP API

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> **Not yet written.** This section will explain how the catalog is
> served over HTTP at `/api/catalog/*`: the routes for declaring,
> reading, deleting and restoring entities, ingesting documents and
> checking constraints; how writes are authorized with a shared
> internal token (503 when the token is not configured, 403 when the
> request's header is wrong); and why reads return the full
> accumulated set for a key rather than the last row
> ([16.3](ch16-03-datasets.md)). The README's route list is shorter
> than the router's; that gap is named in
> [Chapter 16](ch16-00-distributed-catalog.md).

## Sources

- To be written from `router` in `crates/catalog-api/src/lib.rs` at git `473b2d5`. Write auth reads `NOETL_INTERNAL_API_TOKEN`. The README's route list omits `DELETE`, `/restore`, `/ingest` and `/constraints`; the router registers all four.
