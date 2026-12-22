# Postgres vs EHDB on the Hot Path

<span class="status status-real">REAL</span>

"Is Postgres the bottleneck?" is the first question people ask about
NoETL latency. The honest answer has changed over time. This page answers
it from the code: what one step reads and writes, and in which store,
using server v3.165.5 and the prod settings in the `noetl/ops` as-built
record at `7695b1b`.

## Who stores what today

| Store | Role on a step's path | Source |
|---|---|---|
| **EHDB command bus** | carries each issued command to the pool's workers; a claim coordinator hands it out | `NOETL_COMMAND_BUS=ehdb` in the prod server manifest; [13.4](ch13-04-two-buses.md) |
| **EHDB events feed** | carries every event; the off-server state builder and the materializer read it | `NOETL_EVENT_INGEST_PUBLISH_ONLY=true` in the prod manifest |
| **EHDB event-log tier** | a mirror of each event, compared with Postgres by a parity check | server `src/handlers/ehdb_eventlog_mirror_queue.rs` |
| **Postgres `noetl.command`** | the command queue: one row per issued command, written synchronously; the claim reads and updates it | server `src/handlers/events.rs:1113-1440`, `src/handlers/event_write.rs` |
| **Postgres `noetl.event`** | the durable event log; on prod it is written by the materializer, not by the request | server `src/event_bus.rs:10-16` |

EHDB replaced NATS on the command bus on 2026-07-27.
EHDB is not yet the authoritative state store. That is
[Chapter 14](ch14-00-ehdb-state-substrate.md), TARGET.

## One step, store by store

With prod's flags, these are the steps the server takes for one step,
in order:

| Operation | Store | On the request path? |
|---|---|---|
| ingest `call.done`, `command.completed` (one request with lifecycle fusion) | EHDB events feed: one acknowledged append per row | yes |
| ingest: the execution's `catalog_id` | in-memory descriptor on prod since 2026-11-16; otherwise a `noetl.event` read | prod: no; default: yes |
| write the event to `noetl.event` | Postgres, by the materializer on the system pool | **no** on prod (`NOETL_EVENT_INGEST_PUBLISH_ONLY=true`); yes by default |
| mirror the event to the EHDB tier | EHDB | prod: **yes, inline** since 2026-11-30 (see below) |
| drive: build state | the off-server builder's index, fed by the EHDB feed; under local drive, the event tail the server hands to the worker | no Postgres read |
| apply: `step.enter`, `command.issued` | EHDB feed and command bus; Postgres `noetl.command` row | yes |
| claim | Postgres: resolve the command by `event_id`, then read it, check terminal and cancelled, take an advisory lock, record the claim; publish `command.claimed` after commit | yes |
| `command.started` | EHDB feed | yes |

Three things on this list surprise most readers:

1. **On prod, the server writes no `noetl.event` row itself.** Under
   `NOETL_EVENT_INGEST_PUBLISH_ONLY=true`, ingest publishes the row to
   the EHDB events feed. The worker-side materializer is the only writer
   of `noetl.event`. The flag defaults to false, so a fresh install
   inserts the row synchronously.
2. **The drive does not read `noetl.event`.** With
   `NOETL_STATE_BUILDER=offserver` (prod; the default is `server`), the
   drive's state is built from the EHDB feed. The assumption that it
   reads Postgres was corrected in June 2026.
3. **The claim is still Postgres, and it was the expensive part.** The
   claim resolves a command by `event_id` alone. `noetl.command` is
   hash-partitioned on `execution_id` into 16 partitions, and before
   `idx_command_event_id` every index led with `execution_id`, so each
   lookup scanned every partition. Server v3.165.5's schema creates the
   index, and the server's DDL has carried it since 2026-08-30. Prod's
   table is older than that, and the application role does not own it,
   so the index was applied by hand, as the table owner, on 2026-11-15.

## How big is the Postgres share?

The figure in circulation is "raw Postgres is ~10–15 % of a step". Here
is where it comes from. One round trip from the server pod to Cloud SQL
measured **13–20 ms** (MEASURED, prod, 2026-09-03). The design
then assumed "roughly 5–10 such calls" per step and divided by 0.95 s.
That makes **~10–15 % GUIDANCE arithmetic**, not a measured share: the
call count was estimated, never counted.

