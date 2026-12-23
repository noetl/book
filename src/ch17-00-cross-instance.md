# Cross-Instance Execution: "Run It on B"

<span class="status status-partial">PARTIAL</span>

A `kind: playbook` step starts a child execution
([Chapter 7](ch07-00-sub-playbooks.md)). Until now the child has always
come from the same server's catalog. This chapter is about a child that
**another NoETL instance holds**. Instance A names a playbook on
instance B and either copies it home and runs it on A's workers
(**import**), or asks B to run it on B's own workers (**delegate**).

The reference names the owner. It has two spellings, both defined in
the server's DSL manifest (`orchestrate-core/schema/dsl-manifest.json`,
feature `remote_execution`):

```text
noetl://<instance>/<path>[@<version>][#sha256:<hex>]
peer/<instance>/<path>
```

`<instance>` is an instance id such as `ni-` followed by 32 hex
characters. Section [17.1](ch17-01-instance-registry.md) explains where
that id comes from.

The two modes split the work differently. In both, B's catalog decides
which body the reference means, so the owner stays the authority on
its own playbooks. With **import**, A fetches that body and runs it on
A's workers, as if it were a local child. With **delegate**, B runs it
on B's workers and A waits for the result. Either way the child is
still held to a pin, so a long execution tree does not see a playbook
change under it halfway through.

Calling another instance is a trust decision. Remote import and
delegate are flag-gated and pass through the owner's trust gate.
Disabled flags or an untrusted peer fail closed.

## What exists today

| Piece | First release | Status |
|---|---|---|
| Instance identity (ML-DSA-87) and signed register / discover | server v3.156.0 | Released. On prod the registry is **on and admits nobody** |
| `remote: import` and `remote: delegate` on `kind: playbook` | server v3.161.0, noetl-tools v4.6.0, worker v6.15.0 | Released, **every flag off by default**, not set on prod |
| The pin across instances (caller and owner) | server v3.161.0 | Released with the flags above |
| A cached import never outranks the owner in a new tree | server v3.161.0 | Released with the flags above |
| Local runtime and `noetl serve` refuse a remote reference by name | cli v6.4.0 | Released, on (no flag) |
| Held wait for a delegated call (`NOETL_CATALOG_REMOTE_PUSH`) | server v3.163.0, noetl-tools v4.7.0 | Released, flag off, not set on prod |
| Durable instance inbox (`NOETL_INSTANCE_STORE=postgres`) | server v4.5.0 | Released, off by default |
| Enrollment tokens (`NOETL_INSTANCE_TRUST=enroll`) | server v4.7.0 | Released, off by default |
| Push delivery to `reach: push` instances (`NOETL_INSTANCE_PUSH`) | server v4.8.0 | Released, off by default |
| Discovery and catalog peer lookup hide peers that are not trusted now | server v4.8.1 | Released, on whenever the registry is |

The last four rows are covered in [17.1](ch17-01-instance-registry.md).
They extend the instance registry and its task board, not the catalog's
`remote: delegate` path.

That is why the page badge is PARTIAL. The code is merged and released,
and a two-runtime kind test proves it. No deployment documented in a
public record has it switched on.

```admonish warning title="Prod: the registry is on and trusts nobody"
The as-built prod manifest (`ci/manifests/noetl/server-rust-embedded-sts-prod.yaml`
in `noetl/ops`) sets `NOETL_INSTANCE_REGISTRY=true` and does
not set `NOETL_INSTANCE_TRUSTED_IDS` or `NOETL_INSTANCE_TRUST`. Trust
then defaults to an allowlist with no ids (`src/instances/gate.rs`), so
every signed register, discover or peer call is refused. No
`NOETL_CATALOG_CAS`, `NOETL_CATALOG_PINNING`, `NOETL_CATALOG_DISCOVERY`
or `NOETL_CATALOG_REMOTE_*` flag is set in any prod manifest there. The
ops note `ci/manifests/noetl/latency-prod/README.md` (2026-11-15) says
the same: "Prod has no `NOETL_CATALOG_REMOTE_*` set, so cross-instance
calls are not in use." That README also warns the server manifest had
drifted from the live env before then.
```

