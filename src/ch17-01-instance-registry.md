# Instance Identity and the Peer Registry

<span class="status status-partial">PARTIAL</span>

An **instance** is anything that runs playbooks and can prove who it
is: a laptop `noetl` CLI, an edge `noetl subscribe` daemon, or a whole
server-and-worker cluster. This section covers the key and id each
instance has, how the control plane admits a signed request, the
registry and task board built on that, and the four slices added in
server **v4.5.0 – v4.8.1**: the durable inbox, enrollment tokens, push
delivery, and hiding untrusted peers.

The badge is PARTIAL. Everything here is merged and released, but the
registry itself is off unless `NOETL_INSTANCE_REGISTRY=true`. The
durable inbox, enrollment tokens and push delivery each have their
own switch, off by default. The v4.8.1 trust filter has no switch: it
applies whenever the registry is mounted.

Code facts were checked at **`noetl/server` v4.9.0** (`added5b`),
`src/instances/{identity,gate,registry,tasks,store,enroll,mod}.rs` and
`src/services/catalog_peer.rs`. Identity and signed register/discover
first shipped in v3.156.0. The prod facts on the chapter
[opener](ch17-00-cross-instance.md) come from the dated `noetl/ops`
as-built record. The book has not checked any newer manifest for the
v4.5–v4.8 flags.

## The key and the id

| Piece | What it is | Where |
|---|---|---|
| Key | ML-DSA-87 (FIPS 204). The secret is the 32-byte seed, kept in a local file and never sent | `identity.rs` |
| Signing context | `noetl-instance/v1` (FIPS 204 domain separation) | `identity.rs` `CONTEXT` |
| Id | `ni-` + hex of the first 16 bytes of SHA-256 of the public key (32 hex characters) | `identity.rs` |
| Envelope | `{alg, public_key, payload, signature}`. `payload` is a JSON **string**, and the signature covers its exact bytes | `identity.rs` `SignedEnvelope` |

The id is self-certifying: whoever holds the key owns the id. The CLI
has a mirror of this file, and both copies carry the same test vector.

## Admission: the gate

Every signed `/api/instances/*` route is a `POST` of a signed envelope. `Gate::admit`
(`gate.rs`) checks the signature first, so nothing spends server state
on an unsigned request. Then it checks the payload header: version,
that `instance_id` matches the key, the route's purpose, the audience
(`NOETL_INSTANCE_AUDIENCE`, default `noetl`), the clock skew
(`NOETL_INSTANCE_SKEW_SECS`, default 120) and a nonce that has not been
seen. Trust is checked last, so a refusal for an untrusted id still
proves the caller holds the key.

| Refusal | Status |
|---|---|
| Bad signature, wrong audience, outside the skew, id not matching the key | 401 |
| Wrong purpose for the route, malformed header | 400 |
| Nonce already used (replay) | 409 |
| Not trusted | 403 |
| Enrolled, but the enrolled set is stale (see below) | 503 |

**Trust** has three modes (`NOETL_INSTANCE_TRUST`):

| Value | Who is trusted |
|---|---|
| unset or anything else | the ids in `NOETL_INSTANCE_TRUSTED_IDS`. An empty list trusts nobody |
| `open` | any valid signer. Development only; the server logs a warning |
| `enroll` (v4.7.0) | the allowlist **plus** ids enrolled with a token (default one use, up to 100) |

The single trust question is `Gate::is_trusted(id, now)`
(`gate.rs:170`): the static mode admits the id, or enrollment is on,
the enrolled set is fresh, and the id is in it.

## The registry and the task board

With `NOETL_INSTANCE_REGISTRY` exactly `true` (`mod.rs:148-150`), the
server mounts:

| Route | Purpose | Who may call |
|---|---|---|
| `POST /api/instances/register` | `register` (also the heartbeat) | a trusted instance |
| `POST /api/instances/deregister` | `deregister` | the instance itself |
| `POST /api/instances/discover` | `discover` | a live registered instance |
| `POST /api/instances/tasks/submit` | `task.submit` | a live registered instance |
| `POST /api/instances/inbox` | `inbox.claim`, long-polled up to 25 s | the target |
| `POST /api/instances/tasks/result` | `task.result` | the target |
| `POST /api/instances/tasks/status` | `task.status` | the submitter or the target |
| `POST /api/instances/enroll` (v4.7.0) | `enroll` | an instance holding a token |
| `GET /api/runtime/instances` | operator listing | behind the internal-token gate |

