# ehgraph: A Graph Database for Topology

<span class="status status-partial">PARTIAL</span>

ehgraph is the NoETL ecosystem's labeled-property graph database, for
topology: what is connected to what. It runs as its own server, or
embedded in noetl-server. Server **v4.10.1** embeds git **`f200516`**
(2026-11-10, `Cargo.toml:252`). ehgraph has **no release tag**. The
embedded graph stays off unless `NOETL_EHGRAPH_EMBEDDED` is exactly
`true`. On production it is embedded and idle (dated record,
2026-11-22; [15.1](ch15-01-three-stores.md)).

The chapter is PARTIAL for those two reasons: an untagged revision, and
a switch that is off by default. Code facts are from `f200516` and from
server v3.161.2. Production facts are from the dated public record.
Where ehgraph's own pages disagree with the code at that revision, the
chapter follows the code and names the page.

Standalone ehgraph has moved on since that pin. On 2026-12-21
[PR #51](https://github.com/noetl/ehgraph/pull/51) merged to ehgraph
`main` as **`fbc9594`**: native read-only mmap CSR snapshots, which
raise `STORE_FORMAT` from 2 to 3 (wiki page "Read-Only Mmap CSR
Snapshots and Multi-Tenant Architecture", `cc84b37`; the wiki page at
`cc84b37` was written before the merge and still lists PR #51 as
open). The embedded
server pin described in this chapter is `f200516` (server v4.10.1), a
build whose `STORE_FORMAT` constant is 2 (files stay at format 1 on
disk until compaction runs), so that embedded graph does not have
format 3. Sections that describe format 3 name
`fbc9594`. The remaining sections of this chapter describe the
embedded `f200516` pin (and the TARGET designs in 15.7). The warm-pool
tenant router
([PR #50](https://github.com/noetl/ehgraph/pull/50)) and the snapshot
puller ([PR #49](https://github.com/noetl/ehgraph/pull/49)) are still
open. They build on the dedicated tenant-container PoC of
[PR #47](https://github.com/noetl/ehgraph/pull/47), which opens
LadybugDB `graph.lbdb` files, not ehgraph `graph.csr`, so they do not
build on format 3 yet.

## Sections

- [15.1 Three Stores, Three Jobs](ch15-01-three-stores.md) <span class="status status-real">REAL</span> — Postgres is the system of record, EHDB carries the buses, ehgraph is a topology read model and stores nothing in EHDB.
- [15.2 The Model](ch15-02-model.md) <span class="status status-partial">PARTIAL</span> — one label per node, typed properties, soft deactivation, a per-namespace change log, snapshots and session graphs, one primary per domain, and format-3 read-only mmap CSR snapshots (`fbc9594`, not in the server pin) compared with other graph database categories.
- [15.3 Querying](ch15-03-query.md) <span class="status status-partial">PARTIAL</span> — the openCypher subset, Query API v2, Bolt on the standalone server, and the TCK 2024.3 recount.
- [15.4 Transactions](ch15-04-transactions.md) <span class="status status-partial">PARTIAL</span> — snapshot reads, one serializable commit, and conditional commits with `expect`.
- [15.5 ehgraph Inside the Server](ch15-05-embedded.md) <span class="status status-partial">PARTIAL</span> — the `noetl-cluster` mount, the single-writer declaration, the instance graph, and rollback across format versions.
- [15.6 Operations](ch15-06-operations.md) <span class="status status-partial">PARTIAL</span> — backup to a directory or GCS, compaction (off by default), memory budgets, folder-based format-3 snapshots compared with database export/import, and the [Size M benchmarks reported by PR #51](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3).
- [15.7 Where It Is Heading](ch15-07-where-next.md) <span class="status status-target">TARGET</span> — the designs that would use ehgraph as a read model of runtime topology, and a [multi-tenant cloud setup for mixed tenant sizes, with a warm pool and atomic reload](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload) (partly merged, partly open). Read replicas are not built.

```admonish note title="Three pages are behind the code at f200516"
`docs/wiki/Roadmap.md` still lists compaction and "an S3 or GCS client"
as not in this release. `docs/wiki/Architecture.md` still describes the
backup prefix as a directory standing in for an object store.
`docs/wiki/Embedding.md` still says noetl-server pins `760f572`.
[15.5](ch15-05-embedded.md) and [15.6](ch15-06-operations.md) follow
the code and quote the stale sentences beside it.
```

## Check your understanding

{{#quiz ../quizzes/ch15-00.toml}}