## Where the proof comes from

The only end-to-end run is the kind test `ci/kind/e2e_catalog_remote_exec.sh`
in `noetl/ops`. It builds **two full runtimes** in one kind cluster. B
has its own database (`noetl_b`), its own command-bus writer, its own
shared and system workers, and its own key and trust list. Then it
checks four things:

1. Delegate: A calls `noetl://<B>/xc/target` twice while B registers v2
   in between, and both calls run v1 on B's workers under one pin on B.
2. Import: the same calls run on A as `peer/<B>/xc/target`, and the
   leaf resolves on its home instance.
3. Fresh roots see the new versions.
4. The negatives: outside B's allowlist gives 403, a bad mode gives
   422 (the script accepts 400 or 422), and `delegate` where `NOETL_CATALOG_REMOTE_CALLS` is off
   gives 403 by name.

The design's author reports this as **kind 50/50** (MEASURED on a kind
cluster, 2026-11-11, n = 1 run).

## The map of this chapter

- [17.1](ch17-01-instance-registry.md) **Instance identity and the peer
  registry.** The key, the id, the signed envelope, the trust modes, and
  the v4.5–v4.8.1 slices: durable inbox, enrollment, push delivery.
- [17.2](ch17-02-import-vs-delegate.md) **`remote: import` vs
  `remote: delegate`.** Who resolves, who runs, how A gets the result
  back, and what each costs.
- [17.3](ch17-03-pins-across-instances.md) **Pins across instances.**
  The caller pin, the owner pin, races, conflicting digests, the cached
  import, and home-instance resolution.
- [17.4](ch17-04-flags-and-allowlist.md) **Flags and the fail-closed
  allowlist.** Every switch on each side, in enable order.
- [17.5](ch17-05-runtimes.md) **Which runtimes can call another
  instance.** The distributed runtime can; the CLI and `serve` refuse
  by name.
- [17.6](ch17-06-still-target.md) **What is still TARGET.** Push
  completion, cancel, clock alignment, the ehgraph edge, batching.

This chapter builds on the per-execution pin, the catalog watermark that
holds a whole execution tree to the catalog as it was when the root
started. The pin itself is server code (`src/services/catalog_cas.rs`)
behind `NOETL_CATALOG_PINNING`. Section 17.3 explains only as much of it
as a remote reference needs.

```admonish note title="What this chapter is not"
The instance registry's own handoff (`/api/instances/tasks/submit` and
the inbox, in `src/instances/`) is how a *CLI* instance picks up work. Delegation between *servers* does
not use it. It uses the catalog routes `/api/catalog/peer/execute` and
`/api/catalog/peer/execution`, covered in 17.2.
```

## Sources

- Code facts were checked against `noetl/server` v3.165.5,
  `noetl/tools` v4.7.3, `noetl/worker` v6.19.2 and `noetl/cli` v6.4.5,
  the tags current on 2026-12-01. Each feature in the table is tied to
  the release that first shipped it.
- The cached-import fix is server commit `8c25af52` (v3.161.0).
- The last four table rows were checked at `noetl/server` v4.9.0
  (`added5b`): durable inbox server#567 (v4.5.0), enrollment tokens
  server#568 (v4.7.0), push delivery server#569 (v4.8.0), trusted-peer
  filtering server#635 (v4.8.1). The book has not checked a prod
  manifest for these flags.
- Prod facts come from the as-built manifest in `noetl/ops` at
  `7695b1b` (2026-12-01). That is a record in a repository, not a live
  read of the cluster; the book has no live read.
- The kind 50/50 result is reported in ai-meta
  `docs/rfc/distributed-playbook-catalog.md` §12.4. The book has not
  re-run the test.

{{#quiz ../quizzes/ch17-00.toml}}
