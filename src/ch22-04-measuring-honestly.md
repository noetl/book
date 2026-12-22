# Measuring Honestly

<span class="status status-real">REAL</span>

Latency numbers spread. A figure goes into a chat, then into an RFC,
then into a model file, and by the time someone quotes it nobody
remembers which playbook, which build or how many runs it came from.
This chapter's own sources show every failure in this section at least
once. The rules below are the ones the NoETL latency work ended up
following, both in the latency plan's rules for every stage and in the
benchmark harness.

## Rule 1: a number is a sentence, not a value

A quotable figure names:

- **what** was measured (orchestration per step, wall clock, one segment);
- **the instrument** (which playbook or turn);
- **where** (prod, kind, a laptop) and **which build**;
- **when** (a date, because the system changes weekly);
- **n**, plus p50 and p95 where you have them;
- **the label** (MEASURED, DEFAULT, GUIDANCE, TARGET, NOT_YET_MEASURED;
  see [21.1](ch21-01-labels.md)).

"~0.95 s per step" is a value. "~0.95 s orchestration per step, ranch
concierge turn, prod, server v3.147.0, 2026-11-02, n = 4, p50" is a
sentence. Only the sentence survives the next release.

## Rule 2: compare like with like

These are all real prod measurements, and none of them can be
subtracted from another:

| Figure | Instrument | Date | Why not comparable |
|---|---|---|---|
| ~4.5 s per step | travel planner turn | 2026-08 | a different build (before the mirror and stall fixes), a different playbook |
| ~0.95 s per step | concierge turn, 7 steps, n = 4 | 2026-11-02 | real tools (a model call, a database) in the steps |
| 712 ms per step | `bench/seq10_noop`, n = 12 | 2026-11-15 | trivial steps; no tool-side contention |
| 145 ms per step | `bench/seq10_noop` | 2026-11-16 | the same instrument, but n is not stated |

Reading the table as "the fixes cut overhead from 0.95 s to 145 ms"
mixes two instruments. The supported statement is narrower:
**`bench/seq10_noop` on prod went from 712 to 145 ms of orchestration per
step between 2026-11-15 and 2026-11-16** (p50). The concierge turn was
never re-measured.

The prod rollout followed this rule step by step. Each column of its
table is one cumulative change, measured the same day with the same
bench playbooks.

## Rule 3: baseline in the same period, ideally interleaved

Prod load, host noise and other tenants change hour to hour. A
"before" from last week is not a baseline. The rollout used two
defences:

- **A same-day baseline** before each change.
- **Interleaved A/B**: on, off, on, off, in blocks, with exactly one
  variable changed between arms. Wait and park were judged on two reps
  per side (n = 60 hops). The publish-batch flag was judged on 3 blocks
  per side, 102 executions each.

Interleaving is what showed that the next-step stalls after the
2026-11-15 enable were **not** caused by the flag under test. A flags-off
control had them too (3 of 30 turns), and every stall sat near a pod
restart or a scale event. Without the control, a working
fix would have stayed rolled back.

## Rule 4: use an instrument that can see the fix

A fix can be real and still invisible to the instrument you picked:

- **The travel turn could not see push-not-poll.** Its one awaited
  child already returned in ~0.5 s, so Stage 2 did not move it. The
  `await3` arm and the awaited-hop segment could.
- **Kind could not see the ingest fixes.** Kind's catalog lookup is
  sub-millisecond on a local database, so the A/B was flat. The fix was
  judged on prod's per-event phase metrics instead.
- **Wall time could not see the publish batch.** p50 moved within
  block-to-block spread. The server's publish time (−21 %) and the p95
  (better on every arm) could.
- **Kind idle is not prod.** The kind baseline was ~35 ms per step
  against prod's hundreds (MEASURED, kind, 2026-11-14, n = 20 per rep).
  On kind, stages were judged by their *relative* effect
  on the segment they target, never by absolute numbers.

When the effect hides in the noise of the end-to-end figure, measure the
segment the fix targets and say that is what you measured.

## Rule 5: prove the fast path was taken

A flag-gated fast path that silently falls back measures as "no
change", or worse, as a win from something else. Worker-local drive
counts each outcome in `noetl_worker_local_drive_total{outcome}`
(worker v6.19.2). The prod record shows 806 of 976
applied drives local in the first 14 minutes, and 22
`fallback_in_flight`. Lifecycle fusion counted 115 fused writes on kind
and exactly 10 per-event fallbacks, the number its multi-tool test steps
predicted.

## Rule 6: say when the system moved after you measured

A measurement describes the configuration at the time. Two cases from
this chapter:

