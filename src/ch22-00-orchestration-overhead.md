# Orchestration Overhead

<span class="status status-partial">PARTIAL</span>

A NoETL step costs more than the work it does. Between one step's tool
finishing and the next step's tool starting, the platform has to record
what happened, decide what runs next, and hand that command to a worker.
This chapter is about that gap: what it is made of, how big it has been,
what has already been done about it, and how to measure it without
fooling yourself.

The badge is PARTIAL because the subject is split. The measurements and
several fixes are real and running on the documented production
deployment. Other fixes, most importantly EHDB as the state store and true
fused WASM segments, are still designs.

## What this chapter checked, and against what

Three kinds of evidence meet in this chapter, and they do not carry the
same weight. The **code** at named releases (server v3.165.5, worker
v6.19.2, tools v4.7.3) says what exists and what each flag defaults to;
each fix is traced to the release that first shipped it. The dated
**production record** says what the documented deployment turned on and
what it measured. It is a record, not a live read. The **design**, a
latency plan and the earlier analysis it grew from, says what was intended
and what was expected. Where they disagree, the chapter follows the code
and the record, and says so.

```admonish warning title="The plan was overtaken within days"
The plan was written on 2026-11-13 against server v3.161.2. Its claim
index, its benchmark harness, worker self-drive and push-not-poll had all
shipped by 2026-11-15, and prod enabled them that day. Several ingest fixes
that the plan never listed followed on 2026-11-16 and 2026-11-17. This
chapter follows the code and the dated rollout record. Where the plan
disagrees with them, the page says so.
```

## The numbers at a glance

Every figure below is a p50 of **orchestration per step**: wall clock
minus tool time, divided by steps. The rows come from different
instruments, so read [22.4](ch22-04-measuring-honestly.md) before
comparing any two of them.

| When | What was measured | Orchestration per step | Label |
|---|---|---|---|
| 2026-08 | travel planner turn, prod | ~4.5 s | MEASURED (resource model, `orchestration_overhead`) |
| 2026-11-02 | ranch concierge turn, 7 steps, prod, n = 4 | ~0.95 s | MEASURED (the design's baseline) |
| 2026-11-15 | `bench/seq10_noop`, prod, before any fix | 712 ms | MEASURED (prod rollout record, n = 12) |
| 2026-11-15 | the same, after the claim index and worker self-drive | 200 ms | MEASURED (same record, n = 12) |
| 2026-11-16 | the same, after two ingest fixes | 145 ms | MEASURED (same record; n not stated) |
| — | a fully fused deterministic segment | < 10 ms | TARGET (plan, Stage 4) |

Two gaps are open. The published resource model at server v3.165.5 is
still `as_of` 2026-11-11, so it carries the August and early-November
figures but none of the later ones. And nobody has re-measured the
concierge turn that the plan's worked example used, so its "8.69 s →
~3.1 s" stays TARGET arithmetic
([22.3](ch22-03-ranked-fixes.md#the-worked-example)).

## The sections

| Section | Badge | Question |
|---|---|---|
| [22.1 Where a step's time goes](ch22-01-where-time-goes.md) | REAL | Which hand-offs make up a step, on the default path and on prod's path? |
| [22.2 Postgres vs EHDB on the hot path](ch22-02-postgres-vs-ehdb.md) | REAL | What does a step read and write, and in which store? |
| [22.3 The ranked fixes](ch22-03-ranked-fixes.md) | PARTIAL | Which fixes shipped, behind which flag, on in prod or not, and what did each measurably buy? |
| [22.4 Measuring honestly](ch22-04-measuring-honestly.md) | REAL | How do you get a number you can quote, and what do the book's numbers support? |

It builds on [Chapter 10](ch10-00-distributed-runtime.md) (server,
workers, bus and pools), [Chapter 13](ch13-00-ehdb.md) (EHDB) and the
estimating rule in [21.5](ch21-05-estimating.md).

## Sources

- Code: `noetl/server` v3.165.5, `noetl/worker` v6.19.2 and
  `noetl/tools` v4.7.3.
- Production: the dated as-built record in `noetl/ops` at `7695b1b`
  (2026-11-30): the prod manifests, the image ledger and the latency
  rollout log `ci/manifests/noetl/latency-prod/README.md`. The ops
  README itself warns that manifests had drifted from live before
  2026-11-15.
- Design: `noetl/ai-meta` `docs/rfc/latency-reduction-plan.md` and §7.0
  of `docs/rfc/bot-fleets-vs-shared-account-vm.md` (written 2026-11-13,
  merged with ai-meta PR #556 on 2026-11-17). The 2026-11-02 row
  (~0.95 s) is the design's baseline, from §7.0.1. The plan's stages are
  tracked as ai-meta issues #283 and #557–#562; their state is given in
  the Sources of [22.3](ch22-03-ranked-fixes.md#sources).
- The 2026-08 figure is the `orchestration_overhead` entry of the
  resource model published with server v3.165.5 (`as_of` 2026-11-11).

{{#quiz ../quizzes/ch22-00.toml}}
