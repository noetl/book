# The Model: a Labeled Property Graph with History

<span class="status status-partial">PARTIAL</span>

ehgraph stores a **labeled property graph**: nodes and directed edges,
each with one type and a map of properties, plus the history of how
that graph changed. This page is the model at git **`f200516`**
(2026-11-10), except for the two subsections below covering
`fbc9594` (PR #51 / ehgraph v3). It is PARTIAL for the same reason as the chapter: ehgraph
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

Everything above this subsection describes `f200516`, the revision
server v4.10.1 embeds. This subsection does not. It describes
standalone ehgraph `main` after
[PR #51](https://github.com/noetl/ehgraph/pull/51) ("Native read-only
mmap CSR snapshots (STORE_FORMAT 2 -> 3)") merged as **`fbc9594`** on
2026-12-21. The source is that PR and the ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
at `cc84b37`. The embedded graph does not have this format until the
server moves its pin: `f200516` is a build whose `STORE_FORMAT`
constant is 2 (files stay at format 1 on disk until compaction runs).
**ehgraph v3** on this page and in [15.6](ch15-06-operations.md) and
[15.7](ch15-07-where-next.md) is shorthand for `STORE_FORMAT` 3
snapshots (PR #51, `fbc9594`). It is not a numbered ehgraph release.

The wiki page draws the distinction this subsection follows: format-3
snapshots add `graph.csr` beside `nodes.arrow` and `edges.arrow`, while
pre-PR #51 format-2 snapshots stay readable through the Arrow rebuild
path. This chapter did not re-read `format.rs` at `fbc9594`, so it does
not say whether `STORE_FORMAT` 3 applies to every JSON metadata file or
only to snapshot manifests (for the per-file `format` marker at
`f200516`, see
[15.5](ch15-05-embedded.md#rollback-refuses-a-format-it-does-not-know)).
"Format-2 snapshot" follows the wiki's term for a pre-PR #51
Arrow-only snapshot without `graph.csr`. This chapter has not checked
which files carry which per-file `format` marker at `fbc9594`.

A format-2 snapshot holds the graph as Arrow files, so every reader
reads and parses `nodes.arrow` and `edges.arrow` and then rebuilds the
graph and its adjacency index in private heap memory. A format-3
snapshot also stores the adjacency index, already built, as
**`graph.csr`**, next to `meta.json`, `nodes.arrow` and `edges.arrow`.
A reader maps `graph.csr` into memory and can answer queries straight
away. It does not rebuild the graph from Arrow.

According to wiki section 1, the format-3 read-only open **takes no lock and
writes nothing**, and before it maps the files it verifies them against
SHA-256 digests (fs-verity compatible) or, where the filesystem
supports it, against kernel fs-verity. Separately, the
`ro-mount-check.sh` fallback case observed that manifest-listed
format-2 snapshots were also opened while a live writer committed.
Neither is a primary open of a writable `data_dir`, which takes
`data_dir/LOCK` at `f200516` ([below](#one-primary-per-topology-domain));
this chapter did not re-verify the writable primary lock path at
`fbc9594`.

```text
Format 2 snapshot (before)              Format 3 snapshot (PR #51, fbc9594)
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

The index is small next to the Arrow data. At Size M (100,009 nodes /
999,954 edges), `graph.csr` is 16.80 MB, 9.4% of the Arrow bytes
(`nodes.arrow` 19.68 MB, `edges.arrow` 158.56 MB). The measured open
times, memory, snapshot creation cost and reload swap are in
[15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3).
The rollback consequence of a new format is in
[15.5](ch15-05-embedded.md#rollback-refuses-a-format-it-does-not-know).

### How ehgraph v3 compares with other graph database categories

The ehgraph wiki page (`cc84b37`) compares format-3 snapshots with
other kinds of graph database. The product details come from the
ehgraph [Graph DB Evaluation Report](https://github.com/noetl/ehgraph/wiki/Graph-DB-Evaluation-Report),
the outcome of [noetl/ehgraph#32](https://github.com/noetl/ehgraph/issues/32)
(closed). The comparison is **qualitative**. The idle-memory figures
for other products come from that evaluation report (#32), quoted
here, not measurements taken for this book or for PR #51. The only
numbers measured specifically for the PR #51 mmap CSR work are
ehgraph's own, and they are in
[15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3).

| Architecture | Example products | Tenant isolation model | Memory while a tenant is idle | Getting a graph ready to query | Backup and restore unit | Fit for many tenants of very different sizes |
|---|---|---|---|---|---|---|
| **ehgraph v3 read-only mmap CSR snapshots** | ehgraph ([PR #51](https://github.com/noetl/ehgraph/pull/51)) | One immutable snapshot folder per tenant; a reader maps only the tenant it serves | None for the tenant's graph: the folder sits in object storage until a reader claims it | Map `graph.csr` read-only: ~0.22 s warm p50 open + first 1-hop query on Linux/amd64 at Size M | A folder of immutable files (copy + digest check) | Strong: memory is used only by active tenants, and one snapshot format serves small and large tenants |
| **Monolithic graph servers** | Neo4j (CE single instance; EE Raft cluster) | One database or instance per tenant, or labels inside a shared database | The server keeps its heap and page cache reserved (Neo4j CE: about 3.6 GiB idle at Size M; Graph DB Evaluation Report section 3.8, quoted from the wiki) | Server stays running with the store open | Database dump / backup command, then restore or import | Weak to medium: each always-on server pays its baseline memory even when its tenants are idle |
| **Multi-model graph servers** | ArcadeDB | Separate database per tenant on one server | Server process stays resident (ArcadeDB: about 86-90 MiB idle at Size M) | Server stays running | Database export / backup, then import | Medium: several databases per server, but tenants share one process and its memory |
| **RDBMS graph extensions** | PostgreSQL + Apache AGE + pgvector | Schema or database per tenant inside one cluster | The cluster stays running; graph traversals run as SQL joins or recursive queries | Cluster stays running; indexes live in tables | `pg_dump` / `pg_restore`, base backup + WAL | Medium: mature operations, but shared buffers and connections are sized for the peak, and graph hops cost joins |
| **In-memory graph modules** | Memgraph, FalkorDB | One instance or graph per tenant | Instance stays resident (Memgraph: about 0.5 GiB idle at Size M) | Load the graph into memory | Snapshot / dump files, or persistence files | Medium: fast queries, but memory is held for every loaded tenant |
| **Arrow rebuild baseline (pre-PR #51 loader)** | ehgraph before PR #51 (`arrow-rebuild` mode in 15.6 Table 1, not `v2-rebuild`) | One snapshot folder per tenant | None once released | Read Arrow and rebuild the graph in private heap: ~4.1 s open + first 1-hop query and ~3.1 GiB (3,184.7 MiB in Table 1; the wiki gives ~3.2 GiB) at Size M | A folder of immutable files | Medium: same folder model, but each open is slow and memory-heavy |

The ehgraph v3 row mixes two statuses: the snapshot format, the
~0.22 s warm p50 open + first 1-hop query, and the folder backup unit
are <span class="status status-partial">PARTIAL</span> (merged on
`main` in PR #51, `fbc9594`, not in the server pin), while the tenant
isolation, idle memory, and multi-tenant fit cells are
<span class="status status-target">TARGET</span> (depending on open
PRs #49 and #50 and the unjoined PR #47 PoC). Those TARGET cells assume
the multi-tenant setup in
[15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload):
the snapshot puller (PR #49) and the warm-pool router (PR #50) are
still open, and the tenant-container PoC they build on (PR #47) opens
LadybugDB files and is not yet joined to format-3 snapshots. The "fit"
column is the wiki page's judgement, not a benchmark.

## One primary per topology domain

Returning to the embedded `f200516` pin: you run one instance per
purpose. The README's examples are `ehgraph-noetl-cluster` (embedded
in the server) and `ehgraph-network` (standalone, for qnetmon). Each
instance is a single primary. Instances do not know about each other.
Read replicas are named in the config and refused at open ([15.7](ch15-07-where-next.md)).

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

## Check your understanding

{{#quiz ../quizzes/ch15-02.toml}}
