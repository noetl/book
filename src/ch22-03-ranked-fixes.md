# The Ranked Fixes

<span class="status status-partial">PARTIAL</span>

Orchestration overhead has a small number of causes, and each one has
its own lever. A slow lookup is fixed by changing the access pattern. A
hand-off is fixed by letting the party that already holds the context
take the next action. A polling sleep is replaced by a held wait.
Repeated work is fixed by caching it, and a per-event cost by batching
it. A cold start is fixed by keeping capacity warm. And then there is
the per-step dispatch itself, fixed only by changing the unit of
dispatch or the state store. This page goes through those levers
roughly in that order, with measured results where they exist, on prod
where a lever was pulled there.

The levers come from a latency plan written on 2026-11-13. It ranks
them as Stages 0 to 5, with a benchmark harness as Stage 0b, and sets
four rules for every stage: one feature per change; off by default
behind a flag; kind first; and accepted only on a before/after
measurement with n ≥ 10 per arm, reporting p50 and p95. The stage
numbers are kept below so the plan can be read alongside the page, but
each status here is checked against the released code and the dated
prod record, not against the plan.

The page is PARTIAL because the levers are. Three (stages 0, 0b and 1)
are real and enabled on the documented production deployment. Three (2,
4 and 5) are partly built or partly enabled. One (3) is still a design.

## Status by stage

| Stage | Lever | Shipped in | Flag (default) | Prod, per the as-built record | Label |
|---|---|---|---|---|---|
| 0 claim index | fix the access pattern | server DDL since 2026-08-30 | none | applied by hand 2026-11-15 | REAL |
| 0b benchmark harness | measure each segment | `noetl/ops` `ci/kind/latency/` | none | run against prod from 2026-11-15 | REAL |
| 1 worker self-drive | remove a hand-off | server v3.162.0, worker v6.16.0 | `NOETL_SERVER_ADVANCE_API`, `NOETL_WORKER_LOCAL_DRIVE` (false) | on since 2026-11-15 | REAL (off by default) |
| 2 push, not poll | replace a sleep, free the slot | server v3.163.0, tools v4.7.0, worker v6.17.0 | `NOETL_EXECUTION_WAIT`, `NOETL_PLAYBOOK_AWAIT_PARK`, `NOETL_CATALOG_REMOTE_PUSH` (false) | wait and park on since 2026-11-15; remote push off | PARTIAL |
| 3 EHDB as state | change the state store | — | — | not enabled | TARGET |
| 4 WASM fusion | cache and batch per-event work; fuse segments | ingest and lifecycle slices only: server v3.163.1–v3.165.1, worker v6.18.0–v6.19.0 | see below | slices on; fused segments not built | PARTIAL |
| 5 warm pools | keep capacity warm | manifests only | none | user-pool floor and auth pool deployed; system-pool autoscaler deferred | PARTIAL |

"REAL (off by default)" means the code is released and runs on the
documented deployment, but a fresh install does not get it until it sets
the flags. That meets the book's definition of REAL ("enabled in a
documented deployment"), and the default still matters for anyone
running their own cluster.

## The instrument comes first: a segment-level harness

