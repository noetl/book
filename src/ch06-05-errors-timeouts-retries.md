# Errors, Timeouts and Retries

<span class="status status-partial">PARTIAL</span>

This page is **PARTIAL** because most of the error-handling keys in the
grammar are parsed and then ignored. The grammar describes more than
the engine does. The table below separates the two, checked at
**server v3.161.2**, **worker v6.15.0** and **tools v4.6.0** by
searching for every reader of each key. The tool-level `retry:` row is
newer: it is checked at **tools v6.0.2** and **worker v7.0.2** (for `wasm`: worker v7.0.10).

| Key | In the grammar | Applied? |
|---|---|---|
| `spec.on_error` (`fail` / `continue` / `retry`) | yes (`StepSpec`) | **no**: no reader in server, worker or tools |
| `spec.timeout` (`"30s"`, `"5m"`) | yes (`StepSpec`) | **no**: no reader; step commands carry no timeout |
| `tool.eval` (`continue` / `retry` / `break` / `jump` / `fail`, with `attempts`, `backoff`, `delay`) | yes, but **deprecated** (server v4.10.0); the validator checks the action names | **no**: copied into the command, and no worker or tool reads it |
| a tool's own `retry:` block | yes (`ToolConfig.retry`) | **yes**, from noetl-tools v5.0.0 (worker v7.0.0 and later), except kinds `playbook` and `agent`, and `wasm` before worker v7.0.9; older workers parse it and run the tool once. [Below](#a-tools-own-retry-block). |
| `spec.policy.rules` on a sub-task of a **tool list** | yes | **yes**: inside `task_sequence` only |
| a tool's own `timeout_seconds` | per kind | **yes**, for the kinds that read it |

