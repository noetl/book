# Where It Is Heading: a Read Model for Runtime Topology

<span class="status status-target">TARGET</span>

Today ehgraph is a single primary. The server can embed the
`noetl-cluster` graph and can project the instance registry into it,
behind switches that are off by default, and on the 2026-11-22 reading
that projection was idle ([15.1](ch15-01-three-stores.md),
[15.5](ch15-05-embedded.md)). Nothing in the server reads the graph.
The designs below would keep that arrangement and point more topology
questions at it. They are drafts. None of the TARGET pieces is built.
The page is TARGET. Near the end, the multi-tenant
design describes standalone ehgraph, not the server. It combines
format-3 snapshots with a snapshot puller and a warm-pool tenant
router, built on a tenant-container proof of concept. The snapshot
format and the proof of concept are merged; the puller and the router
are not, and the design as a whole has not been built.

A **read model** here means a picture projected from somewhere else.
The registry, the event log, or another store remains the record. The
graph can lag, and it can disagree with the record. Queries against it
answer "what is connected to what?" for operators and agents. They do
not decide a write.

## Runtime topology for the interstate bus

<span class="status status-target">TARGET</span>

The interstate runtime bus is a design for moving work between NoETL
instances. In that design, ehgraph's job is to be the read model of
"what is connected to what". The interstate layer would not read the
graph to decide where to send work; it would read the instance
registry. The graph would be fed from the registry and from events,
and the design calls it "never authoritative".

The design would also grow the graph's vocabulary. New interstate
events would produce `handed_to` and `replied_to` edges, an extension
of the `delegated_to` edge the server's projection already knows how
to write (`src/instances/graph.rs:17` at v4.10.1). Those new edge
types are TARGET, and so are the events they would be drawn from.
Nothing in the design's TARGET sections is built: no code, no
manifest, and no production change.

```admonish warning title="Deployed is not the same as written"
A draft of this design describes the instance graph as already written
on production and labels the noetl-cluster writer as deployed. The
dated production reading of 2026-11-22, recorded in
[15.1](ch15-01-three-stores.md), shows no write in its window:
`noetl_instance_total{outcome="graph_written"}` was 0 since the server
pod started on 2026-11-19, and the backup loop had shipped nothing.
The projection code exists and the writer can be switched on, but that
counter over those three days read 0. Until a later write is observed,
this book does not treat "written on production" as a fact.
```

## Cell topology

<span class="status status-target">TARGET</span>

A *cell*, in the design for an isolated worker pool, is an isolation
boundary, a runtime profile, a resource envelope, a mailbox, and an
identity. Hosts and the profile sets they offer would be discovered
through the existing D8 dataset. Individual cells would not be
registered cluster-wide: the host would be the authority for its own
cells.

ehgraph's role there is again a view. It could render cell topology —
host, then cells, then profile and principal — for operators and
agents, as a read model fed from D8 and from events. The graph would
not be authoritative: it is a single-primary MVP, and a view that
disagrees with the hosts is a representation, not the record. That
rendering is TARGET. No cell exists to render.

## Peer catalog nodes

<span class="status status-target">TARGET</span>

The distributed playbook catalog lets instances hold and serve
playbooks to each other. Its first three phases are merged, with their
flags off in production. The pieces of that design that involve
ehgraph are not built:

- **Peer catalog nodes** in ehgraph (`origin=catalog`, with `held_by` edges), so a topology query could answer where a playbook lives.
- **`held_by` nodes as a requirement**, listed as TARGET beside push completion and cross-instance cancel.
- **An edge for a delegated call.** Today a delegated call leaves no ehgraph edge; an edge from A's call to B's execution is TARGET.

The catalog's own discovery path is the instance registry and the
bloom advert, which is a different mechanism and is covered with the
catalog chapters. ehgraph is not on that path at `f200516`.

## Multi-tenant cloud setup: mixed tenant sizes, warm pool, atomic reload

Hosting many tenants is easy when their graphs are alike. It gets hard
when they differ a lot in size: a shared, always-on server has to be
sized for the largest tenants and the busiest moment, and it keeps
memory for tenants that are idle. Immutable snapshots allow a different
shape. Each tenant's graph lives as a versioned folder in object
storage, and a reader loads only the tenant it is serving, only while
that tenant is active. ehgraph's design notes (its wiki) draw such a setup for a
cloud with many tenants of mixed sizes.

