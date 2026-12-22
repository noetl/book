# Where a Step's Time Goes

<span class="status status-real">REAL</span>

A step is not one event. It is a chain of hand-offs between a worker, the
server, the command bus and whoever decides what runs next. This page
lays out that chain twice: as a fresh install runs it, and as the
documented production deployment has run it since 2026-11-15. Then it
puts the measured times on each link.

## The default path: two hand-offs per step

With every latency flag at its default (server v3.165.5, worker
v6.19.2), the next step is decided by a **drive pass**, and the drive
pass is itself a command. `NOETL_ORCHESTRATE_PLUGIN_DRIVE` defaults to
true: each drive runs as the `__orchestrate__` WASM command on the system
pool ([10.2](ch10-02-server.md)).

```text
 user worker A          server                     system worker       user worker B
 ─────────────          ──────                     ─────────────       ─────────────
 tool finishes
 call.done ──────────►  ingest
 command.completed ──►  ingest, trigger a drive
                        issue __orchestrate__ ───► claim it            (hand-off 1)
                                                   build state, run
                                                   system/orchestrate
                        ◄── call.done (result) ──
                        apply: step.enter,
                        command.issued ─────────────────────────────►  claim it
                                                                       (hand-off 2)
                                                                       command.started
                                                                       tool runs ...
```

Every step pays two dispatch-and-claim round trips: one to get the
decision made and one to get the decision carried out. The latency plan
calls this "the drive is itself a dispatched command".

## Prod's path since 2026-11-15: the worker drives itself

Worker v6.16.0 and server v3.162.0 added **worker-local drive**. It
works only when both sides opt in: `NOETL_WORKER_LOCAL_DRIVE` on the
worker and `NOETL_SERVER_ADVANCE_API` on the server. Both default to
false. The worker that finishes a step runs the
drive in its own WASM host and, if the next command is for its own pool,
claims it and runs it on the same slot:

```text
 user worker A                                 server
 ─────────────                                 ──────
 tool finishes
 call.done + command.completed ──────────────► ingest; header x-noetl-local-drive
   (one request when lifecycle fusion is on)     suppresses the system-pool trigger
 POST /api/executions/{id}/advance  begin ───► same drive input the system pool
                                    ◄──────────   would get, plus the event tail
 build state, run system/orchestrate locally
 POST .../advance  apply ───────────────────► step.enter, command.issued
                    ◄─────────────────────────  the issued commands
 claim the same-pool command (normal claim endpoint)
 command.started, tool runs ...
```

Every refusal falls back to the default path. That includes a flag-off
server (404 on `begin`), an incomplete event tail, a WASM error and a pool
with fewer free slots than `NOETL_LOCAL_DRIVE_MIN_FREE_SLOTS` (default 1).
A refusal costs one extra round trip. It also needs prod's topology:
the server's `begin` falls back unless `NOETL_STATE_BUILDER=offserver`.
The default for that flag is `server`.

The as-built record sets both flags on prod, in the server StatefulSet
manifest and in the user-pool and auth-pool worker manifests. The
rollout log dates the change to 2026-11-15, 08:19Z and 08:20Z. In the
first 14 minutes, 806 of 976 applied drives were local (prod server
metrics, as recorded in the rollout log).

```admonish note title="Which path is yours?"
On a fresh install, or any cluster that has not set both flags, you get
the two-hand-off path. On the documented production deployment you get
the one-hand-off path. A number measured on one does not describe the
other.
```

## The 2026-11-02 decomposition

