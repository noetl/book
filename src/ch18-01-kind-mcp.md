# `kind: mcp`: Calling MCP Servers

<span class="status status-real">REAL</span>

A `kind: mcp` step makes **one** Model Context Protocol call over HTTP:
`initialize`, then one JSON-RPC method (by default `tools/call`), and
the step completes with the result. It is a tool like `http`, not a
connection the playbook keeps open. Each invocation opens its own MCP
session: it sends `initialize`, reuses the `Mcp-Session-Id` the server
returns (if any) for the one method that follows, and drops it.

The same code runs everywhere. The client is noetl-tools' `McpTool`
(`src/tools/mcp.rs`, v4.7.3). The cluster worker wraps it as
`WorkerMcpTool` (`noetl/worker` v6.19.2 `src/executor/mcp.rs`), and the
CLI's local runtime and daemon dispatch to it through the executor's
tools bridge (`noetl/cli` v6.4.1 `executor/src/tools_bridge.rs`).

```admonish info title="Gates"
On the distributed runtime the **server** must accept the kind:
`NOETL_TOOL_KIND_MCP=true` (strict, read once at start;
`orchestrate-core/src/playbook.rs:108` at server v3.165.5). Unset, a
playbook with a `kind: mcp` step is refused at registration and at
execute, as an unknown kind. The worker needs no flag: every
`noetl/worker` registers `WorkerMcpTool` (`src/executor/command.rs`,
`worker_tool_registry_with`). The reference prod has the server gate on
since 2026-11-11 (`noetl/ops` as-built record, `7695b1b`). The CLI's
local runtime has no gate (cli v6.1.0 and later).
```

## A step

This is the shape the `noetl/ops` kind test uses for a third-party MCP
server (`ci/kind/agents/d1_mcp_external.yaml`), with the stub's
hostname replaced:

```yaml
- step: lookup
  tool:
    kind: mcp
    endpoint: https://mcp.example.com/mcp   # MCP Streamable HTTP endpoint
    tool: site.lookup                        # method defaults to tools/call
    arguments: { site: ranch }
    auth: example_mcp                        # a keychain alias, sent as a bearer
    on_provider_error: fail                  # fail the step on a provider error
    timeout: 30                              # seconds
  next: [ { step: end } ]
```

The keys are the fields of noetl-tools' `McpConfig` (v4.7.3):

| Key | Meaning |
|---|---|
| `endpoint` (aliases `url`, `server_url`, `base_url`) | The MCP endpoint. First non-empty wins |
| `server` (alias `name`) | A logical name, used to find the endpoint in the environment when `endpoint` is unset. DEFAULT `kubernetes` |
| `method` (alias `action`) | `tools/call` (DEFAULT), `tools/list`, `health` (a plain `GET <endpoint>/healthz`, no JSON-RPC), or any other method, sent as-is |
| `tool` (alias `tool_name`), `arguments` (alias `args`) | The tool and its arguments for `tools/call` |
| `params` | Params for any other method |
| `timeout` | Seconds for each request |
| `headers` | Literal headers. Values can carry `{{ keychain.<alias>.<field> }}`. `content-type`, `accept`, `mcp-session-id`, `content-length` and `host` are refused |
| `auth` | A keychain alias (sent as a bearer token), or a block `{type: bearer \| basic \| api_key, credential: <alias>}`; the worker also takes `gcp_adc` |
| `on_provider_error` | `fail` or `continue` (DEFAULT, see below) |
| `protocol_version` | Sent in `initialize`. DEFAULT `2025-03-26` |
| `request_id`, `client_name`, `client_version`, `capabilities` | Rarely needed; DEFAULTs `1`, `noetl-worker`, `0`, `{}` |

## Where the endpoint comes from

`resolve_endpoint` (noetl-tools `src/tools/mcp.rs:690`) tries, in order:

1. `endpoint` (or one of its aliases) on the step;
2. the environment variable `NOETL_MCP_<SERVER>_ENDPOINT`, named after
   `server` (`server: kubernetes` reads `NOETL_MCP_KUBERNETES_ENDPOINT`);
3. `NOETL_MCP_URL`.

