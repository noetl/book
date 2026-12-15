# Per-Step-Kind Costs

<span class="status status-real">REAL</span>

The model profiles the tool kinds whose execution was read in the
worker and tools code (`step_kinds.kinds`, `as_of` 2026-11-11). For
each it says how the kind runs, **how long it holds a worker slot**,
and what timeout applies by default. The other live kinds the parser
accepts (`artifact`, `nats`, `workbook`) are listed as not profiled;
nothing is measured for them. The six retired kinds (no worker executes
them) are not profiled either; the tool-kind manifest lists them with
their replacements ([Appendix B](appendix-02-tool-kinds.md#retired-kinds),
server v4.1.3).

| Kind | Runs | Holds the slot | Default timeout |
|---|---|---|---|
| `python` | subprocess | whole run | none unless the step sets `timeout_seconds` |
| `shell` | subprocess | whole run | none unless the step sets `timeout_seconds` |
| `http` | in process | whole request | 30 s client default; `timeout_seconds` overrides. The body is read in full, no cap |
| `postgres` | in process, a pool per connection string | whole query | **none** set by the tool |
| `duckdb` | in process | whole query, in the worker's memory | **none** |
| `rhai` | in process | whole script | **none**, and no operation limits |
| `wasm` | in process, **one module at a time per worker** | invocation **plus any wait for the wasm lock** | 30 s ([21.3](ch21-03-limits.md)) |
| `mcp` | remote JSON-RPC | whole call | `NOETL_MCP_REQUEST_TIMEOUT_SECONDS`, clamped to 180 s |
| `agent` | in-process loop of remote model calls | **the whole loop** | bounded by tool-call and child limits |
| `playbook` | a separate child execution | only for the start request; with `return_result` / `return_step` the **whole child**, polling every 2 s | 30 s to start; the await is the step's timeout, else 180 s / 300 s |
| `script` | Kubernetes Job, polled every 2 s | until the Job finishes | 600 s |
| `container` | Kubernetes Job | **no**: freed once the Job is created; a callback ends the step | none by default |
| `snowflake` | remote REST | whole statement | 60 s statement timeout |
| `task_sequence` | in process, sub-tasks in order | all sub-tasks | per sub-task |
| `noop` | in process | briefly | it still pays the per-step orchestration cost |

(Each row cites tools v6.1.3 or worker v7.0.5, the versions the v4.10.2
resource model cites; the per-kind citations are in
[Appendix B](appendix-02-tool-kinds.md).)

## Two rules that hold for every kind

- **No global timeout.** "The worker sets no wall-clock timeout per
  command" (`step_kinds.no_global_timeout`, tools v6.1.3
  `src/registry.rs:207-246`). A kind with no default timeout can hold a
  slot indefinitely unless the step sets one.
- **A tool `retry:` block multiplies the slot time.** From noetl-tools
  v5.0.0 (noetl/tools#127; worker v7.0.0 and later pin v6.0.2) the
  tools registry applies `retry:`, with every attempt and backoff wait
  inside one command that holds the slot. Budget up to
  `max_retries + 1` runs (capped at 11) plus backoff; the retry loop
  stops starting attempts after `NOETL_TOOL_RETRY_BUDGET_MS`, 60 s by
  default. Kinds `playbook` and `agent` run once. So did `wasm` up to worker
  v7.0.8: worker v7 sends it to its plug-in host instead of the registry
  (worker v7.0.2 `src/executor/command.rs`). From v7.0.9 the host applies
  `retry:` too, inside the same command, so the attempts hold the slot
  as well (v7.0.10 `src/executor/command.rs:2831`). Workers on
  noetl-tools 4.x parse `retry:` and run the tool once
  (`step_kinds.tool_retry`; [6.5](ch06-05-errors-timeouts-retries.md),
  [Appendix B](appendix-02-tool-kinds.md)).

## What has been measured

Only a few kinds have numbers, and most of them are about
**orchestration around** the kind, not the kind itself:

| Kind | Figure | Label |
|---|---|---|
| `python` | 0.66 s warm / 1.20 s cold for a simple playbook end to end | MEASURED, idle kind, 2026-05 |
| `python` | 9.3 s → 3.0 s when a provider call moved from a `kind: playbook` child to inline python | MEASURED, prod, 2026-08-24 |
| `playbook` | ~9 s of orchestration per hop, regardless of the work inside | MEASURED, prod, 2026-08-24 |
| `playbook` | median 34.7 s → 19.4 s (−44%) when provider children were inlined | MEASURED, prod, 2026-06-29 (paired A/B) |
| `wasm` | ~1.5 s once, first dispatch of a ~1.6 MB module on a fresh pod | MEASURED, kind, 2026-06 |
| `agent` | a hosted LLM call inside a real step | NOT_YET_MEASURED |

The per-step latency of `http`, `duckdb`, `postgres` and `mcp` steps on
prod is **not measured** ([21.6](ch21-06-not-yet-measured.md)).

## Check your understanding

{{#quiz ../quizzes/ch21-02.toml}}