None of the levers below could be judged without an instrument that
splits a step into its parts. The harness (Stage 0b) builds an isolated
kind stack running prod's dispatch path. It runs fixed playbooks
(`bench/seq10_noop`, `bench/seq10_py`, `bench/await3`, `bench/toollist`,
plus an auth arm) and reports per-segment p50 and p95 from event
timestamps ([22.1](ch22-01-where-time-goes.md#the-same-segments-after-the-fixes)).
A prod variant, with the bench playbooks registered on prod, produced
every prod figure in this chapter. The harness also settled one item in
the plan without new code: the plan asked for in-process tool-list
batching, and it already existed, because a step's ordered tool list is
one `task_sequence` command (`bench/toollist`).

## Fix the access pattern before counting round trips: the claim index

The claim resolves a command by `event_id` alone. `noetl.command` is
hash-partitioned on `execution_id`, and without `idx_command_event_id`
every lookup scanned all 16 partitions
([22.2](ch22-02-postgres-vs-ehdb.md)). Server v3.165.5's DDL creates
the index. On prod it was applied on 2026-11-15, as the table owner,
with `CREATE INDEX CONCURRENTLY` on each partition. It took 37 s and
needed no privilege change (Stage 0).

| Measured on prod, 2026-11-15 | Before | After | Note |
|---|---|---|---|
| claim lookup | 72.6 / 91.2 / 105.9 ms, 77,769 buffers | 0.25 ms, 33 buffers | three runs before, one after |
| `seq10_noop` orchestration per step, p50 | 712 ms | 397 ms | rollout record, n = 12 |
| `seq10_noop` wall, p50 | 10.41 s | 6.14 s | rollout record, n = 12 |

The plan ranked this fix "do now" because it was cheap, and expected
"roughly 1–5 % of a turn". It was the largest single per-step gain on
the page ([22.4](ch22-04-measuring-honestly.md#estimates-are-not-results)).
The lesson generalizes: a wrong query plan can cost more than all the
correct round trips around it, and an estimate built from round-trip
times will not show it.

## Remove a hand-off: the worker drives its own next step

On the default path, deciding the next step is itself a dispatched
command, so every step pays two dispatch-and-claim round trips. Letting
the worker that finished a step run the drive locally removes one of
them (Stage 1). The mechanism is described in
[22.1](ch22-01-where-time-goes.md#prods-path-since-2026-11-15-the-worker-drives-itself).

| Measured on prod, 2026-11-15, p50 / p95 | Flags off | Local drive on |
|---|---|---|
| `seq10_noop` orchestration per step | 343 / 627 ms | 200 / 401 ms |
| `drive` segment | 221 ms | 71 ms |
| `seq10_noop` wall (n = 12) | 4.97 / 6.75 s | 3.06 / 4.05 s |
| travel planner turn | 11.52 s (n = 4) | 9.26 s (n = 5) |

Moving work onto a new party moves that party's cold starts and failure
modes with it. The rollout exposed two stalls, both fixed the same day.
A fresh local-drive pod compiled `system/orchestrate` on its first
drive, 4.75 s. `NOETL_WARM_ORCHESTRATE_PLUGIN` warms it at boot, and
since worker v6.18.0 it does so by default on a local-drive pod. And a
completion claimed for local drive by a pod that then exited waited for
the claim to lapse. Server v3.163.1 added a sweeper, on by default with
the advance API. On kind pod churn the stalls went from 11/400 to 0/400.

## Replace polling with a held wait, and free the slot

An awaited child playbook used to be noticed by polling. The parent
slept `poll_interval` between checks and held its worker slot the whole
time. That costs latency on every hop, and on a small pool it lets
parents hold every slot while their children wait for one. The lever
(Stage 2, "push, not poll" in the plan) has three parts, released in server v3.163.0, tools
v4.7.0 and worker v6.17.0, all default off:

- **Wait** (`NOETL_EXECUTION_WAIT`, server and worker): the awaiting
  tool long-polls `GET /api/executions/{id}/wait` instead of sleeping
  `poll_interval`.
- **Park** (`NOETL_PLAYBOOK_AWAIT_PARK`, server and worker): the parent
  step gives up its slot. The server records the park in
  `noetl.execution_await_park` and resumes the step with the child's
  result. The entry step is never parked.
- **Remote push** (`NOETL_CATALOG_REMOTE_PUSH`, server): for
  cross-instance delegation ([Chapter 17](ch17-00-cross-instance.md)).
  It is **off on prod**, which has no cross-instance calls configured.

Wait and park have been on in prod since 2026-11-15. They were rolled
back once that day, at 08:57Z, over next-step stalls that controls
showed were not theirs, and re-enabled at 10:05Z. Both require
`NOETL_STATE_BUILDER=offserver`.

| Measured on prod, 2026-11-15, interleaved A/B, p50 / p95 | Local drive only | + wait and park |
|---|---|---|
| awaited child hop (n = 60) | 2.71 / 9.66 s | 0.96 / 2.08 s |
| `await3` wall (n = 20) | 11.9 / 33.4 s | 6.2 / 8.4 s |
| travel planner turn (n = 30) | 13.5 / 32.3 s | 11.1 / 21.6 s |

On kind, six awaiting parents on a four-slot pool deadlocked until
timeout with the flags off (4 of 6 failed in each rep). With park on,
6 of 6 completed (MEASURED, kind, 2026-11-14, two reps). Per-step cost
did not change. That was expected: this lever targets hops, not steps.

## Cache repeated work and batch per-event costs

Once workers drove themselves, two kinds of cost stood out. Some were
repeated work paid on every step's drive and apply: resolving a WASM
module and re-parsing the playbook. Others were paid on every event:
looking up the execution's catalog id, one acknowledged bus append per
row, and one ingest request per lifecycle event. These shipped under the plan's Stage 4 as small, separately flagged slices.
Each is on in prod per the as-built record:

| Change | Release | Flag (default) | Prod since | Measured effect (prod) |
|---|---|---|---|---|
| cache a WASM module's digest for a TTL | worker v6.18.0 | `NOETL_WASM_RESOLVE_TTL_MS` (0 = off) | 2026-11-15, set to 30000 | `drive` 65.7 → 34.3 ms p50 |
| `catalog_id` from the in-memory descriptor | server v3.163.3 | `NOETL_INGEST_CATALOG_FROM_DESCRIPTOR` (false) | 2026-11-16 | 14.56 → 0.04 ms per event |
| reuse the parsed playbook on drive and apply | server v3.163.3 | `NOETL_PLAYBOOK_PARSE_CACHE` (false) | 2026-11-16 | local-drive `apply` 171.5 → 109.0 ms |
| `step.enter` and `command.issued` in one publish burst | server v3.164.0 | `NOETL_EVENT_PUBLISH_BATCH` (false) | 2026-11-17 | publish time −21 %; wall p50 within noise, p95 better on every arm |
| one request for `call.done` + `command.completed` | server v3.165.0, worker v6.19.0 | `NOETL_WORKER_FUSE_LIFECYCLE` (false) | 2026-11-17 | one critical-path write fewer per step; wall p50 mixed |

The caches paid off clearly. Together, the two 2026-11-16 flags took
`seq10_noop` orchestration per step from 181 to 145 ms, and its wall
time from 3.46 to 2.39 s (p50, MEASURED, prod; the record does not
state n).

The two batching changes helped only under some conditions. The publish
batch cut server publish time and improved p95 on every arm, but its
effect on p50 wall time stayed within noise. Lifecycle fusion removes
one write from the critical path, but it applies only to a step with
exactly one in-process tool, no `cases`, no sink, no task-sequence verb
and a success. Everything else keeps per-event writes, and the measured
wall p50 was mixed.

## Keep capacity warm, where the cold start is real

Cold starts were the plan's Stage 5. It was measured, then mostly left
alone. The record shows:

- **DEPLOYED:** the user pool has a KEDA floor of 2 replicas (8 slots),
  so the first step of a burst does not wait for a scale-out.
- **REAL:** since worker v6.18.0 the boot warm-up runs before the worker
  starts claiming, so a new pod does not compile WASM on a user's first
  step.
- **MEASURED, prod, 2026-11-16:** the "60–90 s node wait" the plan
  assumed did not appear. A 16-pod burst scheduled within 0–9 s by
  preempting Autopilot's balloon pods, and new worker pods were ready
  17–23 s after creation.
- **DEPLOYED 2026-11-16:** a dedicated auth worker pool (2 fixed
  replicas). The server routes `api_integration/auth0/*` executions to
  it with `NOETL_POOL_ROUTES` (server v3.164.0, default empty). Under a
  concurrent shared-pool load, the auth fallback stayed at a 7.62 s max
  against its 15 s budget.
- **Deferred by the owner, 2026-11-16:** autoscaling the system pool,
  which stays at 1 + 1 fixed replicas. It would change who builds state,
  so it is a topology decision, not a latency tweak.
- **TARGET:** scale-to-zero on cost pools.

## What did not pay off: serving hot-path reads from memory

Not every plausible lever helps. On 2026-11-15 a related probe for the
state-store design ran `NOETL_EVENT_READ_PATH=audit_only`, an existing
option that serves hot-path reads from memory. It was *worse* on every
kind arm, so prod stays on `event_scan`. The narrower lever, serving
`catalog_id` from the in-memory descriptor (above), took that read off
ingest instead. A targeted cache on one hot read beat a general change
of read path.

## What is not built: a new state store and fused segments

The two levers expected to cut deepest are still designs.

**EHDB as the state substrate** (Stage 3) is TARGET. Its design is not
yet accepted, and none of the flags the plan names for it exists in
server v3.165.5 or worker v6.19.2. What it could still gain on prod is
discussed in [22.2](ch22-02-postgres-vs-ehdb.md).

**Fused deterministic segments**, the plan's actual Stage 4, are not
built either. The design is one command per **deterministic segment**:
a run of pure steps executed by compiled WASM in one go, with pure child
playbooks inlined as function calls. It would change the unit of
dispatch from a step to a segment, which no per-event cache can do. The
plan names four flags for it, and none exists in the code at server
v3.165.5 or worker v6.19.2. What shipped in Stage 4's name is only the
per-event slices above.

## The worked example

The plan's example is the 2026-11-02 concierge turn: p50 8.69 s, with
1.84 s of tools over 7 steps. At ~0.25 s per step it would take
1.84 + 7 × 0.25 ≈ **3.6 s**. Fusing the three post-reply logging steps
as well would bring it to ~**3.1 s**. Both figures are **TARGET
arithmetic**. That turn has not been re-measured since the fixes in any
source this chapter could read (NOT_YET_MEASURED). The fix measured
closest to it is the prod **travel planner turn**: 11.52 s p50 (n = 4)
on 2026-11-15 with flags off, and 7.6 s p50 (n = 10) on 2026-11-16 after
the two 2026-11-16 cache flags. Those are different days and different
n, and a different playbook from the plan's example. Read them as a
direction, not a ratio.

```admonish warning title="Do not quote a stage's 'expected' column"
The plan's per-stage "expected" figures (~0.9 s after Stage 0,
~0.15–0.3 s after Stage 1, ~0.1–0.25 s after Stage 3, < 10 ms per fused
step) are TARGET. Stages 0 and 1 have measured results, above. Use those.
Stages 3 and the fused part of 4 have none.
```

## Sources

- Plan: `noetl/ai-meta` `docs/rfc/latency-reduction-plan.md`
  (2026-11-13; "one feature per PR" in its own wording). Its stages are
  tracked as ai-meta issues: Stage 0 #283 (closed 2026-11-15), Stage 0b
  #557 (closed 2026-11-14), Stage 1 #558 (closed 2026-11-14), Stage 2
  #559 (closed 2026-11-14), Stage 3 #560 (open; design in RFC PR #355,
  not yet accepted), Stage 4 #561 (open), Stage 5 #562 (open). Issue
  states were read on 2026-12-04.
- First releases by tag diff: server v3.162.0, v3.163.0, v3.163.1,
  v3.163.3, v3.164.0, v3.165.0; worker v6.16.0–v6.19.0; tools v4.7.0.
  Flag defaults checked at server v3.165.5, worker v6.19.2 and tools
  v4.7.3.
- Prod state and every prod figure: the `noetl/ops` as-built record at
  `7695b1b` (prod manifests, image ledger and the rollout log
  `ci/manifests/noetl/latency-prod/README.md`).
- Claim index: server v3.165.5 `db/ddl/postgres/schema_ddl.sql:1099-1107`.
  The before/after lookup timings (three runs before, one after) and the
  hand-applied rollout are recorded on ai-meta #283.
- Harness: `noetl/ops` #381 (`12aa4b4`). It lives at `ci/kind/latency/`,
  not under ai-meta `playbooks/latency-bench/` as the plan proposed. The
  tool-list finding is recorded on ai-meta #557.
- Boot warm-up default on local-drive pods: worker `src/worker.rs:1214-1240`.
- Wait and park: tools v4.7.3 `src/tools/playbook.rs:265-272, 546-604`;
  server `src/services/await_park.rs`. The `offserver` state-builder
  requirement is tracked as ai-meta #570 (open). The stall controls and
  the 2026-11-15 rollback are recorded on ai-meta #559.
- Per-event slices: recorded on ai-meta #561. Lifecycle-fusion
  eligibility: worker `src/executor/command.rs:4113-4128`.
- Warm pools: recorded on ai-meta #562.

{{#quiz ../quizzes/ch22-03.toml}}