If none is set, the step fails with a configuration error that names the
variable it looked for. The environment is the **worker's** (or, on the
local runtime, the CLI process's), not the server's.

The cluster worker adds one more source. A step with no `endpoint` whose
`server` starts with `mcp/` names a catalog resource: the worker fetches
that path from the catalog, requires `kind: Mcp`, and uses its
`spec.url` as the endpoint (`resolve_catalog_server`, worker
`src/executor/mcp.rs`). The local runtime cannot read the catalog, so it
refuses such a step **before the run starts**, unless the matching
`NOETL_MCP_<SERVER>_ENDPOINT` (`<SERVER>` is the name upper-cased, other characters as `_`, so `mcp/team` is `MCP_TEAM`)
or `NOETL_MCP_URL` is set (`noetl/cli` v6.4.1
`src/playbook_runner.rs`).

```yaml
{{#include ../examples/ch18/mcp-catalog-server-refused/playbook.yaml}}
```

This file is also **invalid** against the published playbook JSON Schema
(`orchestrate-core/schema/playbook.schema.json`, server v3.165.5). The
schema is generated with every gate closed, so its `ToolKind` lists
neither `mcp` nor `agent`; the DSL manifest records both as gated kinds
(`tool_kinds`, `enabled: false` by default). An editor that validates
against the schema flags `kind: mcp` even for a server whose gate is on.
The server's own registration check is the one that knows the gate.

## Credentials never come from the ambient environment

`auth:` resolves through the keychain on the cluster and through the
local credential store on the CLI. There is no fallback to an
environment variable holding a token. The worker never logs a header
value or a resolved credential and never echoes one into the result. The
result names only the header **keys** it sent (`sent_headers`), so an
operator can tell an authenticated call from an unauthenticated one in
the event log without the event log holding the secret (worker
`src/executor/mcp.rs`, "Secrets").

## What comes back, and when the step fails

A successful call returns an object with `status: "ok"`, the `server`,
`endpoint`, `method`, `tool`, `arguments`, the MCP `result`, a `text`
field, and the `initialize` reply (the return shape in the module doc of
noetl-tools `src/tools/mcp.rs`). A failed call (transport,
JSON-RPC error, a malformed envelope) returns `status: "error"` and an
`error` message **as a successful step result**. That is deliberate: by
default the playbook decides what an MCP failure means.

`on_provider_error: fail` changes that for one step. With it, a
`status: "error"` result, or a `tools/call` result that carries MCP's
`isError: true`, **fails the step**. On the worker, the process-wide
default comes from `NOETL_PROVIDER_ERROR_TERMINATES` (off), and the step
key overrides it either way.

## Timeouts and the slot

The request timeout is resolved in this order (`resolve_timeout`,
noetl-tools `src/tools/mcp.rs:784`):

1. the step's `timeout`;
2. `NOETL_MCP_REQUEST_TIMEOUT_SECONDS`;
3. **DEFAULT 60 s**,

and then clamped to `NOETL_WORKER_COMMAND_TIMEOUT_SECONDS` (**DEFAULT
180 s**; noetl-tools reads this variable only here). So a step that asks
for `timeout: 600` gets 180 s unless the worker raises that ceiling.

The call holds its worker slot for its whole duration (the server's
resource model, `orchestrate-core/schema/resource-model.json`, kind
`mcp`, `holds_slot: whole call`). A slow MCP server therefore costs a
slot per waiting step, like a slow HTTP call. No latency for `kind: mcp`
has been measured (NOT_YET_MEASURED).

## Calling NoETL's own MCP endpoint

Nothing stops a step from calling a NoETL server's `/api/mcp`
(18.3). The kind test `d1_mcp_self.yaml` does exactly that: a step calls
the server's own endpoint, which starts another playbook on the workers.
That is a hop through HTTP with no parent link: the started playbook is
a new root execution, not a child of the calling step. To call a
playbook on the same server, a `kind: playbook` step
([Chapter 7](ch07-00-sub-playbooks.md)) is cheaper and keeps the
lineage.

{{#quiz ../quizzes/ch18-01.toml}}