Registration is a lease. A record that stops heartbeating is no longer
live, and it is forgotten after ten TTLs (`registry.rs`). The task
board holds the handoffs: a submitted task is queued for its target,
claimed under a lease (default visibility 5 minutes), and redelivered
if the lease lapses (`tasks.rs`). This is the pull path, and it needs
no inbound connectivity on the target.

```admonish note title="Not the catalog's delegate path"
The task board is how a CLI or daemon instance picks up work. Server to
server delegation (`remote: delegate`, [17.2](ch17-02-import-vs-delegate.md))
uses the catalog peer routes instead. Push delivery below is a feature
of the task board, not a completion push for `remote: delegate`.
```

## The durable inbox (v4.5.0, server#567)

```admonish partial title="Off by default: NOETL_INSTANCE_STORE"
Unset, empty or `memory` keeps the board in memory, as before. Only
`postgres` turns this on. Any other value stops the server at start-up,
so a typo cannot quietly turn durability off (`store.rs` `store_mode`).
```

With `NOETL_INSTANCE_STORE=postgres` the board stays the in-memory
working set, but every change is written through to
**`noetl.instance_tasks`**, which the server creates at start-up like
its other `noetl.*` tables. The board is rebuilt from that table before
the routes serve (`mod.rs` `routes`). If the table cannot be prepared
or read, the server refuses to start.

How a write works (`store.rs`):

- **One row per task:** the task as JSONB and a `rev` counter. An
  upsert never replaces a higher `rev`, so out-of-order writes cannot
  roll a task back.
- **Pending, then accepted.** A submit is first written as a pending
  row, then rewritten as accepted. Only then is it acknowledged and
  claimable. No process restores a pending row. If the write fails, the
  submitter gets **503** (retryable) and the task never ran anywhere.
- **Tombstones.** A refused submit or a pruned task gets `deleted_at`,
  not a bare delete, and no upsert writes over a tombstone. Old pending
  rows (10 minutes) and tombstones (1 hour) are collected, at most 500
  rows a sweep.
- **Reconcile.** Every 15-second sweep, each process reads rows changed
  since its last read and adopts or refreshes them. This carries tasks
  across a rolling replacement.
- **Callback tokens are never stored.** A callback due across a
  restart is not sent; the submitter's poll still returns the result.

Other failed writes are kept, retried with the next write, and counted
as `noetl_instance_total{outcome="store_failed"}`.

```admonish warning title="One active writer"
The table is meant for one control-plane process at a time. While two
processes overlap, both can hand out the same queued task, so a task
can run twice in that window: the same at-least-once contract as a
lapsed lease (`store.rs` module docs). Run one replica, or drain the old
pod before the new one serves.
```

## Enrollment tokens (v4.7.0, server#568)

```admonish partial title="Off by default: NOETL_INSTANCE_TRUST=enroll"
Any other value behaves as before. With `enroll`, the server refuses to
start unless `NOETL_INTERNAL_AUTH_MODE=enforce` and
`NOETL_INTERNAL_API_TOKEN` is set (`mod.rs` `enroll_auth_ok`), because
minting a token is how an instance becomes trusted.
```

Enrollment replaces editing `NOETL_INSTANCE_TRUSTED_IDS` and restarting:

1. An operator mints a token: `POST /api/runtime/instances/enrollments`
   with `{label, ttl_secs?, uses?}`. The reply is
   `{token, label, expires_ms, uses}`. Defaults are one hour and one
   use; `ttl_secs` may be 60 seconds to 7 days, and `uses` may be 1 to
   100 (`enroll.rs`). At most 10,000 unused tokens may be outstanding.
   The token is shown once. The server keeps only its SHA-256.
2. The new instance sends `POST /api/instances/enroll`, a signed
   envelope with purpose `enroll` and body `{token}`. Every gate check
   applies except trust, so the token binds to the key that spent it and
   a captured request cannot be replayed (409).
3. The signer's id is trusted from then on, alongside the allowlist,
   and it registers as usual.

`GET /api/runtime/instances/enrolled` lists enrolled ids, and
`DELETE /api/runtime/instances/enrolled/{id}` revokes one. The three
admin routes check `NOETL_INTERNAL_API_TOKEN` as a bearer in their own
route layer, whatever the internal gate's mode. An invalid, expired or
spent token always gets the same 403.

Where enrollments live depends on the store:

