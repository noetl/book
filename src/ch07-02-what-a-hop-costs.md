# What a Hop Costs

<span class="status status-real">REAL</span>

A **hop** is one `kind: playbook` call. It is never free: the child is
a whole execution, with its own dispatch, claims, events and
completion, on top of whatever work it does. The cost is real and was
measured. Some of the fixes planned since then have shipped and cut
that cost, as measured in [Chapter 22](ch22-01-where-time-goes.md).
The last stage is not built, so it appears below as TARGET.

## Measured

From the resource model (`step_kinds`, `kind: playbook`, server
v4.10.1), all **MEASURED** on prod:

| Figure | What | When | Source |
|---|---|---|---|
| **~9 s** | orchestration cost of one hop, regardless of the work inside it | 2026-08-24 | noetl/travel wiki, itinerary planner |
| **~10–15 s per hop** | the same work as a child vs inline: a 369 ms Firestore read took 11.4 s as a child; 663 ms of Places work took 1.5 s inline | 2026-08 | noetl/travel wiki, itinerary planner, latency |
| **34.7 s → 19.4 s** median (−44 %) | a paired A/B test: provider children inlined into the planner as `python` steps | 2026-06-29 | noetl/ai-meta Sessions-Log |

Read each one with its date. The resource model's own caveat: several
of these figures predate later dispatch fixes, so "measure on the
target cluster at the target load before committing to a budget".

## Predicted, then measured

A latency-reduction build plan, written before the fixes below, put
an awaited hop at about **~3–5 s**. It labelled that figure
*predicted*, next to the 9–15 s MEASURED in 2026-08. In this book's
labels a prediction is **NOT_YET_MEASURED**: a real question without a
measured answer. The hop itself was measured later, on prod
([22.1](ch22-01-where-time-goes.md#a-hop-is-a-whole-execution)): about
2.5 s p50 on 2026-11-15 before any fix, and about 1 s p50 once the
wait and park fixes were on.

Two of the plan's levers have shipped. A **held wait** replaces the
0–2 s poll per awaited hop, and **slot parking** returns the awaiting
parent's worker slot while the child runs. Both shipped in server
v3.163.0, tools v4.7.0 and worker v6.17.0, off by default, and have
been enabled on prod since 2026-11-15. With them on, the awaited
child hop measured about 1 s p50 on prod
([22.1](ch22-01-where-time-goes.md#a-hop-is-a-whole-execution),
[22.3](ch22-03-ranked-fixes.md#replace-polling-with-a-held-wait-and-free-the-slot)).

```admonish not-yet
Inlining a pure child hop as a function call inside one compiled
WASM run, part of the plan's fused-segments stage, would let the hop
pay no dispatch at all. That part is design only: it is not built.
```

## The heuristic

The resource model's GUIDANCE:

> Prefer an inline python step to a kind: playbook child when the
> child only wraps one call: each hop measured ~9-15 s of orchestration
> on prod, and inlining cut a planner turn by 44%.

So use a sub-playbook when you get something real for the cost: reuse
across many parents, a separate pool or credentials, independent
failure, or a child that is itself a large workflow. Don't use one to
wrap a single call.

To estimate a playbook's wall clock, the resource model's rule is
`steps × per-step overhead + Σ step work + hops × hop overhead`
(GUIDANCE). [Chapter 21](ch21-00-resource-model.md) and
[Chapter 22](ch22-00-orchestration-overhead.md) take it further.

## Sources

- The ~9 s per-hop figure is from the noetl/travel wiki's itinerary
  planner page, citing #286.
- The latency-reduction build plan is ai-meta PR
  [#556](https://github.com/noetl/ai-meta/pull/556)
  (`docs/rfc/latency-reduction-plan.md`), merged on 2026-11-17. Its
  ~3–5 s hop figure is the plan's own prediction.
- Wait and park: first released in server v3.163.0, tools v4.7.0 and
  worker v6.17.0; enabled on prod 2026-11-15 per the `noetl/ops`
  as-built record. Measurements and sources are in
  [22.1](ch22-01-where-time-goes.md) and
  [22.3](ch22-03-ranked-fixes.md).
- Inlining pure child playbooks as function calls belongs to the
  plan's fused-segments stage, which is not built
  ([22.3](ch22-03-ranked-fixes.md#what-is-not-built-a-new-state-store-and-fused-segments)).

## Check your understanding

{{#quiz ../quizzes/ch07-02.toml}}
