# The Model: a Labeled Property Graph with History

<span class="status status-partial">PARTIAL</span>

ehgraph stores a **labeled property graph**: nodes and directed edges,
each with one type and a map of properties, plus the history of how
that graph changed. This page is the model at git **`f200516`**
(2026-11-10), except for the two subsections on format-3
snapshots below. It is PARTIAL for the same reason as the
chapter: ehgraph
has no release tag, and the server embeds it behind
`NOETL_EHGRAPH_EMBEDDED`, off by default
([15.1](ch15-01-three-stores.md)). How to query the model is
[15.3](ch15-03-query.md). How a batch becomes one version is
[15.4](ch15-04-transactions.md).

The word **label** on this page is the graph type. A playbook tool-list
label is a different term ([Appendix G](appendix-07-glossary.md)).

## One type, and a property map

`docs/wiki/Cypher.md` §1 maps the store onto openCypher:

| In the store | What a query sees |
|---|---|
| A **namespace** | The graph. The request chooses it (`namespace`, `/db/{namespace}`, or Bolt `database=`). A query does not name the namespace |
| A node's `type`, exactly one | Its label. `(n:AccessPoint)` matches `type = "AccessPoint"`. A node with no type, or with a second type, is refused ([15.3](ch15-03-query.md)) |
| An edge's `type` | The relationship type. Edges are directed |
| `props`: string, int, float, bool, timestamp, list, or map | Properties. A timestamp is stored as a timestamp and reads back as `{"$timestamp": "<rfc3339>"}`. Timestamps compare with each other |
| Caller-chosen string `id` | The reserved property `id`. It is never stored inside `props`. Matching `{id: …}` is a direct lookup |
| Default edge id `edge:{src}:{type}:{dst}:{origin}` | One relationship for a `(start, type, end)` triple, unless the write gives the edge its own `id` |

JSON numbers with no fraction are integers (`docs/wiki/API-and-MCP.md`).
An edge whose `src` or `dst` is missing or inactive is rejected, and
the whole batch is rejected with it. ehgraph does not create a
placeholder node.

An optional file `data_dir/schemas/<namespace>.json` turns validation
on for that namespace. Without the file the namespace is schemaless.
With `"strict": true`, only declared types are accepted and `required`
properties must be present (`docs/wiki/Getting-Started.md`).

Each element also carries `first_seen`, `last_seen`, `source`,
`origin`, `execution_id`, and `version_updated`. Cypher reads them with
`eh.firstSeen`, `eh.lastSeen`, `eh.source`, `eh.origin`,
`eh.executionId`, `eh.version`, and `eh.active`.

## Deleting keeps the history

`DELETE` and `graph.deactivate` **soft-deactivate**. The element stays,
with its history and its versions (`docs/wiki/Cypher.md`;
`crates/ehgraph-cypher/src/exec.rs:80-81`, as [15.3](ch15-03-query.md)
cites). A deactivation bumps `version_updated`. `MATCH` and
`graph.query` see active elements unless the request asks for inactive
ones (`active: false`) or for either (`active: "any"`).

`MERGE` on a deactivated id reactivates it. An identical upsert, same
ids and same content, writes nothing and does not bump the version.

## The change log is the authority

Each namespace has its own monotonic `graph_version`. A write batch is
one framed record: `magic || version || length || crc32 || json body`,
with ehgraph's magic `EHGR`. The shape is the one EHDB's L0 log uses.
The process does not link EHDB and does not write an EHDB dataset
(`docs/wiki/Architecture.md`; the README states the same boundary).

A write is acknowledged only after the frame is fsynced and the head
pointer is published. If the process dies after the frame is durable
and before the head file moves, the next open fast-forwards the head.
A torn tail is truncated and ignored.

Replaying a batch with the same idempotency key does not change state
or version. An identical upsert with no key is also a no-op. Keys are
remembered per namespace for a bounded window (`docs/wiki/API-and-MCP.md`):

- **Time (DEFAULT):** `[store] idempotency_window_s`, 24 hours, measured on the log clock (the highest committed `ts_ms`, which never goes backwards), not on the wall clock (`crates/ehgraph/src/config.rs:155-157`).
- **Count (DEFAULT):** `[store] idempotency_max_keys`, 100,000. The oldest keys go first (`config.rs:159-161`).