| `NOETL_INSTANCE_STORE` | Tokens and enrolled ids |
|---|---|
| `postgres` | `noetl.instance_enroll_tokens` and `noetl.instance_enrolled`. A spend is one conditional `UPDATE … RETURNING`, so two redemptions of a one-use token cannot both win |
| unset / `memory` | process memory. A restart forgets them, and a token minted on one replica cannot be redeemed on another (the server logs a warning) |

A revocation is a tombstone. The server that handled the `DELETE`
stops trusting the id at once, drops its registration and fails its
waiting tasks. With the shared PostgreSQL store, other servers see it
on their next sweep (nominally 15 s). The hard ceiling is
`ENROLL_STALE_MS`, **60 s**: a server that has not re-read the enrolled
set within that long stops trusting enrolled ids altogether, and
answers them 503, until a read succeeds. Memory-mode replicas do not
share enrollments or revocations, and they never enable
`ENROLL_STALE_MS`. The static allowlist is unaffected. A revocation
also beats every token minted before it (`enroll.rs` module docs).

## Push delivery (v4.8.0, server#569)

```admonish partial title="Off by default: NOETL_INSTANCE_PUSH"
It needs `NOETL_INSTANCE_PUSH` exactly `true` **and** the endpoint's
origin in `NOETL_INSTANCE_PUSH_ORIGINS` (comma-separated
`scheme://host[:port]`). That list is empty by default, which allows
none. With push off, the register reply carries `push_token: null` and
nothing is sent.
```

An instance that registers with `reach: push` and an `endpoint` gets a
`push_token` in its register reply. It is returned only to that
instance, never in discovery. On a submit to it, the server claims the
task for it and POSTs `{"tasks": [<claim>]}` to the endpoint with
`Authorization: Bearer <push_token>` (`InstanceState::push_task`). The
instance answers through the normal signed `tasks/result` route.

Push is an accelerator, never the only path:

- A push not answered 2xx releases the claim at once, so the task goes
  straight back to the pull inbox.
- Redirects are not followed, and a disallowed origin is never
  contacted.
- `NOETL_INSTANCE_PUSH_CONCURRENCY` caps pushes in flight, server-wide:
  default **32**, clamped to 1..=1024. A submit that finds every permit
  busy is not pushed; its task waits in the inbox.
- The target's trust is checked before the claim and again just before
  the send.
- A plain `http://` origin that is not loopback is allowed, but logged
  as a warning: the bearer and payload would cross the network
  unencrypted.

With the durable inbox on, the push claim and the release are written
through like any other change.

## Hiding untrusted peers (v4.8.1, server#635)

Before v4.8.1, only admission failed closed when the enrolled set went
stale. Discovery, the operator listing and the catalog peer lookup
(`catalog_peer::{peer_endpoint, candidates}`) read the registry
directly, so an enrolled peer could stay visible, and keep receiving
catalog traffic, for up to a registry TTL after its trust lapsed.

Since v4.8.1 every registry reader filters through `gate.is_trusted`
(`mod.rs` `discovery`, which serves discover and the operator list;
`catalog_peer.rs:1024`, `:1069`). While the
enrolled set is stale, enrolled peers are hidden; statically trusted
ids stay visible. Registrations are not purged, so a peer reappears
after the next good reconcile without registering again.

## The flags in one place

| Variable | Default | Effect | Since |
|---|---|---|---|
| `NOETL_INSTANCE_REGISTRY` | off (exactly `true` enables) | mount the instance routes | v3.156.0 |
| `NOETL_INSTANCE_TRUST` | allowlist | `open` (dev only) or `enroll` | v3.156.0; `enroll` v4.7.0 |
| `NOETL_INSTANCE_TRUSTED_IDS` | empty: nobody | the static allowlist | v3.156.0 |
| `NOETL_INSTANCE_STORE` | `memory` | `postgres`: the durable inbox and durable enrollments | v4.5.0 |
| `NOETL_INSTANCE_PUSH` | off (exactly `true` enables) | push delivery | v4.8.0 |
| `NOETL_INSTANCE_PUSH_ORIGINS` | empty: none | origins a push may reach | v4.8.0 |
| `NOETL_INSTANCE_PUSH_CONCURRENCY` | 32 | pushes in flight | v4.8.0 |

These are trust and route-exposure gates. They keep their own exact
parsing: the shared boolean parse added in v4.9.0
([10.2](ch10-02-server.md#how-a-default-off-flag-is-read-v490)) does not
apply to them.

{{#quiz ../quizzes/ch17-01.toml}}
