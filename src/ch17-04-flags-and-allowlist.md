# Flags and the Fail-Closed Allowlist

<span class="status status-partial">PARTIAL</span>

Sections [17.2](ch17-02-import-vs-delegate.md) and
[17.3](ch17-03-pins-across-instances.md) describe what import and
delegate do. This section is about what has to be switched on before
either of them does anything, and about the one list that decides which
of its playbooks an owner will run for someone else.

The design is deliberately cautious. Calling another instance means
letting another operator's playbook run on your workers, or asking
another operator's workers to run yours. So every switch is off until
someone turns it on, each side decides for itself, and the owner's list
of runnable paths refuses everything when it is empty. None of the
catalog flags in this section is set in the prod manifests recorded in
`noetl/ops`, which is part of why the chapter is PARTIAL.

## How these switches are read

Every on/off switch in the table below is on only when its value, trimmed,
is exactly `true`. The one exception in the
enable-order table below is `NOETL_INSTANCE_REGISTRY`, which is not trimmed. `TRUE`, `1`, `yes` and `on` leave it off. The
server reads each catalog switch in the table below once, the first time it needs it, so a
change takes effect only after a restart. The shared boolean parse added in
server v4.9.0
([10.2](ch10-02-server.md#how-a-default-off-flag-is-read-v490)) does not
apply to these gates; they kept their own strict reading.

The switches also depend on each other. Turning on a later one while an
earlier one is missing usually does not fail the start. The server logs
why and leaves the feature off. That is why the order below matters.

## Enable order

Read the table top to bottom. Each step assumes the ones above it.

| Step | Variable | Set on | Default | What it does |
|---|---|---|---|---|
| 1 | `NOETL_CATALOG_CAS` | both | off | Content-addressed catalog rows and their tables. Every catalog switch below needs it |
| 1 | `NOETL_CATALOG_PINNING` | both | off | The per-execution pin. Needs `NOETL_CATALOG_CAS`; without it pinning stays off |
| 2 | `NOETL_INSTANCE_REGISTRY` | both | off (exactly `true`, not trimmed) | Mounts the instance registry: the gate that admits signed peer requests, and the list of peers |
| 3 | `NOETL_CATALOG_DISCOVERY` | both | off | Starts catalog discovery: the peer key, the signed `catalog.resolve` route, locate and import. Needs step 1's CAS tables, step 2, and a readable key file |
| 3 | `NOETL_CATALOG_PEER_KEY_FILE` | both | unset | The instance key this server signs peer requests with. Without it, or if it does not load, discovery stays off |
| 3 | `NOETL_CATALOG_PEERS` | the side that registers | empty | `url[#audience],…`: the control planes this server advertises itself to. The `#audience` part must match the audience that control plane expects (`NOETL_INSTANCE_AUDIENCE`); both default to `noetl` |
| 3 | `NOETL_CATALOG_SELF_URL` | a side that advertises | the server's public URL setting, otherwise unset | The URL peers use to reach this server, put in its advertisement |
| 4 | `NOETL_INSTANCE_TRUSTED_IDS` | both | empty: nobody | The ids this server trusts. See "Trust runs both ways" below |
| 5 | `NOETL_CATALOG_REMOTE_CALLS` | caller (A) | off | The caller side: remote pins, home-instance resolution for imports, `remote: delegate`, and the `/api/catalog/remote/calls/{id}` routes |
| 5 | `NOETL_CATALOG_REMOTE_MODE` | caller (A) | `import` | `import` or `delegate`, for a remote reference whose step does not set `remote`. Any other value is logged and treated as `import` |
| 6 | `NOETL_CATALOG_REMOTE_SERVE` | owner (B) | off | The serving side: the signed `/api/catalog/peer/execute` and `/api/catalog/peer/execution` routes |
| 6 | `NOETL_CATALOG_REMOTE_SERVE_ALLOW` | owner (B) | empty: nothing served | Comma-separated path globs B will run for a peer |

Steps 1 to 4 are shared groundwork. Step 5 turns on the caller-side
remote pins, home-instance resolution and delegate. It is not what lets
a root execution import: see the note below.
Step 6 is needed only on an owner that accepts
delegated runs. An owner that only lets peers import its playbooks does
not need it, because import is served by the `catalog.resolve` route
that discovery mounts.

Two smaller settings sit beside these. The advertisement interval sets how often a server
re-advertises itself to the control planes in `NOETL_CATALOG_PEERS`:
60 s by default, and only values from 5 to 3600 are accepted.
`NOETL_CATALOG_REMOTE_PUSH`, the held wait from 17.2, is read the same strict way and is off by default.

The two-runtime kind test sets these switches. Both servers get
steps 1 to 4, with each server's audience set to its own name and each
trusting the other's id. A then adds `NOETL_CATALOG_REMOTE_CALLS=true`,
and B adds `NOETL_CATALOG_REMOTE_SERVE=true` with
`NOETL_CATALOG_REMOTE_SERVE_ALLOW=xc/*`.

## What a missing prerequisite does

The failures are quiet on purpose, and the log says which piece is
missing:

- `NOETL_CATALOG_DISCOVERY=true` without the CAS tables, without the
  instance registry, without a key file, or with a key file that does
  not load: discovery stays off, and the log names the reason.
- `NOETL_CATALOG_REMOTE_CALLS` or `NOETL_CATALOG_REMOTE_SERVE` on
  while pinning is not active: the remote tables are not created, and
  the log says remote execution stays off.
- A remote flag on, but discovery not running: none of the remote
  routes are mounted. Import-mode remote pins still apply, but a
  reference the tree has not pinned yet cannot be located, unless a
  cached import can stand in ([17.3](ch17-03-pins-across-instances.md)).
  A `remote: delegate` call is refused with 403, "needs
  `NOETL_CATALOG_DISCOVERY` (the peer key and registry)".

With `NOETL_CATALOG_REMOTE_CALLS` off, a step's `remote:` is ignored,
except `remote: delegate`, which is refused by name with 403 so the
playbook never quietly runs somewhere other than where it asked
([17.2](ch17-02-import-vs-delegate.md)). An unknown `remote:`
value is checked before that, and is refused with 422 even when the
flag is off.

```admonish note title="Importing a root does not need the caller flag"
With pinning and discovery on, a **root** execution that names
`noetl://<B>/…` is located on B and imported, even when
`NOETL_CATALOG_REMOTE_CALLS` is off (`resolve_execute` in
`catalog_cas.rs`). A root that names a bare path or digest that A does
not hold is looked up on trusted peers and imported the same way. A child
inside a pinned tree that names `noetl://<B>/…` is located on B too.
A root that names `peer/<B>/…` is different: that spelling is an
ordinary catalog name, so it resolves only if A already holds that import.
What the caller flag adds is the per-root remote pin, so the tree keeps one
answer per reference, plus home-instance resolution for bare names inside an
import, and delegate. So turning on discovery already lets roots import
from trusted peers.
```

## Trust runs both ways

Flags decide whether a server takes part. Trust decides whom it talks
to, and it is checked separately on each side.

- **B must trust A** to answer A's requests. B admits A's signed
  `catalog.resolve`, `catalog.execute` and `catalog.execution`
  through its own instance gate, so A's id must be trusted on B.
- **A must trust B** to find it. B registers with A because A is in B's
  `NOETL_CATALOG_PEERS`. A admits that registration only if B is
  trusted on A, and A looks B up in A's own registry before it calls.

So the usual setup lists B's id in A's `NOETL_INSTANCE_TRUSTED_IDS`
and A's id in B's. By default that list is the whole trust decision, and
an empty list trusts nobody.

```admonish note title="Since server v4.7.0 the allowlist of ids is not the only way in"
With `NOETL_INSTANCE_TRUST=enroll`, ids enrolled with a token are
trusted as well as the ids in `NOETL_INSTANCE_TRUSTED_IDS`
([17.1](ch17-01-instance-registry.md#enrollment-tokens-v470-server568)).
Since v4.8.1 the catalog peer lookup also skips a peer that is not
trusted now, so a revoked or stale enrolled peer gets no catalog
traffic ([17.1](ch17-01-instance-registry.md#hiding-untrusted-peers-v481-server635)).
The other instance flags from v4.5.0 to v4.8.0
(`NOETL_INSTANCE_STORE`, `NOETL_INSTANCE_PUSH`,
`NOETL_INSTANCE_PUSH_ORIGINS`, `NOETL_INSTANCE_PUSH_CONCURRENCY`)
belong to the registry and its task board, not to the remote catalog
path. They are listed in
[17.1](ch17-01-instance-registry.md#the-flags-in-one-place).
```

## The owner's allowlist fails closed

Trust answers *who* may ask. The serve allowlist answers *what* B will
run for them. It is a list of path globs, and B runs a delegated
playbook only when `NOETL_CATALOG_REMOTE_SERVE` is on **and** at least
one glob matches the path:

```text
serves(path) = REMOTE_SERVE is on  AND  some glob in REMOTE_SERVE_ALLOW matches path
```

- **Empty means nothing.** With the serve flag on and no globs, B logs
  "every peer execute is refused". Globs without the serve flag serve
  nothing either.
- **A glob is a pattern of `*` wildcards.** A glob with no `*` must
  equal the path. `xc/*` matches `xc/target`, and `*` matches any
  path. `*` also matches across `/`.
- **A `peer/…` path is never served onward.** Even if a glob would
  match it, B refuses a request whose path starts with `peer/`. B also
  never answers a resolve for a row stored under `peer/`, or for a
  credential row.
- **A refusal is 403**, "not served to peers (no
  `NOETL_CATALOG_REMOTE_SERVE_ALLOW` glob matches)". If the serve flag
  is off, the peer execute route is not mounted at all, so the request
  gets 404. A passes B's 403 back to its caller as 403.

The allowlist limits what B **runs**, not what B **shows**. The resolve
route that import uses checks the caller's trust, but not this list. A
peer that B trusts can therefore import a playbook whose path no glob
matches; it just cannot have B run it.

```admonish warning title="Prod: the registry is on and trusts nobody"
In the as-built prod manifest in `noetl/ops` at `7695b1b`
(2026-12-01), `NOETL_INSTANCE_REGISTRY=true` is set, and neither
`NOETL_INSTANCE_TRUSTED_IDS` nor `NOETL_INSTANCE_TRUST` is, so the
gate admits nobody. No `NOETL_CATALOG_CAS`, `NOETL_CATALOG_PINNING`,
`NOETL_CATALOG_DISCOVERY` or `NOETL_CATALOG_REMOTE_*` flag is set.
This is a record in a repository, not a live read of the cluster. The
latest revision of that manifest (2026-12-06) shows the same.
```

## Sources

- Flags, defaults and refusals: `noetl/server` v3.165.5,
  `src/services/catalog_remote.rs` (module docs "Flags",
  `RemoteFlags::from_lookup`, `serves`, `ensure_schema`,
  `wants_delegate`, `delegate`, `serve_execute`, `routes`),
  `src/services/catalog_peer.rs` (module docs "Flags",
  `PeerConfig::from_lookup`, `init`, `peer_resolve`,
  `answer_local`, `PeerRuntime::locate`), `src/services/catalog_cas.rs` (`CasFlags`, `resolve_execute`),
  `src/instances/mod.rs` (registry switch). `catalog_remote.rs` and
  `catalog_cas.rs` are unchanged through server v4.11.7.
- Glob matching: `noetl/server` v3.165.5
  `orchestrate-core/src/catalog.rs` `glob_match`.
- Strict reading kept for gates: `noetl/server` v4.9.0 and v4.11.7
  `src/env_flag.rs`, where these variables are classed as gates with
  `TRIM_EQ_TRUE` (registry: `EQ_TRUE`).
- Enrollment and trusted-peer filtering: `noetl/server` v4.9.0
  (`added5b`), as in 17.1.
- Kind test settings: `noetl/ops` `7695b1b`
  `ci/kind/e2e_catalog_remote_exec.sh` (`peer_env`, `env-a.json`,
  `env-b.json`).
- Prod: `noetl/ops` `7695b1b`
  `ci/manifests/noetl/server-rust-embedded-sts-prod.yaml`, and the same
  file at `7f30dee` (2026-12-06).

{{#quiz ../quizzes/ch17-04.toml}}
