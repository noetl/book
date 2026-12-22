# Where It Is Heading: a Read Model for Runtime Topology

<span class="status status-target">TARGET</span>

Today ehgraph is a single primary. The server can embed the
`noetl-cluster` graph and can project the instance registry into it,
behind switches that are off by default, and on the 2026-11-22 reading
that projection was idle ([15.1](ch15-01-three-stores.md),
[15.5](ch15-05-embedded.md)). Nothing in the server reads the graph.
The designs below would keep that arrangement and point more topology
questions at it. They are drafts. None of the TARGET pieces is built.
The page is TARGET. The multi-tenant setup near the end is about
standalone ehgraph, not the server. It combines three pieces
(#51, #49, #50) on top of the merged #47 tenant-container PoC. One of
the three (#51) and the #47 PoC have merged; #49 and #50 are open, and
the setup as a whole has not been built.

A **read model** here means a picture projected from somewhere else.
The registry, the event log, or another store remains the record. The
graph can lag, and it can disagree with the record. Queries against it
answer "what is connected to what?" for operators and agents. They do
not decide a write.

## Runtime topology for the interstate bus

`docs/rfc/interstate-runtime-bus.md` (ai-meta RFC #586) is a draft for
review dated 2026-11-16. Its own status line says nothing in the TARGET
sections is built: no code, no manifest, and no production change. It
was written against server `ebd3f30d` (v3.165.0), which is later than
the v3.161.2 this chapter's code facts use.

The draft's job for ehgraph is the read model of "what is connected to
what" (§5.1). The interstate layer would not read the graph to decide
where to send work. It would read the instance registry. The graph
would be fed from the registry and from events, and the draft calls it
"never authoritative". §8.3 would add `handed_to` and `replied_to`
edges from the new interstate events, described as an extension of the
`delegated_to` edge the server's projection already knows how to write
(`src/instances/graph.rs:17` at v4.10.1). Those new edge types are
TARGET. The events they would be drawn from are TARGET too.

```admonish note title="RFC #586 says the instance graph is written on prod"
§0 says "ehgraph has the instance graph, written on prod (DEPLOYED)".
§5.1 labels the `noetl-cluster` writer "DEPLOYED". The dated reading of
2026-11-22, recorded in [15.1](ch15-01-three-stores.md), is the
opposite of a write in that window:
`noetl_instance_total{outcome="graph_written"}` was 0 since the server
pod started on 2026-11-19, and the backup loop had shipped nothing.
The projection code exists, and the writer can be switched on, and
that counter over those three days read 0. One of the RFC sentence and
the reading needs to be updated, or a later write needs to be observed.
This page does not treat "written on prod" as a fact.
```

## Cell topology

`docs/rfc/firecracker-cells-worker-pool.md` is a draft for review dated
2026-11-16. Its status line says nothing is built. A cell, in that
draft, is an isolation boundary, a runtime profile, a resource
envelope, a mailbox, and an identity (§5.3). Hosts and their profile
sets would be discovered through the existing D8 dataset. Individual
cells would not be registered cluster-wide. The host would be the
authority.

The draft says ehgraph can render cell topology — host, then cells,
then profile and principal — for operators and agents, as a read model
fed from D8 and from events. It says the graph is not authoritative: it
is a single-primary MVP, and a view that disagrees with the hosts is a
representation, not the record. That rendering is TARGET. No cell
exists to render.

## Peer catalog nodes

`docs/rfc/distributed-playbook-catalog.md` describes a catalog that, in
its "as built" section of 2026-11-10, has three phases merged (server
v3.157.0 through v3.160.0) with the flags off in production. The
ehgraph pieces of that RFC are still listed as TARGET:

- §9: peer catalog nodes in ehgraph (`origin=catalog`, `held_by` edges), so a topology query could answer where a playbook lives.
- §11, requirement 1, the TARGET column: `ehgraph held_by` nodes, beside push completion and cross-instance cancel.
- §12.5: a delegated call leaves no ehgraph edge. An edge from A's call to B's execution is TARGET.

The catalog's own discovery path is the instance registry and the
bloom advert, which is a different mechanism and is covered with the
catalog chapters. ehgraph is not on that path at `f200516`.

## Multi-tenant cloud setup: mixed tenant sizes, warm pool, atomic reload

The ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
(`cc84b37`, section 3) draws a cloud setup for many tenants whose
graphs differ a lot in size. It combines three pieces of work
(#51, #49, #50) on top of the merged #47 tenant-container PoC. Of the
three, only #51 has merged; #49 and #50 are open. The diagram is the
target design.

```admonish partial title="Which pieces have landed (checked 2026-12-21)"
- **Merged:** [PR #51](https://github.com/noetl/ehgraph/pull/51), `STORE_FORMAT` 3 read-only mmap CSR snapshots, as `fbc9594` on ehgraph `main` ([15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3)). The embedded server pin described in this chapter is `f200516` (server v4.10.1), a build whose `STORE_FORMAT` constant is 2 (files stay at format 1 on disk until compaction runs).
- **Merged:** [PR #47](https://github.com/noetl/ehgraph/pull/47), the dedicated tenant container PoC (LadybugDB + DuckDB + Polars).
- **Open, owner review:** [PR #49](https://github.com/noetl/ehgraph/pull/49), the S3/object-store snapshot puller.
- **Open, owner review:** [PR #50](https://github.com/noetl/ehgraph/pull/50), the warm-pool tenant router.

The tenant-container PoC currently opens LadybugDB `graph.lbdb` files,
not ehgraph `graph.csr`. Nothing yet joins the container, the puller
and the router to format-3 snapshots, so the setup below is TARGET as
a whole.
```

Each tenant keeps its data in its own immutable snapshot folder, one
folder per version. Tenant S has about 5,000 nodes, tenant M has
100,009 nodes / 999,954 edges, and a large tenant could be much
bigger. Each active tenant's sessions run in the container that
claimed that tenant. An idle tenant needs no running process.

```text
 Tenant M sessions             Tenant S sessions
 (Cypher, only tenant M data)  (Cypher, only tenant S data)
          |                             |
          v                             v
 +--------------------------------------------------------+
 | Warm-pool router (PR #50): tenant-scoped claim token   |
 +--------------------------------------------------------+
          |                             |
          | claim tenant M              | claim tenant S
          v                             v
 Warm pool of stateless reader containers
 +--------------------+        +--------------------+        +-----------------+
 | Container 1        |        | Container 2        |        | Container 3     |
 | claimed by M       |        | claimed by S       |        | warm, unclaimed |
 | mmap tenant M      |        | mmap tenant S      |        |                 |
 | graph.csr          |        | graph.csr          |        |                 |
 | read-only (PR #51) |        | read-only (PR #51) |        |                 |
 +--------------------+        +--------------------+        +-----------------+
          ^                             ^
          :                             :
          : pull + SHA-256 verify       : pull + SHA-256 verify
          : (PR #49)                    : (PR #49)
          :                             :
 +--------------------+        +--------------------+        +-----------------+
 | Tenant M folder    |        | Tenant S folder    |        | Tenant L folder |
 | 100,009 nodes      |        | ~5K nodes          |        | large graph     |
 | 999,954 edges      |        | v1, v2             |        | v1, v2          |
 | v1, v2             |        |                    |        |                 |
 +--------------------+        +--------------------+        +-----------------+
 Object storage (S3 / GCS): immutable snapshot folders, one per tenant
 and version

 Reload: a new version is published, the container maps B, then swaps
 A -> B atomically (0.24 microseconds p50, Linux/amd64 test host); in-flight
 queries finish on A.

 Idle timeout: a claimed container is released back to the warm pool
 (like Container 3). A released tenant keeps no graph in memory.
```

**Why this helps when tenants differ in size**

- **Memory follows active tenants.** A claimed container holds only its own tenant's mapped snapshot. At Size M the mapped open (`h-map`, warm, Linux/amd64 test host) used about 62 MiB resident (VmRSS 61.9 MiB), of which about 1.3 MiB was private heap (RssAnon); the rest is shareable, file-backed pages ([15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3), Table 1).
- **No shared heap between tenants.** Each tenant runs in its own container with its own lease token. In the open PR #50 test, a lease for one tenant was refused (401) on another tenant's container. The wiki status note (`cc84b37`) says the tenant-container PoC of PR #47 that this builds on opens LadybugDB files, not `graph.csr`.
- **Refresh without downtime.** A new snapshot version is mapped next to the old one and swapped in with one atomic pointer change (0.24 microseconds p50 on the Linux/amd64 test host, Table 2 in [15.6](ch15-06-operations.md#table-2-snapshot-creation-cost-and-zero-downtime-reload)). Queries already running finish on the old version.

**Contrast with an always-on shared multi-tenant database server**

```text
Always-on shared database server
--------------------------------

 Tenant S data --+
 Tenant M data --+
 Tenant L data --+--> One shared process, shared heap / buffer pool
 Idle tenants  --+               |
 (still loaded                   +--> Noisy neighbor: one heavy tenant
  or cached)                     |    competes for shared memory and CPU
                                 |
                                 +--> Sized for peak of all tenants,
                                      paid for while most are idle


ehgraph snapshot folders + warm pool
------------------------------------

 Tenant S folder --+
 Tenant M folder --+--> Pool sized for concurrently active tenants
 Tenant L folder --+               |
                                   v
                     One tenant per container:
                     separate memory and lease

 Idle tenant folders stay in object storage --> idle tenants use
                                                no reader memory
```

The comparison with named database categories is in
[15.2](ch15-02-model.md#how-ehgraph-v3-compares-with-other-graph-database-categories).
None of this changes the embedded graph in the server, which stays the
single primary described above and in [15.5](ch15-05-embedded.md).
The stateless reader containers are not Roadmap Stage 1 read replicas:
they open published immutable snapshot folders read-only rather than
tailing a primary's `data_dir` or change log, so Stage 1 read replicas
remain unbuilt, as the next section describes.


## Container OS and tenant isolation runtimes

<span class="status status-partial">PARTIAL</span>

The snapshot format decides how fast a tenant's graph is ready to
query. The host OS and the isolation runtime decide how fast a
tenant's container or VM is ready, and how strongly tenants are
separated. This section follows section 6 of the ehgraph wiki page
[Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture)
at `9076281` and `832f7a0`, which records what the ehgraph repo uses today and the
isolation choices it lists for production. The wiki reports gVisor
(`runsc` release-20261221.0) measured side by side with rootless
`crun` on a Linux/amd64 test host; those numbers are in
[15.6](ch15-06-operations.md#isolation-runtimes-reported-rootless-crun-vs-gvisor-runsc-size-m).
The wiki at `832f7a0` also reports Firecracker
microVMs measured on the same Linux/amd64 test host; those numbers
are in
[15.6](ch15-06-operations.md#firecracker-microvms-reported-size-m).
This book did not re-run or
re-check any of this in code.

### Host OS

The wiki names **Linux** (x86_64 or arm64), with snapshots on local
NVMe (ext4, XFS or btrfs), as the host for fast tenant warm-up,
because Linux gives:

- zero-copy read-only `mmap` of `graph.csr`;
- one OS page cache shared by all containers on the host, so containers that map the same snapshot files share the same file-backed pages;
- `posix_fadvise` to drop cached pages (used for the cold-cache measurements in [15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3));
- read-only bind mounts (`:ro`) of each tenant's snapshot folder;
- optional kernel fs-verity where the filesystem supports it.

It repeats the Size M `h-map` figures from section 5: open + first
1-hop query p50 222.56 ms warm and 258.89 ms cold on the Linux/amd64
test host, with 61.9 MiB VmRSS of which 1.3 MiB is private heap
(RssAnon); on the macOS/arm64 test host the same warm open took
863.77 ms p50. The wiki adds that these are snapshot open times inside
one process, not container start times.

### Container base image

| Image | Where | Base image | Notes |
|---|---|---|---|
| Tenant container PoC | `poc/tenant-container/Dockerfile` | `python:3.13-slim` | Current PoC (LadybugDB + DuckDB + Polars). Image size 626.4 MB, cold start to `/v1/health` 200 in 564 ms (rootless Podman, 2026-12-18, as reported in the PoC README cited by the wiki). The floating `3.13-slim` tag pointed to Debian trixie when checked on 2026-12-21. |
| `ehgraph-server` | root `Dockerfile` | `debian:bookworm-slim` (build stage `rust:1.99.1-bookworm`) | Native Rust server image today. |
| Recommended for native Rust ehgraph in tenant readers | not in the repo yet | `gcr.io/distroless/cc-debian12:nonroot` (glibc), or `scratch` with a static musl binary | Minimal image, no interpreter start-up, runs as non-root, no shell. A recommendation; not yet built or measured for ehgraph. |

### Isolation tiers

```text
 Linux host (NVMe): one OS page cache holding read-only tenant
 snapshot files (tenant S / M / L)
   |
   +--> Tier 1: rootless Podman / containerd
   |      feed: read-only mmap, :ro bind mount
   |      tenant container: distroless / scratch (recommended,
   |        not built); the PoC image is python:3.13-slim and the
   |        PoC opens LadybugDB graph.lbdb, not graph.csr
   |      runtime boundary: shared host kernel
   |
   +--> Tier 2: gVisor (runsc)
   |      feed: read-only files via gVisor file access
   |      tenant container: same OCI image
   |      runtime boundary: gVisor user-space kernel intercepts
   |        guest syscalls, then uses a small set of host syscalls
   |
   +--> Tier 3: Firecracker microVM (measured, see 15.6)
          feed: read-only virtio-blk drive or virtiofs
          tenant guest: minimal Linux guest kernel + rootfs
          runtime boundary: KVM hardware virtualization
```

| Isolation tier | Runtime boundary | Tenant sees the host kernel directly? | Page cache for read-only snapshots | Start-up / recycle cost | Best fit |
|---|---|---|---|---|---|
| **Rootless Podman / containerd** (`--read-only`, `--cap-drop ALL`, `--security-opt no-new-privileges`, cgroups v2, `:ro` bind mount) | Linux namespaces, cgroups, seccomp; user namespaces for rootless | Yes, syscalls go to the shared host kernel | Shared host page cache; read-only mapped pages can be shared by every container on the host | Lowest: what the PoC uses today (rootless Podman) | Fastest recycle and lowest memory overhead when tenants share read-only pages; tenants trusted at the kernel level or separated by other controls |
| **gVisor (`runsc`)** | User-space application kernel that intercepts guest syscalls | No, only a limited set of host syscalls is used by gVisor itself | File access goes through gVisor, so direct sharing of host page-cache pages is limited; some syscall and I/O overhead | Low to moderate: same OCI images and Kubernetes `RuntimeClass`, extra runtime layer | Stronger isolation than plain containers without a VM per tenant; standard `distroless` / `scratch` images |
| **Firecracker microVMs** | KVM hardware virtualization; each microVM runs its own minimal Linux guest kernel and minimal rootfs | No, the guest kernel is separate from the host kernel | Each guest has its own page cache. Attach the snapshot read-only as a `virtio-blk` read-only drive or via `virtiofs`; whether guests share host-cached pages depends on the host-side cache and DAX setup | Moderate: microVM boot plus guest kernel boot. Firecracker's published design boots a microVM in about 125 ms (roughly 100-150 ms); this is an architectural characteristic of Firecracker, **not** an ehgraph measurement; the boot times measured on the Linux/amd64 test host are in the Firecracker results in [15.6](ch15-06-operations.md#firecracker-microvms-reported-size-m) | Strongest kernel/hardware boundary for untrusted multi-tenant workloads; pair with a warm microVM pool and read-only snapshot attachments |

### How to choose

The wiki's guidance:

- Start with **rootless containers** on Linux: they keep the shared page-cache benefit of read-only mmap snapshots and are what the tenant-container PoC ([PR #47](https://github.com/noetl/ehgraph/pull/47)) runs today.
- Move to **gVisor** when tenants run untrusted queries and you want to keep containers and Kubernetes scheduling, accepting a small warm open-latency cost and about 3x the resident memory per open (see the measured results in [15.6](ch15-06-operations.md#isolation-runtimes-reported-rootless-crun-vs-gvisor-runsc-size-m)).
- Use **Firecracker** when tenants must be separated by a hardware virtualization boundary. Keep a warm pool of microVMs, and attach each tenant's snapshot folder read-only. The measured Firecracker results are in [15.6](ch15-06-operations.md#firecracker-microvms-reported-size-m).
- In all three tiers the tenant data stays a read-only snapshot folder, so the backup and restore model in [15.6](ch15-06-operations.md#folder-based-immutable-snapshots-vs-database-exportimport-store_format-3) does not change.


## Read replicas are not built

`docs/wiki/Roadmap.md` Stage 0 is this release: one primary per domain.
Stage 1 would be a read replica that tails the change log from a
`graph_version` cursor and serves reads and sessions. Writes on a
replica would be rejected with `UNAVAILABLE` and a hint pointing at
the primary. A warm standby would be that follower plus a manual,
owner-gated promotion, needing a Kubernetes Lease and store-side
fencing. The roadmap says ehgraph will not enable `role = replica` or
`role = standby` until both exist.

At `f200516` the server refuses those roles at open
(`crates/ehgraph/src/lib.rs:188`,
`crates/ehgraph-api/src/dispatch.rs:1272-1278`). The storage shape
Stage 1 would tail is already there: each namespace log is an ordered
sequence of frames keyed by `graph_version`, and sealed parts are
immutable (`docs/wiki/Architecture.md`). No code in this release
subscribes to that tail. The roadmap's trigger for starting Stage 1 is
a measurement — an RTO tighter than restoring a volume, or read load
that does not fit on one node — and that measurement is not taken.

Sharding and multi-writer are deferred on the same page. The graphs
this server is for are assumed to fit on one node, up to about 10⁶
elements (GUIDANCE). Scale-out in this design is another instance,
another domain, not a split namespace.

## Check your understanding

{{#quiz ../quizzes/ch15-07.toml}}
