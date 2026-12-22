# Operations: Backup, Compaction and Budgets

<span class="status status-partial">PARTIAL</span>

ehgraph at git **`f200516`** can ship a backup to a directory or to
Google Cloud Storage, can fold shipped change-log parts into a
snapshot, and bounds the memory an instance will hold. The page is
PARTIAL: there is no release tag, compaction is off unless the config
turns it on, and the 15-minute restore target in the operations page
has not been measured. The embedded graph's backup loop on production
had shipped nothing on the 2026-11-22 reading
([15.1](ch15-01-three-stores.md)). The page describes `f200516` except
for the subsections explicitly marked as `fbc9594` (PR #51),
and the isolation-runtime sections, which report wiki `9076281`
and `832f7a0` section 6 (the wiki does not say which ehgraph commit those
benchmark binaries were built from).

`GET /healthz` returns `instance_id`, `domain`, `role`, and `state`
(`serving` once the process holds the lock). `GET /metrics` is
Prometheus text. Every series carries `instance_id` and `domain`
(`docs/wiki/Operations.md`).

## Backup

`backup_prefix` chooses the target (`crates/ehgraph-backup/src/lib.rs:5`):

| Prefix | Target |
|---|---|
| A filesystem path, such as `/var/backups/ehgraph/ehgraph-network` | A directory |
| `gs://<bucket>/<prefix>` | A Google Cloud Storage prefix (`lib.rs:119`) |

Any other `scheme://` is refused (`lib.rs:132-136`). S3 is not a
target at this revision.

Both targets follow one order (`docs/wiki/Operations.md`, and
`ehgraph-backup/src/lib.rs:10-16`):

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
through `OpenOptions::backup_token` (`docs/wiki/Embedding.md`).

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
[15.2](ch15-02-model.md)). The operations page states the bound as
`backup_interval_s + seal_max_age_s`, and says that is 60 seconds with
the example config and that 60 seconds is the RPO target. That 60 is
GUIDANCE for the example config, not a measurement of a running
cluster. The reported series are
`ehgraph_backup_lag_versions`, `ehgraph_backup_lag_seconds`,
`ehgraph_backup_failures_total`, and
`ehgraph_backup_last_shipped_timestamp_seconds` (0 if nothing has ever
shipped).

**RTO** is the time to copy the prefix plus replay on open.
`docs/wiki/Operations.md` names a target of 15 minutes for one domain
at the planning size of about 10⁶ elements, and says that target has
not been measured against a real bucket (NOT_YET_MEASURED). The same
page, under "What the lag means", also says there is no numeric RTO in
this release and that restore time is the copy plus the rebuild. Both
sentences are in that file. This chapter does not pick one of them.

