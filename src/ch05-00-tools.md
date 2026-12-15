# Tools

<span class="status status-real">REAL</span>

Every step runs a **tool**: a piece of work of a given `kind`, such as
an HTTP request, a SQL query, a Python script or a call to another
playbook. NoETL itself does no work in a step. It decides *which*
step runs next, and hands the step's tool to a worker, which runs it
and reports the result back as an event.

```yaml
- step: start
  tool:
    kind: http          # which tool
    method: GET         # the tool's own fields
    url: https://api.example.com/v1/items
```

A step's `tool` is one of two things:

- **one tool**, a map with a `kind` (sections [5.1](ch05-01-tool-kinds.md)
  and [5.3](ch05-03-results-and-references.md)); or
- **an ordered list of tools**, run one after another as a single unit
  of work ([5.2](ch05-02-ordered-tool-list.md)).

Three facts shape everything in this chapter. Facts 1 and 2 are
checked at server v4.10.1, worker v6.15.0 and tools v4.6.0, the tool
library that worker version uses. Fact 3 is checked at tools v6.0.2,
worker v7.0.2 and server v4.10.0:

1. **A step holds one worker slot from the moment it is claimed until
   its tool returns.** Waiting inside a tool keeps the slot: an awaited
   sub-playbook, a polled Kubernetes Job, an LLM call. (Resource
   model `step_kinds.slot_rule`, DEFAULT; worker `src/worker.rs`.)
2. **The worker sets no wall-clock timeout on a command.** A step is
   bounded only by its own tool's timeout, and several kinds have
   none by default (`step_kinds.no_global_timeout`, DEFAULT).
3. **A tool's own retry loop runs only if it has a `retry:` block, and
   only on a newer worker.** (A sub-task of a tool list can also be
   re-run by `spec.policy.rules` with `do: retry`; see
   [5.2](ch05-02-ordered-tool-list.md) and
   [6.5](ch06-05-errors-timeouts-retries.md).) The tools registry applies `retry:` from noetl-tools
   v5.0.0 (noetl/tools#127), which worker v7.0.0 and later carry.
   Kinds `playbook` and `agent` still run once. Worker v7 sends
   `kind: wasm` to its plug-in host instead of the registry, so a `wasm`
   tool ran once up to worker v7.0.8; from v7.0.9 the host applies
   `retry:` through the same engine (`src/executor/command.rs`).
   Older workers parse it and run the tool once (resource model
   `tool_retry`, DEFAULT; the old key `retry_config_inert` is kept as a
   deprecated alias, server v4.10.0). Section
   [6.5](ch06-05-errors-timeouts-retries.md) covers what retries.

## Check your understanding

{{#quiz ../quizzes/ch05-00.toml}}