Inside the window, the same key with a different payload is
`CONFLICT`. After the key is forgotten, a retry is a new write planned
against the current graph: an unchanged upsert is still a no-op, a
retry that lands after someone else changed those elements re-applies
the old payload, and a reused key with a different payload is accepted.

Parts seal on size, on record count, or on age. The defaults are 8 MiB,
1,024 records, and 30 seconds, and the age seal is on
(`config.rs:367-375`, `default_seal_age`). Sealed parts are immutable.
That age bound is how long a record can sit in the unshipped tail a
backup can still lose ([15.6](ch15-06-operations.md)).

Materialized state and session graphs are derived. Deleting
`namespaces/<name>/derived/` and reopening rebuilds them from full
snapshots plus the log.

## Snapshots and session graphs

`graph.snapshot.create` writes an Arrow IPC snapshot at the current
head. The scope defaults to the full namespace.

A session opens explicitly (`graph.session.open`) or on first use. The
server loads one scope — the full namespace, a property filter, a k-hop
neighbourhood, or a named snapshot — builds Arrow record batches and a
CSR adjacency index, and pins that `graph_version`. Later reads in the
session do not touch the log. `graph.session.refresh` builds a new
graph and swaps it in. A read that started before the swap finishes on
the old version.

Sessions are read-only. A write that names a `graph_session_id` returns
`READ_ONLY_SESSION`. Writes go to the log and show up in the session
only after a refresh.

Memory has a per-session cap and a global budget
([15.6](ch15-06-operations.md)). On overflow the server drops only
sessions that are already closed or expired, then returns
`MEMORY_BUDGET_EXCEEDED`. It does not evict an active session. The
idle timeout is 300 seconds and the maximum lifetime is 24 hours
(DEFAULT, `config.rs:358-363`). A later read with that id returns
`SESSION_EXPIRED`.

Two owners who load the same scope get two resident graphs. Copies are
not shared. Concurrent first loads for the same owner and the same
scope share one load.

### Read-only mmap CSR snapshots (STORE_FORMAT 3)

A session graph is fast to query because the server holds its
adjacency in a **compressed sparse row (CSR)** index: the neighbours of
each node sit together in one array, so a hop is a short scan. Getting a graph ready to query from a
snapshot is the expensive part. A reader that starts from the Arrow
files has to read and parse every node and edge, rebuild the graph and
its adjacency in its
own private heap memory, and only then answer the first query.

**Format-3 snapshots** move that work to publication time. The writer
stores the finished index as one more immutable file, **`graph.csr`**,
next to `meta.json`, `nodes.arrow` and `edges.arrow`. A reader checks
the files and maps `graph.csr` into memory read-only, and it can answer
queries straight away. The index is small next to the data it
describes: at Size M (100,009 nodes / 999,954 edges), `graph.csr` is
16.80 MB, 9.4% of the Arrow bytes (`nodes.arrow` 19.68 MB,
`edges.arrow` 158.56 MB) (MEASURED by ehgraph, one Size M fixture, produced at PR #51
commit `12bb435`, commit dated 2026-12-21).

```text
Format 2 snapshot (before)              Format 3 snapshot
--------------------------              -----------------------------------

 nodes.arrow + edges.arrow               meta.json + nodes.arrow
          |                              + edges.arrow + graph.csr
          v                                        |
 Read + parse Arrow                                v
          |                              Verify digests
          v                              (SHA-256 / fs-verity)
 Rebuild graph and adjacency                       |
 in private heap memory                            v
          |                              mmap graph.csr read-only:
          v                              no lock, no writes, no rebuild
 Ready to query                                    |
                                                   v
                                         Ready to query
```