`tool.eval` is deprecated, not removed. At server v4.10.0 the grammar
calls it "Deprecated and inert" (`ToolSpec.eval`,
`orchestrate-core/src/playbook.rs`), and `ToolCall::from_spec` still
copies it into the command. From server v4.1.0 (noetl/server#615),
registering or importing a playbook that carries it logs a server
warning, "tool.eval is never evaluated by any runtime; use
spec.policy.rules in a tool pipeline (registered anyway)", and the
playbook still registers (`src/services/catalog.rs`).
`POST /api/dsl/validate` (mounted only with `NOETL_DSL_KB=true`) lists
it as an `ignored_field` warning.

```admonish myth
"Set `spec.on_error: retry` and NoETL will retry a failed step."
Nothing does that at these versions. `on_error`, `spec.timeout` and
`tool.eval` are accepted, validated in part, and then never consulted.
A failed step fails. A tool's own `retry:` block re-runs the **tool**
inside one command; it does not re-run the step or follow any `next`
arc.
```

## What does retry: policy rules in a tool list

Inside an ordered tool list ([5.2](ch05-02-ordered-tool-list.md)), each
sub-task may carry `spec.policy.rules`. After the sub-task runs, the
first rule whose `when` matches decides what happens
(`task_sequence.rs`, tools v4.6.0):

```yaml
tool:
  - name: call_api
    kind: http
    method: GET
    url: https://api.example.com/v1/report
    spec:
      policy:
        rules:
          - when: "{{ output.status == 'error' and _attempt < 3 }}"
            then: { do: retry, delay: 2, backoff: exponential }
          - when: "{{ output.status == 'error' }}"
            then: { do: fail }
          - else:
              then: { do: continue }
```

- `do` is `continue`, `retry`, `jump` (with `to: <label>`), `break` or
  `fail`. An unknown or missing `do` means `continue`.
- `retry` defaults to 3 `attempts`, `backoff: none` and a `delay` of
  1.0 s. `backoff` may also be `linear` or `exponential`.
- A rule's `when` sees `output` (`status`, `data`, `error`) and the
  attempt number `_attempt`.
- When no rule matches, an error means `fail` and success means
  `continue`.

To retry a single tool this way, make it a one-item tool list, or give
the tool its own `retry:` block (next section). To retry a whole step,
use a back-edge with a counter ([6.4](ch06-04-back-edges.md)).

## A tool's own retry: block

**REAL** in released software: noetl/tools#127 is first in
**noetl-tools v5.0.0**, and worker **v7.0.0**, **v7.0.2** and **v7.0.3** pin
`noetl-tools = "=6.0.2"`. Worker v6.0.0 through v6.19.3 pin
noetl-tools 4.x (4.0.1 to 4.7.1): they parse `retry:` and run the tool
once. Earlier workers (v5, noetl-tools 2.x) also predate the retry
engine.

```yaml
- step: fetch_report
  tool:
    kind: http
    method: GET
    url: https://api.example.com/v1/report
    retry: { max_attempts: 3 }
```

At tools v6.0.2 (`src/retry.rs`, `src/registry.rs`):

- `ToolRegistry::execute` runs the tool once with no `retry:`, and
  re-runs it with backoff on a retryable failure when there is one.
  The defaults are 3 retries, 500 ms doubling, capped at 10 s, and HTTP
  statuses 429, 502, 503 and 504.
- Retryable errors are `Http`, `Database`, `Io`, `Process`,
  `ExecutionFailed` and `Timeout`. A `Configuration` error is not
  retried. `retry_on:` narrows the error classes;
  `retry_on_status:` replaces the default status list, so it can also
  widen it (for example, by adding 500).
- The older shapes (`max_attempts`, `backoff_seconds`, numeric
  `backoff`, and so on) are normalised. An unknown key, two keys for the
  same setting, or a bad value is a `Configuration` error, not a silent
  default.
- `max_retries` is capped at 10 and `max_delay_ms` at 60 000, with a
  warning.
- One retry loop has a budget, `NOETL_TOOL_RETRY_BUDGET_MS` (alias
  `NOETL_TOOL_RETRY_MAX_TOTAL_MS`), 60 000 ms by default. After it is
  spent, no new attempt starts. The budget does not cancel an attempt
  that is already running.
- Kinds `playbook` and `agent` run once, with a warning, because a retry
  would start a second child execution. The server's resource model at
  v4.10.0 (`tool_retry`) says it refuses `retry:` on those kinds at
  registration, and warns on append-mode `transfer`.
- Kind `wasm` is covered on the worker from **v7.0.9**
  (noetl/worker#420). Worker v7.0.0 to v7.0.8 build the `wasm-plugin`
  feature by default and send `kind: wasm` to the plug-in host
  (`dispatch_wasm`), not to the registry, so its `retry:` was never read
  (worker v7.0.2 `src/executor/command.rs`). The server does not refuse
  `retry:` on `wasm` at v4.10.0 (`src/services/catalog.rs`,
  `RETRY_CHILD_KINDS`); on those workers the tool runs once. From v7.0.9
  `dispatch_wasm_with_retry` runs the dispatch through
  `noetl_tools::retry::execute_with_retry`, the function the registry
  uses, so the defaults, backoff, caps and budget above apply
  (worker v7.0.10 `src/executor/command.rs:2831`, `:2845`). A step with
  no `retry:` block still runs once. The failure decides what is retried
  (`:3721`):
  - **Retried:** a catalog transport failure (connect, reset, body read)
    and a catalog HTTP 429 or 5xx while the host loads the module. With
    `retry_on:` set, the transport failure matches `io` or `connection`,
    and the 429 or 5xx matches `http` or `connection`.
  - **Not retried:** a guest trap or memory fault, fuel exhaustion, a
    memory-limit trip, a host setup failure, a compile or instantiate
    failure, a missing export, a catalog 4xx other than 429, and a
    catalog answer without an ETag.
  - **Wall-clock limit** (`NOETL_WASM_TIMEOUT_MS`): terminal, unless
    `retry_on:` lists `timeout` (`:3668`, `:3682`).

  A failed guest run drops the writes it had queued (`result_put`,
  `object_put`, `event_publish`), so a retry does not repeat them
  (`:2822`). A failure while applying those writes after a successful
  run is not retried, and some of them may already have been applied
  (`:2828-2830`).
- Sub-tasks of a tool list are covered: `task_sequence` moves each
  sub-task's `retry:` into its `ToolConfig` and runs it through the same
  registry.
- The local runtime is covered from **CLI v9.0.0**. At CLI v9.2.1
  (`src/playbook_runner.rs`, `executor/src/tools_bridge.rs`) the step's
  `retry:` block goes to `dispatch_with_retry`, which runs the tool
  through `ToolRegistry::execute`, the same engine the worker uses. The
  CLI has no retry loop of its own. This covers `shell`, `http`,
  `duckdb`, `rhai`, `provider` and `mcp`. For a `shell` step with a
  `cmds:` list, each command is its own registry call with its own retry
  loop and budget: a failing command is retried alone, and the commands
  before it are not re-run. CLI v8.0.x already pins
  `noetl-tools = "6"` but calls each tool's `execute` directly, so it
  never retries. CLI v5.0.0 through v7.0.0 resolve a
  noetl-tools 4.x release (4.7.3 in the v7.0.0 lock file, 4.4.0 in
  v6.0.0's), so they run the tool once. Still-older CLIs resolve
  noetl-tools 2.x or 3.x (2.8.7 at v4.0.0, 3.27.0 at v4.23.4), which
  also predate the retry engine, and run the tool once too.

Every attempt and every backoff wait happens inside one command, so the
step holds its worker slot for all of them. Budget a retried step as up
to `max_retries + 1` full tool runs plus the waits. This retry is
separate from `spec.policy.rules`, which runs after the retries are
used up, and from step-level re-runs through `next` arcs and back-edges.

## Timeouts

The worker sets **no** wall-clock limit on a command (resource model
`no_global_timeout`, DEFAULT). Each tool kind brings its own default,
from the resource model at v4.10.1:

| Kind | Default timeout |
|---|---|
| `http` | 30 s; per-request `timeout_seconds` overrides it |
| `mcp` | 60 s (`NOETL_MCP_REQUEST_TIMEOUT_SECONDS`) |
| `script` | 600 s, also the Job's deadline |
| `agent` | 300 s per model request |
| `python`, `shell` | **none** unless the step sets `timeout_seconds` |
| `postgres`, `duckdb`, `rhai`, `transfer` | **none** |

All are DEFAULT. [Appendix B](appendix-02-tool-kinds.md) lists every
kind. A step with no timeout that hangs holds its worker slot
indefinitely.

## What a failure does

When a step's command fails (`command.failed`), the server
(`orchestrator.rs`, v4.10.1):

- **does not follow the failed step's `next` arcs**: there is no
  "on failure, go to …" arc;
- if other steps are still running, **waits**. The comment in the code
  says each in-flight branch gets to record its own outcome;
- once nothing is running, ends the execution **FAILED**, with
  `Failed steps: <names>`.

```admonish partial
Sibling branches keep running after a failure, and their completions
are handled by the normal path, which can dispatch their successors. A
failed step also counts as "done" for a fan-in barrier, so a step that
joins branches can still run after one branch failed. How the final
status is decided when the last sibling finishes *successfully* is in
code this book has read but not run. Treat that case as unverified.
```

On the local runtime (CLI v6.4.1), the first failing step stops the
whole run with an error, and nothing after it runs. CI checks this
(`examples/ch06/failure-local`).

## Check your understanding

{{#quiz ../quizzes/ch06-05.toml}}