This is the measurement the plan was built on. It is a ranch concierge
turn of 7 steps on prod (server v3.147.0), with p50 **8.69 s** and
**1.84 s** of tool time, n = 4 (MEASURED, 2026-11-02, from an
application repository's latency session).

| Segment | p50 | What is in it | Label |
|---|---|---|---|
| `command.completed` → `command.issued` | ~0.46 s | ingest of the completion, hand-off 1 (the drive as a system-pool command), state, WASM, apply | MEASURED |
| `command.issued` → `command.claimed` | ~0.33 s | bus delivery, the claim round trip, the `noetl.command` lookup | MEASURED |
| reporting (`started`, `call.done`, `completed`) | ~0.16 s | three ingest calls | remainder: 0.95 − 0.46 − 0.33, not measured on its own |
| **orchestration per step** | **~0.95 s** | (8.69 − 1.84) ÷ 7 ≈ 0.98 s | MEASURED |

The design maps each segment to a mechanism by reading the code path.
The times themselves come from event timestamps. One mapping turned out
wrong. The original estimate put the `noetl.command` lookup at
~54 ms. On 2026-11-15 the same lookup on prod measured **72.6, 91.2
and 105.9 ms** and touched 77,769 buffers, a parallel sequential scan
of all 16 partitions. The claim handler runs that lookup twice per
claim, and on the default path a step makes two claims.

## The same segments after the fixes

The latency harness splits each step into named segments from event
timestamps:

| Segment | From → to |
|---|---|
| `drive` | `command.completed` of the previous step → `step.enter` |
| `issue` | `step.enter` → `command.issued` |
| `pickup` | `command.issued` → `command.claimed` |
| `start`, `tool`, `report` | claimed → started → `call.done` → `command.completed` |
| `overhead` | the step's wall time minus its tool time |

Run against prod with `bench/seq10_noop`, a playbook of ten trivial
steps, it gives this per-step picture (all MEASURED, prod, p50, from the
rollout record):

| Date, state | `drive` | `pickup` | overhead per step |
|---|---|---|---|
| 2026-11-15, before any fix (server v3.161.2, worker 6.12.0) | — | — | 712 ms (n = 12) |
| 2026-11-15, + claim index + new images, flags off | 221 ms | — | 343 ms (n = 12) |
| 2026-11-15, + worker-local drive | 71 ms | — | 200 ms (n = 12) |
| 2026-11-15, + WASM resolve cache (worker 6.18.0) | 34 ms | ~105 ms | 182 ms |
| 2026-11-16, + catalog id from descriptor + parse cache | — | — | 145 ms |

After the 2026-11-15 changes, the record breaks the rest of a step down
as: `start` 11 ms and `report` 14 ms. The ~105 ms `pickup` was mostly
server-side event ingest inside `apply`, ~30 ms per event across about
three events (MEASURED, prod, 2026-11-15). The
2026-11-16 fixes removed one of those per-event costs
([22.2](ch22-02-postgres-vs-ehdb.md)).

## A hop is a whole execution

An awaited `kind: playbook` child pays its own steps, an `/api/execute`
submit, and the time the parent takes to notice the child has finished.
That last term used to be a sleep: the tool polls every `poll_interval`
seconds, default 2, minimum 1.
With `NOETL_EXECUTION_WAIT` on, the tool instead waits on
`GET /api/executions/{id}/wait`, which returns when the child's terminal
row is written. Prod enabled it on 2026-11-15.

| Awaited child hop, prod, p50 | Value | Label |
|---|---|---|
| 2026-08, planner | ~9–15 s | MEASURED (resource model) |
| 2026-11-15, before any fix | 2468 ms (n = 30) | MEASURED (rollout record) |
| 2026-11-15, + worker-local drive | 2364 ms (n = 30) | MEASURED |
| 2026-11-15, + `/wait` and park | 1024 ms (n = 30) | MEASURED |
| 2026-11-16, + ingest fixes | 0.83 s | MEASURED (n not stated) |

## Under load the per-step figures do not hold

Every figure above is serial or lightly loaded. Prod has a
**concurrency cliff**, unresolved (open as of 2026-12-04). At 4 concurrent executions,
`bench/seq10_noop` ran at its baseline: p50 3.20 s, p95 4.29 s. At 8 it
took **13.95 s and 21.9 s** p50 in two runs, 4–17× slower, and a real
planner turn took 54 s against 9–12 s quiet (MEASURED, prod, 2026-11-17
and 2026-11-18). The tool itself took ~11 ms per step. The time went to
`pickup`, `start` and `drive`.

The leading suspect is the event-log mirror's serial drain: at C = 8 its
queue fills and emits block for up to 5 s, then mirror inline. That cause
is a hypothesis, not yet proven. Two flags were ruled out by an
interleaved A/B. The resource model's own gap list still
includes "sustained executions per second on prod" (NOT_YET_MEASURED).

```admonish tip title="What to take from this page"
Count steps and hops, then pick the per-step figure that matches your
path (default or local drive), your build and your load. Quote it with
its date, n and instrument.
```

## Sources

- Default path: `NOETL_ORCHESTRATE_PLUGIN_DRIVE` at server v3.165.5. The
  quoted phrase is from `noetl/ai-meta`
  `docs/rfc/latency-reduction-plan.md`, Stage 1, "Today (REAL)".
- Worker-local drive: tracked as ai-meta #558. Flag defaults: worker
  v6.19.2 `src/local_drive.rs:36-45`, server v3.165.5
  `src/config/app.rs:108-126`; fallback behaviour: worker
  `src/local_drive.rs:1-31` and server `src/handlers/advance.rs`;
  `NOETL_STATE_BUILDER` default: server `src/config/app.rs:418-442`.
- Prod flags and dates: the `noetl/ops` as-built record at `7695b1b`
  (server StatefulSet and user-pool and auth-pool worker manifests) and
  its rollout log `ci/manifests/noetl/latency-prod/README.md`, which is
  also the source of every 2026-11-15/16 prod figure on this page.
- 2026-11-02 decomposition: reported in ai-meta
  `docs/rfc/bot-fleets-vs-shared-account-vm.md` §7.0.1. The 2026-11-15
  lookup timings are recorded on ai-meta #283; the twice-per-claim
  lookup is in server `src/handlers/events.rs:1113-1180`.
- Harness: `noetl/ops` `ci/kind/latency/`, tracked as ai-meta #557. The
  per-event ingest breakdown of `pickup` is recorded on ai-meta #561.
- Polling interval: tools v4.7.3 `src/tools/playbook.rs:546`.
- Concurrency cliff: ai-meta #589 (open), which also records the
  mirror-drain hypothesis and the two flags ruled out.

{{#quiz ../quizzes/ch22-01.toml}}
