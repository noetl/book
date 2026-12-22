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
a switch that is off by default. Most code facts describe the embedded
revision `f200516` and server v3.161.2. Production facts come from the
dated public record. Where ehgraph's own documentation lags the code at
that revision, the chapter follows the code (see [Sources](#sources)).

Standalone ehgraph has moved on since that revision. Its newer
snapshot format, format 3, stores a graph's adjacency index already
built, so a reader can map the index into memory instead of rebuilding
it from the raw data. That changes how fast a graph becomes ready to
query, how much memory each reader needs, and how a graph is backed
up, and it opens a design for serving many tenants from immutable
snapshot files. Format 3 is merged in standalone ehgraph but is not in
the revision the server embeds
([15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3),
[15.5](ch15-05-embedded.md#rollback-refuses-a-format-it-does-not-know)).
The multi-tenant design that would use it is TARGET: its snapshot
puller and tenant router are not merged
([15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload)).
Sections that describe format 3 say so.

## Sections

- [15.1 Three Stores, Three Jobs](ch15-01-three-stores.md) <span class="status status-real">REAL</span> — Postgres is the system of record, EHDB carries the buses, ehgraph is a topology read model and stores nothing in EHDB.
- [15.2 The Model](ch15-02-model.md) <span class="status status-partial">PARTIAL</span> — one label per node, typed properties, soft deactivation, a per-namespace change log, snapshots and session graphs, one primary per domain, and format-3 read-only mmap CSR snapshots compared with other graph database categories.
- [15.3 Querying](ch15-03-query.md) <span class="status status-partial">PARTIAL</span> — the openCypher subset, Query API v2, Bolt on the standalone server, and the TCK 2024.3 recount.
- [15.4 Transactions](ch15-04-transactions.md) <span class="status status-partial">PARTIAL</span> — snapshot reads, one serializable commit, and conditional commits with `expect`.
- [15.5 ehgraph Inside the Server](ch15-05-embedded.md) <span class="status status-partial">PARTIAL</span> — the `noetl-cluster` mount, the single-writer declaration, the instance graph, and rollback across format versions.
- [15.6 Operations](ch15-06-operations.md) <span class="status status-partial">PARTIAL</span> — backup to a directory or GCS, compaction (off by default), memory budgets, backing up format-3 snapshot folders, the measured cost of opening them, and the measured cost of three isolation runtimes.
- [15.7 Where It Is Heading](ch15-07-where-next.md) <span class="status status-target">TARGET</span> — the designs that would use ehgraph as a read model of runtime topology, a multi-tenant design for serving graphs of very different sizes from immutable snapshots, and the choice of host and isolation tier. Read replicas are not built.

## Sources

- Embedded revision: server v4.10.1 pins ehgraph git `f200516`
  (2026-11-10, `Cargo.toml:252`); ehgraph has no release tag.
- Production state: the dated public record of 2026-11-22, detailed in
  [15.1](ch15-01-three-stores.md).
- Three ehgraph wiki pages are behind the code at `f200516`, and the
  chapter follows the code: `docs/wiki/Roadmap.md` still lists
  compaction and "an S3 or GCS client" as not in this release;
  `docs/wiki/Architecture.md` still describes the backup prefix as a
  directory standing in for an object store; `docs/wiki/Embedding.md`
  still says noetl-server pins `760f572`. The stale sentences are
  quoted in the Sources sections of [15.5](ch15-05-embedded.md#sources)
  and [15.6](ch15-06-operations.md#measurement-notes-and-sources).

## Check your understanding

{{#quiz ../quizzes/ch15-00.toml}}
