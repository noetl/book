# Local Tool Kinds and Their Limits

<span class="status status-real">REAL</span>

At CLI v6.4.1 the local runtime accepts **eleven** kinds: `shell`,
`http`, `playbook`, `duckdb`, `auth`, `sink`, `rhai`, `provider`,
`agent`, `mcp` and `noop`. That is the list in its refusal message
(`LOCAL_KINDS_FOR_MESSAGE`). The check itself asks the CLI's `Tool`
type, so the message cannot drift from it. Three of them (`auth`,
`provider`, `sink`) do not exist on a server
([Appendix B](appendix-02-tool-kinds.md)).

```admonish note title="From CLI v9.21.0: fourteen kinds, including `wasm`"
The list grew after v6.4.1. At **v9.21.0** it has fourteen kinds:
`shell`, `http`, `playbook`, `duckdb`, `postgres`, `auth`, `sink`,
`rhai`, `provider`, `agent`, `mcp`, `noop`, `subscription` and `wasm`
(`RuntimeCapabilities::local()`, `executor/src/playbook.rs`). `wasm` is
new in v9.21.0 (cli#181); v9.20.0 had the other thirteen. The examples
on this page still run on v6.4.1, the version the book's CI pins.

A local `kind: wasm` step runs a module file in-process with the
`noetl-wasm-host` 0.2.0 crate, the wasmtime host taken out of the
worker's code so both can share it (`src/wasm_step.rs`,
`wasm-host/README.md`):

- `module:` is a `.wasm` file, or WebAssembly text in a `.wat` file,
  relative to the playbook (at most 64 MiB). `entry:` names the export
  to call (default `run`). The rendered `input:` is passed as JSON bytes.
- The result is the module's output: JSON as JSON, other UTF-8 as a
  string, anything else as `{"output_b64": …}`.
- The module gets **no host capabilities**. Fuel, timeout and memory
  limits use the same variables and defaults as on a worker
  ([21.3](ch21-03-limits.md)).
- `plugin: {path, version}` (a module in the server's registry) is
  refused locally; it needs `--runtime distributed`.
- A tool `retry:` block does **not** apply. The CLI has no retry loop of
  its own: it hands `retry:` to the tool library, and `wasm` steps do not
  go through it.
- Each process compiles a module once and keeps it by path and sha256,
  so an edited file is compiled again. `noetl-wasm-host` 0.2.0 also has
  an on-disk cache of compiled modules (`src/disk_cache.rs`), but it is
  off unless a program calls `enable_disk_cache`, and the v9.21.0 `noetl`
  binary does not. A new process compiles the module again.
```

```admonish note title="From CLI v9.25.0: fifteen kinds, including `python`"
`python` joined the list in **v9.25.0** (cli#190), so at **v9.26.0** the
local runtime accepts fifteen kinds (`RuntimeCapabilities::local()`,
`executor/src/playbook.rs`). A local `kind: python` step follows the
worker's noetl-tools 6.4.0 `PythonTool` (README, "`kind: python`
locally"):

- Code comes from `code:` or a `script:` block whose source is inline, a
  file next to the playbook, a `gs://` URL or an http endpoint. `args:`
  (alias `input:`) become globals, `python:` names the interpreter
  (default `$PYTHON_PATH`, else `python3`), `env:` values must be
  strings, and `cwd:` and `retry:` work as on a worker. So does
  `timeout_seconds:`, apart from the process-group kill described below.
- The result is the value the script returns or sets as `result`. If it
  sets none, the result is `{stdout, stderr}`. A nonzero exit fails the
  step and shows scrubbed tails of stderr and stdout.
- On Unix a timeout kills the interpreter's whole process group, not only
  the interpreter (the tool library kills only the interpreter).
- In a bundle, `python` is its own capability (`--allow-tool python`),
  and a `file` script source is refused
  (`docs/bundle-capabilities.md`).

The `python` refusal shown below is the v6.4.1 behavior, the version CI
pins. A v9.25.0 or later CLI no longer refuses a `python` step.
```

```admonish note title="From CLI v9.22.0 to v9.26.0: keychain, shell and http keys, result shapes"
These releases changed what a local step can do and what it returns
(cli README at v9.26.0, `docs/keychain.md`):