```admonish note title="Roadmap.md and Architecture.md still describe an older backup"
`docs/wiki/Architecture.md` says the backup directory "is a filesystem
prefix. It stands in for an object store until an S3-compatible client
is chosen." `docs/wiki/Roadmap.md`, under "Not in this release", still
lists "An S3 or GCS client" and "Compaction of log segments covered by
a retained snapshot." At `f200516` the code has a GCS client
(`gcs.rs`, and `open_target` on a `gs://` prefix) and has compaction,
off by default (below). `docs/wiki/Operations.md` matches the code.
The book follows the code.
```

### Folder-based immutable snapshots vs database export/import (STORE_FORMAT 3)

Everything above describes the backup loop at `f200516`, the revision
server v4.10.1 embeds. At `f200516`, `open_target` refuses an `s3://`
prefix. This subsection describes the format-3 snapshot folder that
[PR #51](https://github.com/noetl/ehgraph/pull/51) brought to
standalone ehgraph `main` (merged as `fbc9594`, 2026-12-21), as the
ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
(`cc84b37`, section 4) compares it with a database export and import.
"ehgraph v3" here means `STORE_FORMAT` 3 snapshots from PR #51, not a
release tag.

A format-3 snapshot is a self-contained folder of immutable files
(`meta.json`, `nodes.arrow`, `edges.arrow` and `graph.csr`, see
[15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3)),
so backing it up means copying the folder, and operators can copy
finished folders with `rsync` or an S3 / GCS sync. This is a separate
model from the `f200516` `ehgraph-backup` path above (sealed parts,
manifests, `checkpoint.json`, offline restore into an empty
`data_dir`, `s3://` refused by `open_target`). According to wiki
sections 4 and 6, PR #51 adds v3 backup/restore, SHA-256 / fs-verity
digest checks, atomic rename, and the `RESTORE_INCOMPLETE` marker for
unfinished restores. The code at `fbc9594` was not re-read for this
chapter. This is PARTIAL: merged on standalone `main`, and not in the
embedded `f200516` pin. The
S3 snapshot puller for tenant containers is
[PR #49](https://github.com/noetl/ehgraph/pull/49), which is still open
([15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload)).

The two ways of copying give different restore guarantees.
PR #51's v3 restore (per wiki sections 4 and 6; code at `fbc9594` not
re-read) writes the `RESTORE_INCOMPLETE` marker on an unfinished
restore and publishes the folder by atomic rename. A
raw out-of-band `rsync`, S3 or GCS sync gives neither guarantee by
itself: the operator gets them only by staging the copy into a
temporary directory, verifying the digests, and then publishing it
with an atomic rename. Readers then open the published folder
read-only, without a lock.

```text
ehgraph v3: folder-based snapshot          Typical database export / import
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

| Backup / restore property | ehgraph v3 snapshot folder | Typical database export / import |
|---|---|---|
| What is backed up | A self-contained folder of immutable files | A dump produced from the live database |
| Tools needed | Any file or object copy (`rsync`, S3 / GCS sync) | The database's own export and import tools |
| Work on restore | Copy, verify digests, rename | Parse, load, rebuild indexes |
| Integrity check | SHA-256 / fs-verity digest per file, checked on open | Depends on the tool; usually a separate checksum step |
| Failed or partial restore | PR #51's v3 restore (per wiki sections 4 and 6; code at `fbc9594` not re-read) marks an unfinished restore `RESTORE_INCOMPLETE` and does not open it (a raw sync needs staging and an atomic rename) | Partial import may need cleanup before retry |
| Live queries during restore | Readers open the published folder read-only, with no lock | Import writes into the target database |
| Point-in-time copy | Each snapshot version is a complete, immutable point in time | Depends on dump consistency settings |

The right-hand column is a generic export and import, as the wiki page
describes it. It is not a measurement of any named product. The
measured cost of writing a format-3 snapshot is in Table 2 below.

## Compaction, off by default

Returning to `f200516` operations: without compaction the change log grows for the life of a namespace,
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
three of these (`docs/wiki/Operations.md`):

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
an armed embedded graph takes these derived numbers
(`docs/wiki/Embedding.md`). `graph.instance.info` reports them.
`ehgraph_budget_bytes{kind}` and `ehgraph_resident_graph_bytes` are
the series.

`docs/wiki/Operations.md` summarises
`crates/ehgraph-store/tests/resident_bytes.rs` as about 1,660 bytes per
element for a `noetl-cluster`-shaped graph (about six properties,
including a two-entry map on nodes, and one property on edges) and
about 670 bytes for an element with no properties. On that summary,
10⁴ cluster-shaped elements are about 16 MiB and 10⁶ are about 1.6
GiB, and the page says to budget about 20% more for allocator
overhead. The test itself asserts that the estimate stays within 25%
of the measured heap (`resident_bytes.rs:133-137`). This chapter did
not re-run the test, so those byte figures are the operations page's
summary, not a new measurement. The planning size of about 10⁶
elements is the roadmap's assumption (GUIDANCE), the same one
[15.2](ch15-02-model.md) cites.

Call `start_maintenance` on an embedded graph. Without it, idle
sessions never expire and the budget fills
(`docs/wiki/Embedding.md`). The server does call it
([15.5](ch15-05-embedded.md)).

## Size M benchmarks reported by PR #51 (STORE_FORMAT 3)

These numbers were reported from PR #51 commit `12bb435` (one further
commit, `bd43150`, preceded the merge to `main` as `fbc9594`). They
are for format-3 snapshots, not for the `f200516` pin the server
embeds. They are the numbers
[PR #51](https://github.com/noetl/ehgraph/pull/51) reports, copied from
section 5 of the ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
at `cc84b37`. This book did not re-run them.

**Methodology.** Size M is 100,009 nodes / 999,954 edges. Release
build, 10 samples per mode and cache state. "Cold" on Linux means the
snapshot files were dropped from the page cache (`posix_fadvise`).
macOS cannot drop the cache, so Mac "cold" rows are effectively warm.

**Open modes:**

- `h-map`: read-only mapped `graph.csr` (the new path)
- `h-heap`: `graph.csr` read into private heap memory
- `v3-arrow-fallback`: format-3 snapshot whose `graph.csr` is refused, rebuilt from Arrow
- `v2-rebuild`: legacy format-2 snapshot, rebuilt
- `arrow-rebuild`: the pre-PR #51 direct Arrow loader (baseline)

### Table 1: Open latency and memory after open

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

| Measurement | Platform | Arrow-only or baseline value | ehgraph v3 value | Ratio or note |
|---|---|---:|---:|---|
| Snapshot creation time, p50 (ms), 5 samples | Linux/amd64 test host | 2,048.49 | 2,883.56 | 1.41x (cost of writing `graph.csr` + digests) |
| Snapshot creation time, p50 (ms), 5 samples | macOS/arm64 test host | 3,173.64 | 4,710.93 | 1.48x |
| Reload swap A -> B, p50 (µs), `h-map`, 20 iterations | Linux/amd64 test host | n/a | 0.24 | First query on B 0.28 ms; in-flight query 0.185 ms |
| Reload swap A -> B, p50 (µs), `h-map`, 20 iterations | macOS/arm64 test host | n/a | 0.29 | First query on B 0.27 ms; in-flight query 0.174 ms |
| Reload swap A -> B, p50 (µs), `h-heap`, 20 iterations | Linux/amd64 test host | n/a | 0.30 | First query on B 0.216 ms; in-flight query 0.185 ms |
| Reload swap A -> B, p50 (µs), `h-heap`, 20 iterations | macOS/arm64 test host | n/a | 0.29 | First query on B 0.245 ms; in-flight query 0.176 ms |

The old snapshot's memory-budget reservation was released on every
reload iteration, in both modes on both machines.

### Read-only mount check and test gate

`./scripts/ro-mount-check.sh` passed on the Linux/amd64 test host:

- **Mapped case:** 13 read-only opens of a format-3 snapshot on a read-only mount; answers equal, bundle metadata byte-identical.
- **Fallback case:** format-3 and manifest-listed format-2 snapshots opened while a live writer committed between and during the opens (deterministic handshake); files byte-identical by SHA-256, and answers identical across all open paths.
- **No writes:** `strace` recorded zero write syscalls under the bundle or data directory.
- **Not exercised:** the fs-verity case, because the test host has no fs-verity support.

Test gate on the Linux/amd64 test host: `cargo test --workspace` 447
passed, 0 failed; `ehgraph-backup` with `test-hooks` 75 passed, 0
failed; zero warnings.

## Isolation runtimes reported: rootless crun vs gVisor runsc (Size M)

These numbers are copied from section 6 of the ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
at `9076281` (the Firecracker results below come from `832f7a0`). This book did not re-run them. They compare two of the
isolation tiers described in
[15.7](ch15-07-where-next.md#container-os-and-tenant-isolation-runtimes).
Firecracker is measured separately in
[Firecracker microVMs reported (Size M)](#firecracker-microvms-reported-size-m)
below.

**Setup, as the wiki reports it.** Linux/amd64 test host: Linux Mint
22.3, kernel `7.0.0-44-generic` x86_64, AMD Ryzen 9 9955HX, rootless
Podman 4.9.3. Image: `ubuntu:26.04` (needed for `GLIBC_2.39`).
Container flags:
`--network=none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges`,
snapshot mounts `:ro`. Rootless gVisor ran with
`--runtime-flag=ignore-cgroups`. 10 runs per runtime per cache state.
Size M snapshot: 100,009 nodes / 999,954 edges.

| Measurement | Cache state | Rootless `crun` p50 / p95 (ms) | gVisor `runsc` p50 / p95 (ms) |
|---|---|---:|---:|
| Empty container start (`/bin/true`) | n/a | 78 / 86 | 90 / 96 |
| Full run wall time (start + `csr_open_bench` + `ro_mount_verify` + cleanup) | warm | 641 / 700 | 726.5 / 753 |
| Full run wall time (start + `csr_open_bench` + `ro_mount_verify` + cleanup) | cold | 669 / 682 | 727.5 / 751 |
| Size M `h-map` open | warm | 222.5 / 259.4 | 233.8 / 257.2 |
| Size M `h-map` open | cold | 258.8 / 261.7 | 233.3 / 256.1 |

| Memory after Size M `h-map` open | Rootless `crun` warm | Rootless `crun` cold | gVisor `runsc` warm | gVisor `runsc` cold |
|---|---:|---:|---:|---:|
| Resident memory VmRSS | 63,224 KiB (~62 MiB) | 62,844 KiB | 200,348 KiB (~196 MiB) | 200,848 KiB |
| Private heap RssAnon | 1,292 KiB | 264 KiB | not reported (`null`) | not reported (`null`) |

**Read-only and isolation check.** `ro_mount_verify verify-mapped`
passed 10/10 in each of the 4 runtime/cache modes (40/40 total), with
`Mapped{verity:false}`. The kernel reported inside the container was
`4.19.0-gvisor` under gVisor and `7.0.0-44-generic` under `crun`. In
both runtimes `CapEff=CapBnd=0` and `NoNewPrivs=1`, and writes to
`/`, the snapshot and the bundle were all denied.

**The wiki's takeaways:**

- **Small latency cost.** gVisor adds ~12 ms to an empty container start and ~11 ms to the warm Size M `h-map` open, while keeping full read-only and zero-capability isolation.
- **Memory cost.** gVisor used ~3x more resident memory after open (~196 MiB vs ~62 MiB VmRSS), because snapshot mounts go through 9p instead of sharing the host ext4 page cache directly.
- **Firecracker** microVMs (measured separately below) opened Size M warm in 245.8 ms p50, about 12 ms above gVisor, with about 60 MiB guest VmRSS after open; cold opens (442.2 ms p50) and microVM boot (about 0.62-0.66 s p50 to guest init) cost more.



## Firecracker microVMs reported (Size M)

These numbers are copied from section 6 of the ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
at `832f7a0`, which adds the measured Firecracker results beside the
`crun` and gVisor comparison above. This book did not re-run them. They
cover the third isolation tier described in
[15.7](ch15-07-where-next.md#container-os-and-tenant-isolation-runtimes).

**Setup, as the wiki reports it.** The same Linux/amd64 test host as
the gVisor vs `crun` runs. Firecracker v1.19.0, guest kernel
`6.1.188+`. Each microVM: 2 vCPUs, 1024 MiB guest memory. Size M
snapshot `snap-45-28`: 100,009 nodes / 999,954 edges. Verification
rerun on 2026-12-21, 9:59-10:00 PM PT: 10 warm and 10 cold runs. The
root drive and the snapshot drive were both attached read-only and
mounted read-only ext4 inside the guest. After the write-denial
checks, the guest mounted a writable tmpfs on `/tmp` so that
`ro_mount_verify` could create its temporary directory, matching the
earlier `crun` and gVisor tests, which used `--tmpfs /tmp`. The root
and snapshot drives stayed read-only. Bare boots: 10 bare boots from
the earlier cycle on the same evening, which booted the guest to
`FCGUEST_DONE` without loading the snapshot.

**Read-only and isolation check:**

- `ro_mount_verify verify-mapped`: PASS 10/10 warm and 10/10 cold. Each run reported `csr_equals_arrow_rebuild: true`, `queries_compared: 6`, and open_kind `Mapped{verity:false}`. fs-verity was not verified.
- Writes to `/` denied 10/10 warm and 10/10 cold; writes to the snapshot drive denied 10/10 warm and 10/10 cold. The tmpfs on `/tmp` was mounted writable in all 20 runs, and all 20 guests completed.
- An earlier cycle of 20 warm and cold runs without a writable `/tmp` could not finish `verify-mapped` (0/20) only because the check could not create its temporary directory on the read-only root ("create a temp dir: Read-only file system"). That was a test-setup limitation, not a snapshot verification failure: the snapshot still opened (`csr_rc=0`) and writes to `/` and to the snapshot drive were denied in all 20 runs. The rerun with tmpfs above is the verification result.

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

**Comparison with the container results above** (Size M `h-map` open, ms)

| Runtime | Warm open p50 / p95 | Cold open p50 / p95 | Memory after warm open |
|---|---:|---:|---|
| Rootless `crun` | 222.5 / 259.4 | 258.8 / 261.7 | 63,224 KiB guest/container VmRSS |
| gVisor `runsc` | 233.8 / 257.2 | 233.3 / 256.1 | 200,348 KiB guest/container VmRSS |
| Firecracker microVM | 245.8 / 258.5 | 442.2 / 487.0 | 61,564 KiB guest VmRSS |

**The wiki's takeaways:**

- Warm Size M `h-map` open inside a Firecracker microVM was 245.8 ms p50, about 23 ms above rootless `crun` (222.5 ms) and about 12 ms above gVisor (233.8 ms).
- Cold Size M `h-map` open was 442.2 ms p50, higher than `crun` cold (258.8 ms) and gVisor cold (233.3 ms). The 10 cold Firecracker opens fell into two groups, roughly 409-433 ms and 451-490 ms, so the median lies between the groups.
- Guest memory after open was about 60 MiB VmRSS, close to `crun` (~62 MiB) and well below gVisor (~196 MiB).
- Boot to guest init took about 0.62-0.66 s p50 in this setup.

### References

States as of 2026-12-21. The wiki page `cc84b37` was written just
before PR #51 merged and still lists it as open; this table gives the
merged state.

| Reference | What it covers | State (2026-12-21) |
|---|---|---|
| [PR #51: Native read-only mmap CSR snapshots (STORE_FORMAT 2 -> 3)](https://github.com/noetl/ehgraph/pull/51) | `graph.csr`, lock-free read-only mmap open, v2 compatibility, v3 backup/restore, benchmark harness and numbers (commit `12bb435`), read-only mount gate | Merged as `fbc9594` |
| [PR #50: warm-pool tenant router](https://github.com/noetl/ehgraph/pull/50) | Warm pool of tenant containers, tenant-scoped claims, idle reaper, reload proxying | Open, owner review |
| [PR #49: S3/object-store snapshot puller](https://github.com/noetl/ehgraph/pull/49) | Pulls immutable tenant snapshots from S3-compatible storage with SHA-256 verification | Open, owner review |
| [PR #47: dedicated tenant container PoC](https://github.com/noetl/ehgraph/pull/47) | Stateless tenant container (LadybugDB + DuckDB + Polars) that the router and puller build on | Merged |
| [PR #44](https://github.com/noetl/ehgraph/pull/44), [PR #45](https://github.com/noetl/ehgraph/pull/45), [PR #46](https://github.com/noetl/ehgraph/pull/46) | #43 fixes: fewer whole-graph copies per Cypher write, view-size estimate and pre-build gate, `graph.snapshot.info` reads counters | Merged |
| [#43: Bolt OOM kill during single Cypher writes at size M](https://github.com/noetl/ehgraph/issues/43) | Memory growth of the cached head view on the write path | Closed |
| [#32: Graph database evaluation](https://github.com/noetl/ehgraph/issues/32) | Evaluation of graph databases against ehgraph; source of the category comparison in [15.2](ch15-02-model.md#how-ehgraph-v3-compares-with-other-graph-database-categories) | Closed |
| [Wiki: Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture) | The comparison, the multi-tenant design, the backup model, these numbers, and container OS and isolation runtimes (section 6), including the measured Firecracker results | Wiki, `cc84b37`; section 6 at `9076281` and `832f7a0` |

## Check your understanding

{{#quiz ../quizzes/ch15-06.toml}}