```admonish partial title="Which pieces have landed (checked 2026-12-21)"
- **Merged:** format-3 read-only mmap CSR snapshots, in standalone ehgraph ([15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3)). The graph embedded in the server comes from an earlier build (`f200516`, server v4.10.1) that does not have format 3.
- **Merged:** a dedicated tenant-container proof of concept (LadybugDB + DuckDB + Polars).
- **Not merged:** the S3/object-store snapshot puller.
- **Not merged:** the warm-pool tenant router.

The tenant-container proof of concept currently opens LadybugDB
`graph.lbdb` files, not ehgraph `graph.csr`. Nothing yet joins the
container, the puller and the router to format-3 snapshots, so the
setup below is TARGET as a whole. The pull requests are listed under
[Sources](#sources).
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
 | Warm-pool router: tenant-scoped claim token           |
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
 | read-only          |        | read-only          |        |                 |
 +--------------------+        +--------------------+        +-----------------+
          ^                             ^
          :                             :
          : pull + SHA-256 verify       : pull + SHA-256 verify
          :                             :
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
 A -> B atomically (0.24 microseconds p50, Linux/amd64 test host;
 MEASURED by ehgraph, see 15.6 Table 2); in-flight queries finish on
 A.

 Idle timeout: a claimed container is released back to the warm pool
 (like Container 3). A released tenant keeps no graph in memory.
```

**Why this helps when tenants differ in size**

