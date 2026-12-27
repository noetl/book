# Which Runtimes Can Call Another Instance

<span class="status status-partial">PARTIAL</span>

A remote reference is only a string in a playbook:
`noetl://<instance>/<path>` or `peer/<instance>/<path>`. Whether that
string does anything depends on **which runtime runs the playbook**.
One runtime can follow it to another instance. The others refuse it,
and they say why.

That split is the point of this section. A playbook that works on a
distributed server can fail on a laptop, and the failure is not a bug
in the playbook. It is the local runtime saying that it has none of the
machinery a remote call needs.

## The distributed runtime can, behind flags

The distributed runtime is a NoETL server with its workers. It is the
only runtime whose playbook execution uses an instance key, a peer
registry and a catalog to resolve a reference to another instance. The
CLI can hold an instance key of its own ([17.1](ch17-01-instance-registry.md)),
but its local runner does not use one to resolve sub-playbooks. The distributed
runtime can import or delegate, as
[17.2](ch17-02-import-vs-delegate.md) describes.

It shipped in **server v3.161.0**, with **noetl-tools v4.6.0** (which
forwards the step's `remote:` key to the server) and **worker
v6.15.0** (which pins `noetl-tools =4.6.0`). Every catalog flag it
needs is off by default, and none of them is set in the prod manifests recorded in
`noetl/ops` ([17.4](ch17-04-flags-and-allowlist.md)). So the
capability is released but not switched on anywhere the book can point
to, which is PARTIAL.

The CLI reaches this runtime from outside: `noetl run <ref> -r distributed`
sends the playbook to a server, and the server decides what a remote
reference means. By default `noetl run` uses the local runtime.

## The local runtime refuses by name

The local runtime (`noetl run`) is a different implementation. It runs
the playbook in the CLI process, and it finds a sub-playbook as a file
next to its parent. Its runner does not use an instance key, a peer registry or a
catalog, so it cannot resolve a reference to another instance.

Since **cli v6.4.0**, it does not try. When a `kind: playbook` step
runs, the runner checks the rendered path first
(`refuse_remote_reference` in `noetl/cli`
`src/playbook_runner.rs`). A path that starts with `noetl://`, or a
`peer/<instance>/<path>` with both parts non-empty, stops the step with
an error that names the problem:

```text
`kind: playbook` path '<path>' names a playbook on another NoETL instance.
The local runtime and `noetl serve` cannot call another instance (they have no
instance key or peer registry); run this playbook on a distributed server with
NOETL_CATALOG_REMOTE_CALLS=true (`noetl exec` against that server), or copy the
sub-playbook next to this one and call it by its relative path
```

Before v6.4.0 the same path was looked up as a file and failed as a
missing file, which hid what was actually wrong. The check leaves
ordinary paths alone: `child.yaml`, `peer/`, `peer/x` and
`peers/a/b.yaml` are still treated as files.

The refusal is on with no flag. It is a refusal, not a capability, so
it does not make cross-instance execution REAL.

## The same runner, other entry points

Several CLI commands run playbooks with the same local runner, so they
refuse the same way:

| Entry point | How it runs the playbook | Remote reference |
|---|---|---|
| `noetl run` (default local runtime) | local runner, in process | refused by name |
| `noetl serve` | local runner, in process | refused by name |
| `noetl subscribe`, pure-local dispatch | local runner, in process, once per message | refused by name |
| `noetl subscribe --dispatch server` (with `--server-url` or the resolved base URL) | posts `/api/execute` to a server | the server decides |
| `noetl run <ref> -r distributed` | a server runs it | the server decides |
| `noetl instance`, running a claimed task | local runner, in process | refused by name |
| bundle compile | checks each child path while building the bundle | refused by name |

`noetl serve` is named in the error message itself. The message also
suggests `noetl exec` against a server. `noetl exec` is a hidden,
deprecated alias of `noetl run` and picks its runtime the same way, so
that advice works only when the distributed runtime is selected. `noetl subscribe`
runs its target playbook in process by default, through the same
runner, but can instead post to a control plane. Bundle compile, which
collects a playbook and its children into a bundle, applies the same
check to each child path, so a bundle cannot carry a remote reference
as if it were a file.

Letting the local runtime or `serve` follow a remote reference to
another instance is **TARGET**. No CLI command does that today.

## Try the refusal

This is the one cross-instance behavior that can be exercised without
two running servers. The example reaches a `kind: playbook` step whose
path names another instance:

```yaml
{{#include ../examples/ch17/remote-reference-refused/playbook.yaml}}
```

Run with the pinned CLI v9.27.0 on 2026-12-27, it exits with status 1
and prints the refusal above, which contains "names a playbook on
another NoETL instance". It does not try to treat the reference as a local
file. The CLI also warns that the step's `remote: delegate` "is not
read by the local `kind: playbook` tool and is ignored locally". The
path alone decides the refusal; the mode does not matter.

## Sources

- Distributed runtime and first releases: `noetl/server` v3.161.0
  (`64a2fa73`), `noetl/tools` v4.6.0 (`6d36ebd`)
  `src/tools/playbook.rs`, `noetl/worker` v6.15.0 `Cargo.toml`, as
  in 17.2. Flags checked at server v3.165.5, as in 17.4.
- Refusal: `noetl/cli` v6.4.5 `src/playbook_runner.rs`
  (`refuse_remote_reference`, called before the sub-playbook path is
  resolved; unit test
  `remote_references_are_refused_by_name_and_local_paths_pass`), first
  released in cli v6.4.0 (`388dd4b`). The function is unchanged at cli
  v9.27.0, where it is also called from `resolve_child` and from
  `src/bundle/compile.rs`.
- `noetl serve` and `noetl subscribe` use the local runner:
  `noetl/cli` v9.27.0 `src/serve/mod.rs` and
  `src/subscribe/dispatch.rs` (module docs); `noetl instance` runs a claimed
  task with the same runner (`src/instance/mod.rs`).
- `noetl exec`: `noetl/cli` v9.27.0 `src/lib.rs`, `Exec` is a hidden,
  deprecated alias of `run` and shares its handler and runtime choice.
- Example: `examples/ch17/remote-reference-refused/`, run with
  `noetl run playbook.yaml` on CLI v9.27.0, 2026-12-27. Earlier runs
  with CLI v6.4.1 and, on 2026-12-15, CLI v9.26.0 gave the same refusal.

{{#quiz ../quizzes/ch17-05.toml}}
