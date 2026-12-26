# Operations: Backup, Compaction and Budgets

<span class="status status-partial">PARTIAL</span>

ehgraph at git **`f200516`** can ship a backup to a directory or to
Google Cloud Storage, can fold shipped change-log parts into a
snapshot, and bounds the memory an instance will hold. The page is
PARTIAL: there is no release tag, compaction is off unless the config
turns it on, and the 15-minute restore target in ehgraph's operations guide
has not been measured. The embedded graph's backup loop on production
had shipped nothing on the 2026-11-22 reading
([15.1](ch15-01-three-stores.md)). The page describes `f200516`, except
for the sections on format-3 snapshots and on isolation runtimes,
which describe newer standalone ehgraph work. Sources and measurement
details for those sections are collected under
[Measurement notes and sources](#measurement-notes-and-sources).

`GET /healthz` returns `instance_id`, `domain`, `role`, and `state`
(`serving` once the process holds the lock). `GET /metrics` is
Prometheus text. Every series carries `instance_id` and `domain`.

## Backup

`backup_prefix` chooses the target (`crates/ehgraph-backup/src/lib.rs:5`):

| Prefix | Target |
|---|---|
| A filesystem path, such as `/var/backups/ehgraph/ehgraph-network` | A directory |
| `gs://<bucket>/<prefix>` | A Google Cloud Storage prefix (`lib.rs:119`) |

Any other `scheme://` is refused (`lib.rs:132-136`). S3 is not a
target at this revision.

Both targets follow one order (`ehgraph-backup/src/lib.rs:10-16`):

1. Immutable objects are put-if-absent: sealed parts, snapshots, `instance.json`, and schema files. On GCS that is an upload with `ifGenerationMatch=0` (`crates/ehgraph-backup/src/gcs.rs:7`). A retry does not rewrite an object that already landed.
2. Per namespace, the manifest is written after the parts it names, and the head after the manifest.
3. `checkpoint.json` is written last. A crash mid-ship leaves the previous checkpoint, and every object that checkpoint names exists.

ehgraph never deletes from a backup prefix. A GCS target uses
`[backup] auth = "metadata"` by default (the GKE metadata server,
Workload Identity), or `env:VAR`, or `none` for an emulator. Transient
errors (timeouts, 408, 429, 5xx) are retried 4 times
(`gcs.rs:45`, `ATTEMPTS`). A 401 or 403 is `UNAUTHORIZED` and names the
missing permissions. Inside the server, the graph uses the pod
identity the server's own GCP auth uses, or a token the host passes
through `OpenOptions::backup_token`.

A ship runs from the process that holds the lock: `backup_interval_s`
(0 means ship only when asked; DEFAULT), `POST /v1/admin/backup` with
an operator grant (`namespace = "*"`), or `EhGraph::backup_now`. The
`ehgraph backup` CLI takes the data-directory lock, so it fails while
the server or the embedding host is up. That is the single-writer rule
([15.2](ch15-02-model.md)).

Restore is offline, into an empty data directory. It format-checks
`checkpoint.json` before it writes anything. A restored instance comes
up at the backed-up version. Later writes continue from there.
Restoring one instance does not touch another instance's directory or
prefix.

**RPO** is the unshipped tail: versions still in an unsealed part, plus
anything sealed and not yet copied. Age seal bounds how long a record
can sit unsealed (DEFAULT 30 seconds,
[15.2](ch15-02-model.md)). The operations guide states the bound as
`backup_interval_s + seal_max_age_s`, and says that is 60 seconds with
the example config and that 60 seconds is the RPO target. That 60 is
GUIDANCE for the example config, not a measurement of a running
cluster. The reported series are
`ehgraph_backup_lag_versions`, `ehgraph_backup_lag_seconds`,
`ehgraph_backup_failures_total`, and
`ehgraph_backup_last_shipped_timestamp_seconds` (0 if nothing has ever
shipped).

**RTO** is the time to copy the prefix plus replay on open. The
operations guide names a target of 15 minutes for one domain at the
planning size of about 10⁶ elements, and says that target has not been
measured against a real bucket (NOT_YET_MEASURED). The same guide,
under "What the lag means", also says there is no numeric RTO in this
release and that restore time is the copy plus the rebuild. Both
sentences are in that guide. This chapter does not pick one of them.

### Folder-based immutable snapshots vs database export/import (STORE_FORMAT 3)

The backup loop above protects the change log of one primary: it ships
sealed parts and checkpoints, and a restore rebuilds the store from
them. A format-3 snapshot suggests a simpler unit of backup, because
the snapshot is already a complete, self-contained copy of the graph at
one version.

A format-3 snapshot is a folder of immutable files (`meta.json`,
`nodes.arrow`, `edges.arrow` and `graph.csr`; see
[15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3)).
Backing it up means copying the folder, and any file or object copy
tool will do, such as `rsync` or an S3 or GCS sync. Restoring it means
putting the folder back, checking its digests, and opening it
read-only. Nothing has to be parsed, loaded or re-indexed.

This is a separate model from the backup loop above, which ships sealed
parts, manifests and `checkpoint.json`, restores offline into an empty
`data_dir`, and at `f200516` refuses an `s3://` prefix. The format-3
snapshot model, with its own backup and restore, digest checks
(SHA-256 or fs-verity), atomic publication and a
`RESTORE_INCOMPLETE` marker for unfinished restores, is merged in
standalone ehgraph but not in the embedded `f200516` build
(<span class="status status-partial">PARTIAL</span>). Pulling tenant
snapshots from object storage into tenant containers is part of the
multi-tenant design, which is not built as a whole;
the snapshot puller itself is not merged
([15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload)).

Immutability decides how safe a copy is. Because the files never
change once published, a reader can verify them by digest, and a new
version can be made available by publishing its finished folder with an
atomic rename. The format-3 restore does that itself: it marks an unfinished
restore `RESTORE_INCOMPLETE` and publishes the folder by atomic
rename. A raw out-of-band `rsync`, S3 or GCS sync gives neither
guarantee by itself. The operator gets them only by staging the copy
into a temporary directory, verifying the digests, and then publishing
it with an atomic rename. Readers then open the published folder
read-only, without a lock.

```text
ehgraph format 3: snapshot folder          Typical database export / import
---------------------------------          --------------------------------

+---------------------------+              +---------------------------+
| Snapshot folder           |              | Live database             |
|   meta.json               |              +---------------------------+
|   nodes.arrow             |                           |
|   edges.arrow             |                           v
|   graph.csr               |              +---------------------------+
+---------------------------+              | Export job with threads:  |
              |                            | reads the live store,     |
              v                            | competes with queries     |
+---------------------------+              | for CPU and I/O           |
| Copy (v3 restore, or      |              +---------------------------+
| rsync / S3 / GCS sync)    |                           |
|                           |                           |
+---------------------------+                           v
              |                            +---------------------------+
              v                            | Dump file                 |
+---------------------------+              +---------------------------+
| Check SHA-256 digests     |                           |
| of every file             |                           v
+---------------------------+              +---------------------------+
              |                            | Import job with threads:  |
              v                            | parse, load, rebuild      |
+---------------------------+              | indexes and adjacency     |
| Publish with atomic       |              +---------------------------+
| rename (restore marks     |                           |
| unfinished copies with    |                           v
| RESTORE_INCOMPLETE)       |              +---------------------------+
+---------------------------+              | Queryable only after      |
              |                            | the import finishes       |
              v                            +---------------------------+
+---------------------------+
| mmap read-only:           |
| no import, no index       |
| rebuild, ready to query   |
+---------------------------+
```

| Backup / restore property | ehgraph format-3 snapshot folder | Typical database export / import |
|---|---|---|
| What is backed up | A self-contained folder of immutable files | A dump produced from the live database |
| Tools needed | Any file or object copy (`rsync`, S3 / GCS sync) | The database's own export and import tools |
| Work on restore | Copy, verify digests, rename | Parse, load, rebuild indexes |
| Integrity check | SHA-256 / fs-verity digest per file, checked on open | Depends on the tool; usually a separate checksum step |
| Failed or partial restore | The format-3 restore marks an unfinished restore `RESTORE_INCOMPLETE` and does not open it (a raw sync needs staging and an atomic rename) | Partial import may need cleanup before retry |
| Live queries during restore | Readers open the published folder read-only, with no lock | Import writes into the target database |
| Point-in-time copy | Each snapshot version is a complete, immutable point in time | Depends on dump consistency settings |

The right-hand column is a generic export and import, an architectural
contrast rather than a measurement of any named product. The measured
cost of writing a format-3 snapshot is in Table 2 below.

## Compaction, off by default

Without compaction the change log grows for the life of a namespace,
and so does replay on open. With it on, sealed parts are folded into a
full snapshot after each successful backup:

```toml
[store]
compaction = true      # DEFAULT false
compact_min_parts = 8  # DEFAULT: compact only when at least this many parts can go
```

`compaction` defaults to false (`crates/ehgraph/src/config.rs:145` and
the `Default` impl at `:207`). `compact_min_parts` defaults to 8
(`config.rs:151-153`).

A prefix of sealed parts is dropped only when every part in it is all
three of these:

- **Shipped:** at or below the backup checkpoint's `backed_up_version`. A part that was never backed up is never dropped.
- **Covered** by a full snapshot written exactly at the new floor version.
- **Outside the idempotency window**, or it records no idempotency key. Those keys are already forgotten, so the window does not change.

The order is crash-safe. The floor snapshot is made durable, then the
new manifest (with `floor_version` and the pinned `floor_snapshot`) is
written, and only then are the part files deleted. A crash before the
manifest leaves the old log in force. A crash after it leaves part
files that the next open removes rather than re-adopts. A restore from
a backup prefix keeps every part it ever received, and open treats the
pre-compaction parts as already folded.

`graph_at` and `graph.version.info` at a version **below the floor**
return `NOT_FOUND`. The floor and everything after it stay readable.
`snapshot_keep` (DEFAULT 16) never removes the floor snapshot.
A compacted manifest is format 2, which older builds refuse
([15.5](ch15-05-embedded.md)). Compaction runs under the backup's ship
lock, so it does not delete a part a ship is still copying.

The per-namespace series are `ehgraph_log_parts`, `ehgraph_log_bytes`,
`ehgraph_log_floor_version`, and `ehgraph_open_replay_seconds`.

Leave compaction off until rolling back past this release is no longer
required. Turning it on writes format 2, and a server built before the
pin cannot open that manifest.

## Memory budgets

An instance holds three kinds of memory (`crates/ehgraph/src/budgets.rs`):

| Memory | Bound | On overflow |
|---|---|---|
| Materialized graph, every namespace, always resident | `resident_graph_bytes` | A write that would grow it is refused with `MEMORY_BUDGET_EXCEEDED` before it is logged. Writes that do not grow it, and opening, are not refused for this cap |
| Sessions (Arrow batches) | `global_bytes`, `per_session_bytes` | Ended sessions are evicted first, then the open fails with `MEMORY_BUDGET_EXCEEDED`. An active session is not dropped |
| Idempotency keys | `idempotency_max_keys` | The oldest keys are forgotten ([15.2](ch15-02-model.md)) |

Standalone defaults (DEFAULT, `budgets.rs:77-82`): 256 MiB for all
sessions, 64 MiB for one session, and an unlimited graph (`0`).

Embedded defaults come from the host limit: `[budgets]
host_memory_bytes`, otherwise the container cgroup limit
(`budgets.rs:20-31`). For whatever the config leaves unset, the
resident graph gets 10% of the host, sessions get 10% together, and
one session gets a quarter of that session budget. Each derived value
is at least 16 MiB. Open **refuses** if the graph budget and the
session budget together exceed half the host
(`budgets.rs:133-144`). With no detectable limit, the fixed session
defaults apply and the graph is capped at 256 MiB
(`budgets.rs:106-110`). The server sets no `[budgets]` of its own, so
an armed embedded graph takes these derived numbers.
`graph.instance.info` reports them.
`ehgraph_budget_bytes{kind}` and `ehgraph_resident_graph_bytes` are
the series.

The operations guide summarises
`crates/ehgraph-store/tests/resident_bytes.rs` as about 1,660 bytes per
element for a `noetl-cluster`-shaped graph (about six properties,
including a two-entry map on nodes, and one property on edges) and
about 670 bytes for an element with no properties. On that summary,
10⁴ cluster-shaped elements are about 16 MiB and 10⁶ are about 1.6
GiB, and the guide says to budget about 20% more for allocator
overhead. The test itself asserts that the estimate stays within 25%
of the measured heap (`resident_bytes.rs:133-137`). Those byte figures
are the operations guide's summary, not a new measurement. The planning size of about 10⁶
elements is the roadmap's assumption (GUIDANCE), the same one
[15.2](ch15-02-model.md) cites.

Call `start_maintenance` on an embedded graph. Without it, idle
sessions never expire and the budget fills. The server does call it
([15.5](ch15-05-embedded.md)).

## Size M benchmarks: opening a format-3 snapshot (STORE_FORMAT 3) {#size-m-benchmarks-reported-by-pr-51-store_format-3}

Does mapping a prebuilt index really make a graph cheaper to open? The
format-3 benchmarks answer with one graph, **Size M**: 100,009 nodes
and 999,954 edges. They compare five ways of opening a snapshot, from
the new mapped path to the earlier Arrow loader, on a Linux/amd64 host
and a macOS/arm64 host. The numbers are MEASURED by ehgraph and were
not re-run for this book; they describe format-3 snapshots, not the
`f200516` build the server embeds. Setup, platforms and sources are
under [Measurement notes and sources](#measurement-notes-and-sources)
at the end of this page.

**How the runs were set up.** Release build, 10 samples per mode and
cache state. "Cold" on Linux means the snapshot files were dropped from
the page cache (`posix_fadvise`). macOS cannot drop the cache, so Mac
"cold" rows are effectively warm.

The five open modes, in plain words:

- `h-map`: the mapped index. `graph.csr` is mapped read-only (the new path).
- `h-heap`: `graph.csr` read into private heap memory.
- `v3-arrow-fallback`: a format-3 snapshot whose `graph.csr` is refused, rebuilt from Arrow.
- `v2-rebuild`: a legacy format-2 snapshot, rebuilt.
- `arrow-rebuild`: the earlier direct Arrow loader, used as the baseline.

### Table 1: Open latency and memory after open

MEASURED by ehgraph: 10 samples per mode and cache state on each test
host. Benchmarks produced at ehgraph commit `12bb435` (commit
dated 2026-12-21); the source does not state the run date.

| Open mode | Platform | Cache state | Open + first 1-hop query, p50 (ms) | Speedup vs Arrow baseline (x) | Resident memory VmRSS (MiB) | Private heap RssAnon (MiB) | Peak memory VmHWM (MiB) |
|---|---|---|---:|---:|---:|---:|---:|
| `h-map` | Linux/amd64 test host | warm | 222.56 | 18.3 | 61.9 | 1.3 | 170.1 |
| `h-map` | Linux/amd64 test host | cold | 258.89 | 15.9 | 60.9 | 0.3 | 170.1 |
| `h-heap` | Linux/amd64 test host | warm | 260.53 | 15.6 | 191.1 | 186.4 | 283.0 |
| `v3-arrow-fallback` | Linux/amd64 test host | warm | 1,503.72 | 2.7 | 1,334.1 | 1,329.3 | 1,418.1 |
| `v2-rebuild` | Linux/amd64 test host | warm | 1,798.88 | 2.3 | 1,536.8 | 1,531.7 | 1,755.0 |
| `arrow-rebuild` (baseline) | Linux/amd64 test host | warm | 4,074.45 | 1.0 | 3,184.7 | 3,179.7 | 3,185.3 |
| `arrow-rebuild` (baseline) | Linux/amd64 test host | cold | 4,108.70 | 1.0 | 3,184.7 | 3,179.7 | 3,185.3 |
| `h-map` | macOS/arm64 test host | warm | 863.77 | 5.5 | 63.7 | n/a | 196.0 |
| `h-heap` | macOS/arm64 test host | warm | 868.20 | 5.5 | 193.5 | n/a | 309.0 |
| `v3-arrow-fallback` | macOS/arm64 test host | warm | 2,003.38 | 2.4 | 1,375.5 | n/a | 1,488.8 |
| `v2-rebuild` | macOS/arm64 test host | warm | 2,330.78 | 2.0 | 1,565.3 | n/a | 1,869.1 |
| `arrow-rebuild` (baseline) | macOS/arm64 test host | warm | 4,765.87 | 1.0 | 2,622.4 | n/a | 3,179.3 |

macOS reports resident and peak memory only, not the private-heap
split. On the macOS/arm64 test host the digest check takes about
600 ms p50, against about 90 ms warm on the Linux/amd64 test host,
which explains most of the
open-time gap. All 5 modes returned identical answers in the
differential validation on both machines.

### Table 2: Snapshot creation cost and zero-downtime reload

MEASURED by ehgraph, from the same benchmark set as Table 1
(benchmarks produced at `12bb435`, commit dated 2026-12-21; run
date not stated). The sample counts are in the table.

| Measurement | Platform | Arrow-only or baseline value | ehgraph format-3 value | Ratio or note |
|---|---|---:|---:|---|
| Snapshot creation time, p50 (ms), 5 samples | Linux/amd64 test host | 2,048.49 | 2,883.56 | 1.41x (cost of writing `graph.csr` + digests) |
| Snapshot creation time, p50 (ms), 5 samples | macOS/arm64 test host | 3,173.64 | 4,710.93 | 1.48x |
| Reload swap A -> B, p50 (µs), `h-map`, 20 iterations | Linux/amd64 test host | n/a | 0.24 | First query on B 0.28 ms; in-flight query 0.185 ms |
| Reload swap A -> B, p50 (µs), `h-map`, 20 iterations | macOS/arm64 test host | n/a | 0.29 | First query on B 0.27 ms; in-flight query 0.174 ms |
| Reload swap A -> B, p50 (µs), `h-heap`, 20 iterations | Linux/amd64 test host | n/a | 0.30 | First query on B 0.216 ms; in-flight query 0.185 ms |
| Reload swap A -> B, p50 (µs), `h-heap`, 20 iterations | macOS/arm64 test host | n/a | 0.29 | First query on B 0.245 ms; in-flight query 0.176 ms |

The old snapshot's memory-budget reservation was released on every
reload iteration, in both modes on both machines.

### Read-only mount check

`./scripts/ro-mount-check.sh` passed on the Linux/amd64 test host
(MEASURED by ehgraph, listed with the PR #51 verification at commit
`12bb435`, commit dated 2026-12-21; run date not stated):

- **Mapped case:** 13 read-only opens of a format-3 snapshot on a read-only mount; answers equal, bundle metadata byte-identical.
- **Fallback case:** format-3 and manifest-listed format-2 snapshots opened while a live writer committed between and during the opens (deterministic handshake); files byte-identical by SHA-256, and answers identical across all open paths.
- **No writes:** `strace` recorded zero write syscalls under the bundle or data directory.
- **Not exercised:** the fs-verity case, because the test host has no fs-verity support.

## Isolation runtimes: rootless crun vs gVisor runsc (Size M) {#isolation-runtimes-reported-rootless-crun-vs-gvisor-runsc-size-m}

A mapped snapshot makes a graph cheap to open. When many tenants share
a host, the next question is what it costs to keep each tenant apart
from the others. There are three common answers, from the weakest to
the strongest boundary
([15.7](ch15-07-where-next.md#container-os-and-tenant-isolation-runtimes)):
an ordinary rootless container, which shares the host kernel; gVisor,
which puts a user-space kernel between the tenant and the host; and a
Firecracker microVM, which gives each tenant its own guest kernel
behind hardware virtualization. This section compares the first two.
The microVM results follow in the next section.

The same Size M snapshot was opened read-only under rootless `crun`
(run under rootless Podman 4.9.3) and under gVisor
`runsc`, on one Linux/amd64 host, 10 runs per runtime and cache
state. The host, image and container settings are listed under
[Measurement notes and sources](#measurement-notes-and-sources).
The tables below are MEASURED by ehgraph, 10 runs per runtime and
cache state. The source does not state the run date; the results were
added to the ehgraph wiki on 2026-12-21 (wiki commit `9076281`).

| Measurement | Cache state | Rootless `crun` p50 / p95 (ms) | gVisor `runsc` p50 / p95 (ms) |
|---|---|---:|---:|
| Empty container start (`/bin/true`) | n/a | 78 / 86 | 90 / 96 |
| Full run wall time (start + `csr_open_bench` + `ro_mount_verify` + cleanup) | warm | 641 / 700 | 726.5 / 753 |
| Full run wall time (start + `csr_open_bench` + `ro_mount_verify` + cleanup) | cold | 669 / 682 | 727.5 / 751 |
| Size M `h-map` open (see note) | warm | 222.5 / 259.4 | 233.8 / 257.2 |
| Size M `h-map` open (see note) | cold | 258.8 / 261.7 | 233.3 / 256.1 |

| Memory after Size M `h-map` open | Rootless `crun` warm | Rootless `crun` cold | gVisor `runsc` warm | gVisor `runsc` cold |
|---|---:|---:|---:|---:|
| Resident memory VmRSS | 63,224 KiB (~62 MiB) | 62,844 KiB | 200,348 KiB (~196 MiB) | 200,848 KiB |
| Private heap RssAnon | 1,292 KiB | 264 KiB | not reported (`null`) | not reported (`null`) |

**What "open" means in these rows.** The wiki labels the rows "Size M
`h-map` open" but does not say whether the time includes the first
query. For rootless `crun`, the p50 values, 222.5 ms warm and 258.8 ms
cold, are the Table 1 "open + first 1-hop query" p50 values for the
Linux/amd64 `h-map` rows (222.56 ms and 258.89 ms) cut to one
decimal, while the open-only p50 values that ehgraph PR #51 reports for
the same rows (222.31 ms and 258.62 ms) would give 222.3 and 258.6.
That suggests the rows include the first query, but the `crun` runs
are separate from the Table 1 runs (the warm p95 is 259.4 ms for
`crun`, against the 234.26 ms p95 that PR #51 reports for the same metric), so the comparison
does not settle it. The Firecracker "open" figures below are
open time alone: the Firecracker table lists the first query
separately. Where a first-query time is reported, it is small: about
0.2-0.3 ms p50 for the Linux/amd64 `h-map` rows in PR #51, and
1.357 ms warm and 0.898 ms cold p50 for Firecracker. So the runtime
comparisons change little either way, but the columns are not
certainly the same measurement.

**What the comparison shows.** gVisor adds a small latency cost: about
12 ms to an empty container start and about 11 ms to the warm Size M
mapped open, while keeping full read-only and zero-capability
isolation. Its memory cost is larger. After the open, gVisor used
about three times the resident memory of `crun` (about 196 MiB
against about 62 MiB VmRSS). The wiki attributes this to snapshot
mounts going through 9p instead of sharing the host ext4 page cache
directly. In both runtimes, the read-only check
`ro_mount_verify verify-mapped` passed in every run (10/10 in each of
the 4 runtime and cache modes, 40/40 in total, `Mapped{verity:false}`).
The kernel reported inside the container was `4.19.0-gvisor` under
gVisor and `7.0.0-44-generic` under `crun`; in both,
`CapEff=CapBnd=0` and `NoNewPrivs=1`, and writes to `/`, the
snapshot and the bundle were denied.

Firecracker, measured separately below, opened Size M warm in
245.8 ms p50, about 12 ms above gVisor, with about 60 MiB guest VmRSS
after open. Its cold opens (442.2 ms p50) and microVM boot (about
0.62-0.66 s p50 to guest init) cost more.

## Firecracker microVMs (Size M) {#firecracker-microvms-reported-size-m}

A microVM raises the isolation boundary once more: each tenant runs in
its own guest with its own kernel, separated from the host by hardware
virtualization. The price is a boot. The question for snapshot serving
is whether that stronger boundary also slows down opening the graph,
and what memory it costs on the guest and on the host.

The runs used Firecracker v1.19.0 with guest kernel `6.1.188+` on the
same Linux/amd64 host as the container runs, with 2 vCPUs and
1024 MiB of guest memory per microVM, and the Size M snapshot
`snap-45-28` (100,009 nodes / 999,954 edges). The verification rerun used 10 warm and
10 cold runs. The Firecracker figures below are MEASURED by ehgraph
on 2026-12-21.
The root drive and the snapshot drive were attached read-only and
mounted read-only ext4 inside the guest. After the write-denial
checks, the guest mounted a writable tmpfs on `/tmp`, so the
verification tool could create its temporary directory, matching the
`--tmpfs /tmp` used in the container tests. The root and snapshot
drives stayed read-only. For comparison, 10 bare boots from an earlier
cycle the same evening booted the guest without loading the snapshot.

**The graph opened correctly and stayed read-only.**
`ro_mount_verify verify-mapped` passed 10/10 warm and 10/10 cold.
Each run reported `csr_equals_arrow_rebuild: true` and
`queries_compared: 6`, with open kind `Mapped{verity:false}`;
fs-verity was not exercised. Writes to `/` were denied 10/10 warm and
10/10 cold, and writes to the snapshot drive were denied 10/10 warm and
10/10 cold. All 20 guests completed. (An earlier cycle without a
writable `/tmp` could not finish the verification step, 0/20, because
the check could not create its temporary directory on the read-only
root. The snapshot still opened and the writes were still denied in all
20 of those runs, so that was a limitation of the test setup, not a
failed verification.)

| Measurement (p50 / p95, ms) | Bare boot | Firecracker warm | Firecracker cold |
|---|---:|---:|---:|
| Boot to guest init (host time) | 662.8 / 666.4 | 648.0 / 658.5 | 619.4 / 650.4 |
| Full run wall time (host start to `FCGUEST_DONE`; includes boot and guest work, not shutdown) | 663.9 / 667.8 | 1,693.3 / 1,744.2 | 1,661.4 / 1,727.9 |
| Size M `h-map` open | — (snapshot not loaded) | 245.8 / 258.5 | 442.2 / 487.0 |
| First query (`one_hop`) | — | 1.357 / 1.867 | 0.898 / 1.587 |

Full run wall time is measured from host start until the guest prints
`FCGUEST_DONE`, so it includes microVM boot and the guest's work; the
host then stops the Firecracker process. It does not include shutdown,
and it is not the snapshot open time.

| Memory | Bare boot | Firecracker warm | Firecracker cold |
|---|---:|---:|---:|
| Guest VmRSS after Size M `h-map` open, p50 | — | 61,564 KiB (~60 MiB) | 59,516 KiB |
| Guest RssAnon after Size M `h-map` open, p50 | — | 1,288 KiB | 260 KiB |
| Host Firecracker process peak RSS, p50 / p95 | 65,446 / 66,169 KiB | 354,190 / 357,662 KiB | 353,682 / 357,635 KiB |

Guest memory and host process memory are different measurements.
Guest VmRSS after open (about 58-60 MiB, measured inside the guest) is
the guest's own resident memory. Host Firecracker process peak RSS
(about 354,000 KiB, roughly 346 MiB, for runs that loaded the
snapshot) is the whole microVM process on the host, which includes
the guest's memory allocation (1024 MiB configured guest memory, of
which resident pages are counted on the host). The two are not
additive, and the host figure is not guest memory.

**Comparison with the container results above** (Size M `h-map` open, ms; see the note on what "open" means under the isolation-runtime tables)

| Runtime | Warm open p50 / p95 (ms) | Cold open p50 / p95 (ms) | Memory after warm open |
|---|---:|---:|---|
| Rootless `crun` | 222.5 / 259.4 | 258.8 / 261.7 | 63,224 KiB guest/container VmRSS |
| gVisor `runsc` | 233.8 / 257.2 | 233.3 / 256.1 | 200,348 KiB guest/container VmRSS |
| Firecracker microVM | 245.8 / 258.5 | 442.2 / 487.0 | 61,564 KiB guest VmRSS |

**Reading the results.** Warm, the stronger boundary costs little at
open time: the mapped Size M open inside a microVM took 245.8 ms p50,
about 23 ms above rootless `crun` (222.5 ms) and about 12 ms above
gVisor (233.8 ms). Cold, it costs more: 442.2 ms p50, against 258.8 ms
for `crun` and 233.3 ms for gVisor. The 10 cold Firecracker opens fell
into two groups, roughly 409-433 ms and 451-490 ms, so the median lies
between the groups. Guest memory after the open was about 60 MiB
VmRSS, close to `crun` (about 62 MiB) and well below gVisor (about
196 MiB). The cost that a container does not have is the boot: reaching
guest init took about 0.62-0.66 s p50 in this setup. A microVM design
that starts a guest per request would pay that boot every time, which is
why the design in
[15.7](ch15-07-where-next.md#container-os-and-tenant-isolation-runtimes)
pairs microVMs with a warm pool.

## Measurement notes and sources

The notes below give the sources for each section of this page. The
format-3 and isolation-runtime measurements on this page are
ehgraph's own, reported in its design notes (its wiki) and pull
requests, and were not re-run for this book.

- **Backup, compaction and budgets at `f200516`.** The health and
  metrics labels, the backup order, the compaction conditions, the RPO
  and RTO statements, and the per-element memory summary of
  `resident_bytes.rs` come from ehgraph `docs/wiki/Operations.md` at
  `f200516`, checked against the code paths cited inline. This chapter
  did not re-run `resident_bytes.rs`. The server's
  backup token path, the derived embedded budgets, and the need to call
  `start_maintenance` come from `docs/wiki/Embedding.md` at the same
  revision.
- **Two ehgraph wiki pages still describe an older backup.**
  `docs/wiki/Architecture.md` says the backup directory "is a filesystem
  prefix. It stands in for an object store until an S3-compatible client
  is chosen." `docs/wiki/Roadmap.md`, under "Not in this release", still
  lists "An S3 or GCS client" and "Compaction of log segments covered by
  a retained snapshot." At `f200516` the code has a GCS client
  (`gcs.rs`, and `open_target` on a `gs://` prefix) and has compaction,
  off by default. `docs/wiki/Operations.md` matches the code. The book
  follows the code.
- **Format-3 snapshots and Size M benchmarks.** MEASURED by ehgraph; the source does not state the run date. ehgraph [PR #51](https://github.com/noetl/ehgraph/pull/51) (benchmarks produced at commit `12bb435`, commit dated 2026-12-21; one further commit, `bd43150`, preceded the merge as `fbc9594` on 2026-12-21) and section 5 of the ehgraph wiki page [Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture) (at `cc84b37`). The folder backup and restore model (digest checks, atomic rename, `RESTORE_INCOMPLETE`) is cited from wiki sections 4 and 6; the code at `fbc9594` was not re-read for this chapter.
- **Isolation runtimes (`crun` and gVisor).** MEASURED by ehgraph; the source does not state the run date, and the results were added to the wiki on 2026-12-21. Section 6 of the same wiki page, at `9076281`. Linux/amd64 test host: Linux Mint 22.3, kernel `7.0.0-44-generic` x86_64, AMD Ryzen 9 9955HX, rootless Podman 4.9.3. Image `ubuntu:26.04` (needed for `GLIBC_2.39`). Container flags: `--network=none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges`, snapshot mounts `:ro`. Rootless gVisor ran with `--runtime-flag=ignore-cgroups`. gVisor `runsc` release-20261221.0.
- **Firecracker.** MEASURED by ehgraph. Section 6 of the same wiki page, at `832f7a0`, which reports the measured Firecracker results. The verification rerun was on 2026-12-21, 9:59-10:00 PM PT.
- **Benchmark binaries.** The wiki does not say which ehgraph commit the binaries for the isolation-runtime and Firecracker benchmarks were built from.
- **Test gate for the format-3 work, Linux/amd64 test host.** `cargo test --workspace` 447 passed, 0 failed; `ehgraph-backup` with `test-hooks` 75 passed, 0 failed; zero warnings.
- **Further reading.** [PR #50: warm-pool tenant router](https://github.com/noetl/ehgraph/pull/50) (warm pool, tenant-scoped claims, idle reaper, reload proxying) and [PR #49: S3/object-store snapshot puller](https://github.com/noetl/ehgraph/pull/49) (pulls immutable tenant snapshots with SHA-256 verification) (both open, owner review, as of 2026-12-21); [PR #47: dedicated tenant container PoC](https://github.com/noetl/ehgraph/pull/47) (merged); [#43: Bolt OOM kill during single Cypher writes at size M](https://github.com/noetl/ehgraph/issues/43) and its fixes [PR #44](https://github.com/noetl/ehgraph/pull/44), [PR #45](https://github.com/noetl/ehgraph/pull/45), [PR #46](https://github.com/noetl/ehgraph/pull/46); [#32: Graph database evaluation](https://github.com/noetl/ehgraph/issues/32).

## Check your understanding

{{#quiz ../quizzes/ch15-06.toml}}