- On 2026-11-30, after every figure here, prod made the event-log
  mirror inline (`NOETL_EHDB_EVENTLOG_MIRROR_ASYNC=false`;
  [22.2](ch22-02-postgres-vs-ehdb.md#one-setting-changed-after-the-measurements)).
  The November figures predate it.
- The published resource model at server v3.165.5 is still `as_of`
  2026-11-11. It carries the 2026-08 "~4.5 s per step" with the caveat
  that "several of these figures predate later dispatch fixes", and none
  of the later
  measurements. The model is the machine-readable source for the
  estimating rule in [21.5](ch21-05-estimating.md), so an estimate built
  from it today is pessimistic for prod's serial path.

## Estimates are not results

Two estimates in the plan met their measurements:

| Estimate (plan, 2026-11-13) | Measured (prod, 2026-11-15) |
|---|---|
| Stage 0 claim index: ~54 → ~1 ms per lookup, "roughly 1–5 % of a turn" | 72–106 → 0.25 ms per lookup; orchestration per step 712 → 397 ms, ~44 % |
| raw Postgres ~10–15 % of a step | the 10–15 % was arithmetic from a round-trip time and an assumed call count; one index removed more than that on its own |

The plan took an August reading of ~54 ms as the prod lookup cost and
expected the saving to show as "tens of milliseconds" on issue →
claimed. Two things made it larger. On 2026-11-15 the lookup measured
72–106 ms. And the code runs it twice per claim, while the default path
makes two claims per step
([22.1](ch22-01-where-time-goes.md#the-2026-11-02-decomposition)). Four
lookups of ~80 ms each come to roughly the 315 ms that disappeared. That
is this book's arithmetic, consistent with the measurement but not
itself measured. Both errors were found by measuring, not by
re-reading. An earlier latency investigation had recorded the same
lesson: twice, a
figure taken from one sample or from a constant in the source was
published and then refuted.

## What the book's numbers can and cannot support

| Claim | Supported? |
|---|---|
| On prod, orchestration was ~0.95 s per step for the concierge turn on 2026-11-02 | **Yes**, MEASURED, n = 4 |
| The ~0.95 s split as 0.46 + 0.33 + 0.16 s | Two segments measured; the 0.16 s is a remainder |
| `seq10_noop` went from 712 to 145 ms per step on prod over 2026-11-15/16 | **Yes**, p50; n = 12 for the first figure, unstated for the last |
| The claim index removed ~315 ms per step on `seq10_noop` | **Yes**, same-day before/after, n = 12 |
| Push-not-poll cut an awaited hop from ~2.7 s to ~1 s | **Yes**, interleaved prod A/B, n = 60 |
| NoETL's per-step overhead is now ~145 ms | **No**: one trivial instrument, serial, before the 2026-11-30 change. Real steps, load and later builds differ |
| The concierge turn now takes ~3.6 s | **No**: TARGET arithmetic, not re-measured |
| Per-step cost holds under load | **No**: at 8 concurrent executions prod slowed 4–17× (unresolved; open as of 2026-12-04) |
| Raw Postgres is ~10–15 % of a step | **No** as a measurement: GUIDANCE arithmetic, now outdated |

## Measuring your own cluster

1. Pick an instrument that matches your question: a trivial chain for
   per-step overhead, an awaited child for hops, your real playbook for
   the user's experience.
2. Collect `GET /api/executions/{id}` and subtract event timestamps per
   segment, as the harness's `report.py` does
   ([21.5](ch21-05-estimating.md#check-the-estimate)). Use
   `call.done` `result.context.duration_ms` for tool time.
3. Run n ≥ 10 per arm, after one discarded warm-up, and report p50 and
   p95.
4. Change one thing. Interleave the arms.
5. Record the server and worker builds, the latency flags in effect and
   the date next to the number.

## Sources

- Rules: `noetl/ai-meta` `docs/rfc/latency-reduction-plan.md`, "Rules
  for every stage"; the harness at `noetl/ops` `ci/kind/latency/`
  (segments and `report.py`).
- Rollout tables, interleaved A/B blocks and every prod figure:
  `noetl/ops` `ci/manifests/noetl/latency-prod/README.md` at `7695b1b`.
- Stall controls and the travel-turn finding for push-not-poll: ai-meta
  #559. Kind-flat ingest A/B and the per-event phase metrics: ai-meta
  #561. Kind baseline of 2026-11-14: ai-meta #557.
- Local-drive outcome counter: worker v6.19.2 `src/metrics.rs:2919-2935`.
- The earlier refuted figures: ai-meta #319.
- Concurrency cliff: ai-meta #589 (open).
- Resource model: as published with server v3.165.5 (`as_of`
  2026-11-11).

{{#quiz ../quizzes/ch22-04.toml}}