- **Memory follows active tenants.** A claimed container holds only its own tenant's mapped snapshot. At Size M the mapped open (warm, Linux/amd64 test host) used about 62 MiB resident (VmRSS 61.9 MiB), of which about 1.3 MiB was private heap (RssAnon) (MEASURED by ehgraph, 10 samples; benchmarks produced at `12bb435`, commit dated 2026-12-21; run date not stated); the rest is shareable, file-backed pages ([15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3), Table 1).
- **No shared heap between tenants.** Each tenant runs in its own container with its own lease token. In a test of the router, still under review, a lease for one tenant was refused (401) on another tenant's container. The tenant-container proof of concept that the router builds on opens LadybugDB files, not `graph.csr`.
- **Refresh without downtime.** A new snapshot version is mapped next to the old one and swapped in with one atomic pointer change (MEASURED by ehgraph: 0.24 microseconds p50 on the Linux/amd64 test host, 20 iterations, Table 2 in [15.6](ch15-06-operations.md#table-2-snapshot-creation-cost-and-zero-downtime-reload)). Queries already running finish on the old version.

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
separated. This section describes what ehgraph uses today and the
isolation choices its design notes list for production. The runtime
comparisons behind it are measured: gVisor (`runsc`) side by side
with rootless `crun`, and Firecracker microVMs, all on the same
Linux/amd64 host, MEASURED by ehgraph (10 runs per runtime and
cache state; dates, where stated, in 15.6) and shown in
[15.6](ch15-06-operations.md#isolation-runtimes-reported-rootless-crun-vs-gvisor-runsc-size-m)
and
[15.6](ch15-06-operations.md#firecracker-microvms-reported-size-m).

### Host OS

ehgraph's design notes name **Linux** (x86_64 or arm64), with
snapshots on local NVMe (ext4, XFS or btrfs), as the host for fast
tenant warm-up, because Linux gives:

- zero-copy read-only `mmap` of `graph.csr`;
- one OS page cache shared by all containers on the host, so containers that map the same snapshot files share the same file-backed pages;
- `posix_fadvise` to drop cached pages (used for the cold-cache measurements in [15.6](ch15-06-operations.md#size-m-benchmarks-reported-by-pr-51-store_format-3));
- read-only bind mounts (`:ro`) of each tenant's snapshot folder;
- optional kernel fs-verity where the filesystem supports it.

The Size M measurements show the effect of the platform. A warm mapped
open plus the first 1-hop query took 222.56 ms p50 on the Linux/amd64
host and 863.77 ms p50 on the macOS/arm64 host (MEASURED by ehgraph,
10 samples per host; benchmarks produced at `12bb435`, commit dated
2026-12-21; run date not stated); most of that gap comes
from the digest check, about 90 ms warm on Linux against about 600 ms
on macOS. These are snapshot open times inside one process, not
container start times.

### Container base image

A tenant reader should spend its start-up time on the snapshot, not on
its own runtime. A minimal base image is expected to help: no shell, and
no language
interpreter to start. The images ehgraph uses
today, and the one its design notes recommend for native Rust readers,
are:

| Image | Where | Base image | Notes |
|---|---|---|---|
| Tenant container PoC | `poc/tenant-container/Dockerfile` | `python:3.13-slim` | Current PoC (LadybugDB + DuckDB + Polars). Image size 626.4 MB, cold start to `/v1/health` 200 in 564 ms (MEASURED, rootless Podman, 2026-12-18, as reported in the PoC README cited by the wiki; n not stated). The floating `3.13-slim` tag pointed to Debian trixie when checked on 2026-12-21. |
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

Warm open time barely separates the three runtimes: in the Size M
measurements (MEASURED by ehgraph, Linux/amd64 test host, 10 runs per runtime and cache state; dates, where stated, in 15.6), warm mapped opens stayed within about 23 ms of each
other. The runtimes differ in memory per open, in cold-open and boot
cost, and in the strength of the boundary
([15.6](ch15-06-operations.md#firecracker-microvms-reported-size-m)).
ehgraph's design notes give this guidance:

- Start with **rootless containers** on Linux: they keep the shared page-cache benefit of read-only mmap snapshots and are what the tenant-container proof of concept runs today.
- Move to **gVisor** when tenants run untrusted queries and you want to keep containers and Kubernetes scheduling, accepting a small warm open-latency cost and about 3x the resident memory per open (see the measured results in [15.6](ch15-06-operations.md#isolation-runtimes-reported-rootless-crun-vs-gvisor-runsc-size-m)).
- Use **Firecracker** when tenants must be separated by a hardware virtualization boundary. Keep a warm pool of microVMs, and attach each tenant's snapshot folder read-only. The measured Firecracker results are in [15.6](ch15-06-operations.md#firecracker-microvms-reported-size-m).
- In all three tiers the tenant data stays a read-only snapshot folder, so the backup and restore model in [15.6](ch15-06-operations.md#folder-based-immutable-snapshots-vs-database-exportimport-store_format-3) does not change.

## Read replicas are not built

In ehgraph's roadmap, Stage 0 is this release: one primary per domain.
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
immutable (its architecture notes). No code in this release
subscribes to that tail. The roadmap's trigger for starting Stage 1 is
a measurement — an RTO tighter than restoring a volume, or read load
that does not fit on one node — and that measurement is not taken.

Sharding and multi-writer are deferred on the same page. The graphs
this server is for are assumed to fit on one node, up to about 10⁶
elements (GUIDANCE). Scale-out in this design is another instance,
another domain, not a split namespace.

## Sources

- Runtime topology for the interstate bus: ai-meta
  `docs/rfc/interstate-runtime-bus.md` (RFC #586), a draft for review
  dated 2026-11-16, written against server `ebd3f30d` (v3.165.0), later
  than the v3.161.2 this chapter's code facts use. Its status line says
  nothing in the TARGET sections is built. The read-model role and
  "never authoritative" are in §5 and §5.1; the `handed_to` and
  `replied_to` edges are §8.3. §0 says "ehgraph has the instance graph,
  written on prod (DEPLOYED)", and §5.1 labels the `noetl-cluster`
  writer "DEPLOYED"; the 2026-11-22 reading contradicts that, so either
  the RFC sentence or the reading needs updating, or a later write needs
  to be observed.
- Cell topology: ai-meta `docs/rfc/firecracker-cells-worker-pool.md`,
  a draft for review dated 2026-11-16 whose status line says nothing is
  built. The definition of a cell is §5.3.
- Peer catalog nodes: ai-meta `docs/rfc/distributed-playbook-catalog.md`.
  Its "as built" section of 2026-11-10 records three phases merged
  (server v3.157.0 through v3.160.0) with the flags off in production.
  The ehgraph pieces are §9 (peer catalog nodes, `origin=catalog`,
  `held_by` edges), §11 requirement 1, TARGET column (`ehgraph held_by`
  nodes), and §12.5 (no ehgraph edge for a delegated call).
- Read replicas: ehgraph `docs/wiki/Roadmap.md` (Stage 0 and Stage 1, the warm standby, the deferral of sharding and multi-writer, and the trigger for starting Stage 1) and `docs/wiki/Architecture.md` (the change-log frame order and immutable sealed parts), both at `f200516`.
- Multi-tenant design: the ehgraph wiki page [Read-Only Mmap CSR Snapshots and Multi-Tenant Architecture](https://github.com/noetl/ehgraph/wiki/Read-Only-Mmap-CSR-Snapshots-and-Multi-Tenant-Architecture) (at `cc84b37`), section 3. [PR #51](https://github.com/noetl/ehgraph/pull/51) (format-3 snapshots, merged as `fbc9594`) and [PR #47](https://github.com/noetl/ehgraph/pull/47) (tenant-container proof of concept) are merged; [PR #49](https://github.com/noetl/ehgraph/pull/49) (snapshot puller) and [PR #50](https://github.com/noetl/ehgraph/pull/50) (warm-pool router) were open and in owner review on 2026-12-21.
- Container OS, base images and isolation tiers: section 6 of the same wiki page (at `9076281` and `832f7a0`). The distroless or scratch base is recommended, not built. The book did not re-run the runtime measurements or re-check the image and isolation details in code.

## Check your understanding

{{#quiz ../quizzes/ch15-07.toml}}