The later prod measurements show where it falls short:

- **The access pattern mattered more than the round trips.** Adding the
  claim index alone took `bench/seq10_noop` from 712 to 397 ms of
  orchestration per step and from 10.41 to 6.14 s of wall time (p50,
  MEASURED, prod, 2026-11-15, n = 12). That is 315 ms, ~44 % of the
  per-step overhead, from one Postgres index. The plan had expected
  "roughly 1–5 % of a turn".
- **A second Postgres read was on every ingest.** Each event paid a
  `catalog_id` read of `noetl.event`: 12.6–14.6 ms mean on prod, and 76k
  lookups against 8.5k written events because drive meta-events paid it
  too. `NOETL_INGEST_CATALOG_FROM_DESCRIPTOR` (server v3.163.3, default
  false, on in prod since 2026-11-16) serves it from memory: 14.56 →
  0.04 ms per event (MEASURED, prod server metrics, 2026-11-16).
- **EHDB appends are not free either.** Each event publish was one
  acknowledged append, 11–14 ms (12.53 ms for a single row, MEASURED,
  prod, 2026-11-16). `NOETL_EVENT_PUBLISH_BATCH` (server v3.164.0, on
  in prod since 2026-11-17) sends a step's `step.enter` and
  `command.issued` rows as one burst: 6.59 ms for the burst (MEASURED,
  same record). Under load, the per-row publish rose to 35 ms, and the
  record calls the bus writer "the contended resource".

So the useful answer is not a percentage. Postgres was a large share
when a query plan was wrong, and the fix was an index. Raw round trips
remain on the claim and command path. Nobody has measured their current
share after the fixes (NOT_YET_MEASURED). The other costs belong to the
orchestration pattern, and EHDB as a store cannot remove them: hand-offs,
per-event ingest, polling and cold starts.

## One setting changed after the measurements

On 2026-11-30 prod set `NOETL_EHDB_EVENTLOG_MIRROR_ASYNC=false`. The
ops record calls it an owner-approved stopgap for a prod alert flood in
EHDB that is still open. With the flag off, the mirror runs inline: "an
event is in the tier before `emit_events` returns", and the default for
the flag is off. Every prod figure on
this page and in [22.1](ch22-01-where-time-goes.md) was taken before that
change, while the mirror was queued. What the inline mirror costs per
step on prod is NOT_YET_MEASURED.

```admonish info title="What EHDB would change, and what it would not"
The TARGET design makes the execution's EHDB partition authoritative.
That removes the Postgres event write and serves chain reads per
execution. On prod the event write is already off the request path, so
the remaining gain is mostly the post-roll replay stall and the
reconcile tail. The design's own estimate of
**~0.05–0.15 s per step** is TARGET and predates the fixes in
[22.3](ch22-03-ranked-fixes.md). It does not remove the hand-offs, the
claim round trip or the per-event ingest.
```

## Sources

- Code: server v3.165.5. Publish-only ingest: `src/event_bus.rs:10-16`,
  `src/handlers/event_write.rs:1-29`. Claim index:
  `db/ddl/postgres/schema_ddl.sql:1099-1107`. Inline mirror:
  `src/config/app.rs:980-984` (the quoted phrase) and
  `src/handlers/ehdb_eventlog_mirror_queue.rs:70-84` (the default).
- Prod settings and figures: the `noetl/ops` as-built record at
  `7695b1b` (prod server manifest and rollout log).
- Design RFC: `noetl/ai-meta` `docs/rfc/bot-fleets-vs-shared-account-vm.md`
  §7.0 is the source of the "~10–15 %" arithmetic; §7.0.4 gives the
  NATS-to-EHDB date and the costs EHDB as a store cannot remove.
- The off-server state-builder correction of June 2026: ai-meta #156.
- Hand-applied claim index on prod: ai-meta #283. Round-trip timing of
  2026-09-03: ai-meta #319. Ingest and publish figures of 2026-11-16 and
  the "contended resource" note: ai-meta #561.
- The alert flood behind the 2026-11-30 change: noetl/ehdb#444 (open).
- EHDB as the state store: design (and its ~0.05–0.15 s per step
  estimate) in ai-meta RFC PR #355, tracked as ai-meta #560.

{{#quiz ../quizzes/ch22-02.toml}}