The mapped pages are file-backed rather than private heap. Several
readers on one host that map the same snapshot can therefore share the
underlying pages through the operating system's page cache (in plain
containers or processes on Linux; gVisor and microVMs behave
differently, see [15.7](ch15-07-where-next.md#container-os-and-tenant-isolation-runtimes)), and at Size M
most of the mapped reader's resident memory was shareable rather
than private. That is the
property the multi-tenant design in
[15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload)
relies on.

According to ehgraph's design notes (its wiki), the format-3 read-only open
**takes no lock and writes nothing**, and before it maps the files it
verifies them against SHA-256 digests (fs-verity compatible) or, where
the filesystem supports it, against kernel fs-verity. This is separate
from opening a writable `data_dir` as the primary, which takes
`data_dir/LOCK` ([below](#one-primary-per-topology-domain)). Format-3
snapshots stay backward compatible in one direction: older, format-2
snapshots, which have no `graph.csr`, still open through the Arrow
rebuild path.

<span class="status status-partial">PARTIAL</span> Format 3 is merged
in standalone ehgraph (`STORE_FORMAT` raised from 2 to 3). The graph
embedded in the server is built from the earlier revision `f200516`,
whose `STORE_FORMAT` is 2, and is expected to refuse
format-3 files; that refusal is inferred from its strict-format
rule and was not re-tested
([15.5](ch15-05-embedded.md#rollback-refuses-a-format-it-does-not-know)).
"ehgraph v3" elsewhere in this chapter means format-3 snapshots; it is
not a numbered ehgraph release. Sources and the limits of what was
checked are listed under [Sources](#sources) at the end of this page.

The measured open times, memory, snapshot creation cost and reload
swap are in
[15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3).
In short (MEASURED by ehgraph, Linux/amd64 test host, 10 samples per
mode and cache state; benchmarks produced at ehgraph commit `12bb435`,
commit dated 2026-12-21; run date not stated): a warm mapped open of the Size M
snapshot plus the first 1-hop query took 222.56 ms p50, against
4,074.45 ms for the earlier Arrow loader, and used 61.9 MiB resident,
of which 1.3 MiB was private heap.

### How ehgraph v3 compares with other graph database categories

Format-3 snapshots suggest a different way to serve graphs: publish an
immutable file once, and let many readers map it. The table
compares that approach with other kinds of graph database, along the
questions that matter when many tenants have graphs of very different
sizes: how tenants are isolated, what memory an idle tenant costs, how
a graph becomes ready to query, and what unit is backed up.

The comparison is **qualitative**. The idle-memory figures for other
products are quoted from ehgraph's
[Graph DB Evaluation Report](https://github.com/noetl/ehgraph/wiki/Graph-DB-Evaluation-Report)
(MEASURED in that report's revision 6 benchmark rerun on its
amd64 and arm64 hosts, 2026-12-13, one run per configuration and host);
they were not measured in the format-3 benchmarks, and the only
numbers measured for format 3 are ehgraph's own, in
[15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3).

| Architecture | Example products | Tenant isolation model | Memory while a tenant is idle | Getting a graph ready to query | Backup and restore unit | Fit for many tenants of very different sizes |
|---|---|---|---|---|---|---|
| **ehgraph v3 read-only mmap CSR snapshots** | ehgraph | One immutable snapshot folder per tenant; a reader maps only the tenant it serves | None for the tenant's graph: the folder sits in object storage until a reader claims it | Map `graph.csr` read-only: ~0.22 s warm p50 open + first 1-hop query on Linux/amd64 at Size M (MEASURED by ehgraph, 10 samples; benchmarks produced at `12bb435`, commit dated 2026-12-21; run date not stated) | A folder of immutable files (copy + digest check) | Strong: memory is used only by active tenants, and one snapshot format serves small and large tenants |
| **Monolithic graph servers** | Neo4j (CE single instance; EE Raft cluster) | One database or instance per tenant, or labels inside a shared database | The server keeps its heap and page cache reserved (Neo4j CE: about 3.6 GiB idle at Size M; Graph DB Evaluation Report section 3.8, quoted from the wiki) | Server stays running with the store open | Database dump / backup command, then restore or import | Weak to medium: each always-on server pays its baseline memory even when its tenants are idle |
| **Multi-model graph servers** | ArcadeDB | Separate database per tenant on one server | Server process stays resident (ArcadeDB: about 86-90 MiB idle at Size M) | Server stays running | Database export / backup, then import | Medium: several databases per server, but tenants share one process and its memory |
| **RDBMS graph extensions** | PostgreSQL + Apache AGE + pgvector | Schema or database per tenant inside one cluster | The cluster stays running; graph traversals run as SQL joins or recursive queries | Cluster stays running; indexes live in tables | `pg_dump` / `pg_restore`, base backup + WAL | Medium: mature operations, but shared buffers and connections are sized for the peak, and graph hops cost joins |
| **In-memory graph modules** | Memgraph, FalkorDB | One instance or graph per tenant | Instance stays resident (Memgraph: about 0.5 GiB idle at Size M) | Load the graph into memory | Snapshot / dump files, or persistence files | Medium: fast queries, but memory is held for every loaded tenant |
| **Arrow rebuild baseline (the earlier loader)** | ehgraph before format 3 (`arrow-rebuild` mode in 15.6 Table 1, not `v2-rebuild`) | One snapshot folder per tenant | None once released | Read Arrow and rebuild the graph in private heap: ~4.1 s open + first 1-hop query and 3,184.7 MiB resident (about 3.1 GiB) in 15.6 Table 1 at Size M (MEASURED by ehgraph, same benchmark set) | A folder of immutable files | Medium: same folder model, but each open is slow and memory-heavy |

The format-3 row mixes two statuses. The snapshot format, its open
time and memory, and the folder as the backup unit are
<span class="status status-partial">PARTIAL</span>: merged in
standalone ehgraph, not in the server's embedded build. The
tenant-isolation, idle-memory and multi-tenant-fit cells describe the
design in
[15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload)
and are <span class="status status-target">TARGET</span>: the pieces
that pull snapshots and route tenants to readers, the snapshot
puller and the tenant router, are not merged, and the existing
tenant-container proof of concept opens
LadybugDB files, not `graph.csr`. The "fit" column is a design
judgement from ehgraph's design notes, not a benchmark.

## One primary per topology domain

You run one instance per purpose. The README's examples are `ehgraph-noetl-cluster` (embedded
in the server) and `ehgraph-network` (standalone, for qnetmon). Each
instance is a single primary. Instances do not know about each other.
Read replicas are named in the config and refused at open
([15.7](ch15-07-where-next.md)).

One process holds an exclusive lock on `data_dir/LOCK`. A second
process on that directory is refused, and so is a second handle in the
same process. `EhGraph::open` calls `ensure_primary` before it serves
(`crates/ehgraph/src/lib.rs:188`). `role = "replica"` and
`role = "standby"` return `UNAVAILABLE`: "read replicas and standby are
not enabled" (`crates/ehgraph-api/src/dispatch.rs:1272-1278`).

`docs/wiki/Roadmap.md` assumes these graphs fit in one node's memory,
up to about 10⁶ elements, and says to scale by adding instances rather
than by splitting one namespace. That size is an assumption
(GUIDANCE), not a measurement taken for this page. Sharding is
deferred until a measured domain does not fit.

## Sources

- Format-3 snapshots and the category comparison: ehgraph [PR #51](https://github.com/noetl/ehgraph/pull/51), merged as `fbc9594` on 2026-12-21, and the ehgraph wiki page [Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture) (at `cc84b37`, sections 1 and 2; that revision of the wiki page was written before PR #51 merged and still lists it as open). The lock-free, write-free open and the digest checks are as described there; `format.rs` at `fbc9594` was not re-read, so this page does not say whether `STORE_FORMAT` 3 applies to every JSON metadata file or only to snapshot manifests, or which files carry which per-file `format` marker. The writable primary lock path was not re-verified at `fbc9594`.
- "Format-2 snapshot" follows the wiki's term for an earlier Arrow-only snapshot without `graph.csr`.
- The baseline row's 3,184.7 MiB resident is Table 1 in 15.6; the wiki gives about 3.2 GiB for the same baseline.
- Competitor idle-memory figures: the [Graph DB Evaluation Report](https://github.com/noetl/ehgraph/wiki/Graph-DB-Evaluation-Report), the outcome of [noetl/ehgraph#32](https://github.com/noetl/ehgraph/issues/32).

## Check your understanding

{{#quiz ../quizzes/ch15-02.toml}}