- **Root `keychain:`** (v9.22.0, cli#184). `{{ keychain.<alias>.<field> }}`
  resolves locally ([4.4](ch04-04-keychain.md)). From v9.22.1
  (cli#187) a credential alias named by a `postgres`, `mcp`,
  `subscription` or `http` tool falls back to the playbook's own
  `keychain:` too (a bare `auth: <alias>` on `http` from v9.23.0), and a
  failed local `shell` step shows scrubbed, tail-bounded stdout and
  stderr.
- **`shell` and `http` keys** (v9.23.0, cli#188). `shell` honors `cwd:`,
  `env:`, `timeout_seconds:`, `shell:` (the interpreter) and `capture:`.
  `http` honors `json:`, `form:`, `timeout_seconds:`, `response_type:`
  and `follow_redirects:`, and `auth:` takes `type: basic` or a bare
  alias. These keys were parsed and dropped before.
- **Results match the worker** (v9.24.0, cli#189). A `shell` step's
  result is `{exit_code, stdout, stderr}`, not the stdout string. An
  `http` step's result is `{status_code, headers, data, body}` plus a
  local `status` alias, and **a non-2xx response now fails the step**
  (`HTTP <code> response` and a scrubbed body tail), as on a worker. A
  `duckdb` result is `{columns, rows, row_count}` for a `SELECT` or
  `WITH`, otherwise `{affected_rows}`. Playbooks that read the old shapes
  get a `local_runtime` warning, and `--strict` refuses them. The table
  below describes v6.4.1, so several cells no longer hold: the result
  cells from v9.24.0, and `shell` `command:`, which runs as one process
  since v9.0.0.
  `headers` is always present, and the CLI itself shows
  `set-cookie`, `cookie`, `authorization`, `proxy-authorization`,
  `www-authenticate`, `proxy-authenticate`, `x-api-key` and any name
  containing `token` or `secret` as `[REDACTED]`. (v9.23.0 returned
  headers only with `expose_response_headers: true`, redacted the same
  way; from v9.24.0 that key is accepted and does nothing locally.)
- **`steps.<name>`** (v9.26.0, cli#191). `{{ steps.<name> }}` is bound
  to the envelope the server stores for the step, so
  `{{ steps.a.status }}` is `COMPLETED` and the tool's data is at
  `steps.a.context.result.context.data`.
```

## Everything else is refused, before anything runs

Any other kind fails the whole run **before the first step**, with every
offending step listed. This is the real output for a `python` step
(`examples/ch08/python-refused`, checked in CI):

```text
Error: Playbook 'py_local' uses tool kinds the local runtime cannot run:
  step `start`: kind `python`
Local tool kinds: shell, http, playbook, duckdb, auth, sink, rhai, provider, agent, mcp, noop.
Run it on a cluster instead: noetl run … --runtime distributed
```

```admonish myth
"The local runtime runs Python and Postgres steps." At CLI v6.4.1 it
runs neither. `python`, `postgres`, `workbook` and every other non-local
kind are refused up front. CI checks `python`, `postgres` and `workbook`
(`examples/ch08/python-refused`, `postgres-refused`, `workbook-refused`).
Later CLIs run both: `postgres` is in the v9.21.0 list above, and `python`
joined in v9.25.0. `workbook` is still refused at v9.26.0.
```

The check used to skip such steps with a note and still end the run
`ok`. It became a hard refusal so that one run lists everything a
playbook would need to move to a cluster (comment on
`reject_unsupported_kinds`, citing noetl/ai-meta#539).

## Notes on the local kinds

| Kind | Locally |
|---|---|
| `rhai` | Runs the script in-process. The result is the last expression. `code:` is the same field as on a worker, so `rhai` is the most portable kind. |
| `shell` | Runs `cmds:` (a string or a list). **`command:` is ignored**, and the step then runs nothing ([5.1](ch05-01-tool-kinds.md)). |
| `http` | `method`, `url`, `headers`, `params`, `body`. The result is `{status, body}`. `credential: <alias>` reads the local credential store (`noetl credential set`). |
| `duckdb` | `db:` (default `.noetl/state.duckdb` **next to the playbook**; relative paths resolve against the playbook's directory), `query:`, `params:` (bound `?` values). The result is the rows as JSON. |
| `playbook` | Runs the child **in the same process**, resolving `path` relative to the parent. `input:` is passed to the child as workload. The step has **no result unless `return_result: true`**, the same opt-in as on a cluster. A path on another NoETL instance (`noetl://…`, `peer/<instance>/…`) is refused. |
| `mcp` | Calls an MCP server at a URL. A `server: mcp/<path>` catalog reference is refused unless `NOETL_MCP_<SLUG>_ENDPOINT` or `NOETL_MCP_URL` supplies an endpoint. |
| `agent` | Runs a model call loop. Credentials come from the local store. |
| `sink` | Writes the result of the most recently completed step to a file, a DuckDB table or GCS (`format:` `json`, the default, `yaml` or `csv`). See below. |
| `auth`, `provider` | Local-only. `auth` obtains a provider access token (`provider`, `scopes`); `provider` runs cloud-provider operations through the same tool a worker would use. |
| `noop` | Does nothing, and the step is **not recorded** in `executed_steps`. |

The sub-playbook case, run in CI (`examples/ch08/sub-playbook`):

```yaml
{{#include ../examples/ch08/sub-playbook/playbook.yaml}}
```

```json
{{#include ../examples/ch08/sub-playbook/expected.json}}
```

```admonish note title="Fixed in v6.4.1: `sink` writes the most recent result"
Up to CLI v6.4.0 the local `sink` tool wrote
`context.step_results.values().last()`. `step_results` is a hash map,
which has no defined order, so once two or more steps had results the
sink wrote an arbitrary one, and which one changed from run to run.
From **v6.4.1** (noetl/cli#111) the runner records which step finished
most recently, a back-edge re-run included, and the sink writes that
step's result.
```

This example has eight steps that each produce a result before the
sink, then reads the file back. On v6.4.0 it printed a different word
on different runs; on v6.4.1 it always prints `eight`
(`examples/ch08/sink-last-result`, run in CI). `sink` is local-only, so
the server's playbook schema refuses this playbook; CI checks that too:

```yaml
{{#include ../examples/ch08/sink-last-result/playbook.yaml}}
```

```text
{{#include ../examples/ch08/sink-last-result/expected.txt}}
```

## Check your understanding

{{#quiz ../quizzes/ch08-02.toml}}
