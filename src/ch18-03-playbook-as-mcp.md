# A Playbook as an MCP Server

<span class="status status-real">REAL</span>

A NoETL server can **be** an MCP server. Every playbook that opts in
becomes one MCP tool, and an MCP client (an IDE, a desktop assistant,
another agent, or a `kind: mcp` step) can list and call it. A call
starts an ordinary execution of that playbook on the workers.

The server side is `src/handlers/mcp_server.rs`, first released in
**server v3.154.0** (commit `f30c7ae7`, build plan item 5) and checked
at v3.165.5. It is mounted only when `NOETL_MCP_SERVER=true` (strict,
`src/main.rs:61`); unset, the routes do not exist. The reference prod
has it on since 2026-11-10 (`noetl/ops` as-built record, `7695b1b`).

## Opting a playbook in

Nothing is exposed by default. A playbook opts in in its own metadata:

```yaml
apiVersion: noetl.io/v2
kind: Playbook
metadata:
  name: example
  path: team/tools/example
  expose:
    mcp:
      tool: team_example        # MCP tool name, [A-Za-z0-9_.-]{1,64}
      description: What the tool does, for the model that will call it.
      input_schema:             # written by hand; also the argument allowlist
        type: object
        properties:
          question: { type: string }
        required: [question]
      mode: sync                # sync (DEFAULT) | async
      timeout: 30               # sync wait in seconds: DEFAULT 30, max 120
      result_step: answer       # optional: whose result is returned
workload:
  question: ""
workflow:
  - step: start
    tool: { kind: noop }
    next: [ { step: answer } ]
  - step: answer
    tool:
      kind: python
      input: { question: "{{ workload.question }}" }
      code: "result = {'answer': 'you asked: ' + str(question)}"
```

This is the `noetl/ops` example (`ci/manifests/noetl/interop-config/example-expose.yaml`
at `7695b1b`) with its agent block left out. The server's DSL manifest
lists the same keys under `metadata_extensions`, path
`metadata.expose.mcp`. Registering the playbook is the switch, and
registering a version without `expose` is the rollback.

The rules are enforced when the tool list is built (`parse_declaration`):

- `tool`, `description` and `input_schema` are **required**.
  `input_schema.type` must be `object`.
- The schema is **authored, never derived from `workload`**. It is also
  the allowlist for `tools/call` arguments: a key not under `properties`
  is refused unless the schema says `additionalProperties: true`, so a
  caller cannot set a `workload` key the author did not expose. The
  check is deliberately small: object shape, `required`, the allowlist,
  and the JSON type of each property that names a single `type`
  (`check_arguments`, line 403). The playbook still validates its own
  input.
- The `noetl.` prefix is reserved for the helpers.
- **A duplicated tool name serves neither.** If two playbooks declare
  the same `tool`, every holder is left out, with a reason, instead of
  "first one wins".
- A declaration that fails any rule is not served. It is reported in
  the `tools/list` result under `_meta["noetl/not_served"]`, so an
  author can see why a tool is missing.

```admonish note title="The RFC said otherwise; the code wins"
The interop RFC (ai-meta `docs/rfc/interop-topology-and-ai-mcp-playbooks.md`
§3.3) proposed a tool name defaulting to the path, an input schema
derived from `workload`, and progress pushed as MCP notifications over
SSE. The released code requires the name and a hand-written schema, and
has no server-initiated stream. The build plan records the schema
decision as settled by the owner: hand-written, never derived.
```

## The protocol it speaks

`POST /api/mcp` is MCP Streamable HTTP **without** a server-initiated
stream:

- Every request is one JSON-RPC 2.0 message, answered with one JSON
  body. Batches are refused (removed from MCP in 2025-06-18). Bodies are
  capped at 1 MiB.
- Notifications (no `id`) get `202 Accepted` with no body. `GET` is
  `405`.
- The server is **stateless** and issues no `Mcp-Session-Id`.
- Methods: `initialize`, `ping`, `tools/list`, `tools/call`. Anything
  else is `-32601`. `initialize` echoes the client's protocol revision
  if it is one of `2025-06-18`, `2025-03-26`, `2024-11-05`, and answers
  with the newest otherwise. Server name `noetl-playbooks`.

The tool list is rebuilt from the catalog on every `tools/list` and
`tools/call`: the latest version of every playbook whose body mentions
`expose`, parsed again (`ServerBackend::exposed_playbooks`). There is
no cache to invalidate and no process to restart, and every call pays a
catalog query.

## `tools/call`: sync and async

```text
 MCP client                 server (/api/mcp)                 workers
 ──────────                 ─────────────────                 ───────
 tools/call team_example ─► check arguments against the schema
   {question: "…"}          execute_one(path, workload = arguments)
                            (a root execution, trigger "mcp") ───► run the playbook
  mode: async ◄──────────── {execution_id, status: "started"}
  mode: sync                poll the status every 250 ms
                            … until COMPLETED / FAILED / CANCELLED
                                  or `timeout` seconds pass
             ◄──────────── result of result_step (or the last step)
```

- **sync** (DEFAULT) holds the HTTP request open and polls the
  execution's status every **250 ms** (`Timing::default`, line 557) for
  up to `timeout` seconds (**DEFAULT 30**, max **120**). If the run
  ends, the reply is the result. If the time runs out, the reply is
  **not an error**: it is `{execution_id, status, message: "still
  running after …"}`, and the client continues with the helpers.
- **async** returns `{execution_id, status: "started"}` at once.
- The arguments become the execution's workload. The execution has no
  parent: it is a new root, started like `POST /api/execute`.
- A **completed** run returns the `call.done` result of `result_step`,
  or else the latest step result with a payload, unwrapped the same way
  noetl-tools unwraps a `return_result` child. A failed or cancelled run
  returns `isError: true` with the first error its events carry.
  Results pass through the server's `sanitize_sensitive_data` before
  they leave.
- An object result is also sent as `structuredContent`; every result is
  sent as text.

Every MCP server lists three helpers, whatever playbooks it exposes:
`noetl.execution.status`, `noetl.execution.result` (optionally with a
`result_step`) and `noetl.execution.cancel`. Each takes the
`execution_id` as a string, because ids exceed 2^53.

The waiting is the **server's**, not a worker's. A sync call costs one
open HTTP request and a status read every 250 ms on the server; the
playbook itself runs on the workers like any execution.

## An MCP server built from a `kind: Mcp` resource

`POST /api/mcp/{path}` serves the MCP server that a catalog resource of
`kind: Mcp` describes, when the resource says `spec.serve: true`:

```yaml
apiVersion: noetl.io/v2
kind: Mcp
metadata: { name: team, path: mcp/team }
spec:
  serve: true
  tools:
    - { name: example, playbook: team/tools/example }
    - { name: devices, playbook: team/tools/devices, mode: async }
```

Each entry names its playbook and may set `name`, `description`,
`input_schema`, `mode`, `timeout` and `result_step`. What it leaves out
is taken from that playbook's own `expose.mcp`, so the referenced
playbook still needs one unless the entry states the description and
schema itself. A `kind: Mcp` resource without `serve: true` describes a
server NoETL **calls** (18.1, `server: mcp/<path>`), and posting to its
path answers 404.

## Who may call it

`/api/mcp` is not behind the server's auth gate. It is listed in
`tests/auth_gate_wiring.rs` `PUBLIC_BY_DESIGN` as "the execute + status
capability of `execution_routes`, narrowed", the same class as
`POST /api/execute`. Per-user filtering belongs to the gateway: with
`GATEWAY_MCP_PROXY=true` (gateway v3.21.0 and later), `/noetl/mcp`
filters `tools/list` to the playbooks the user may start, binds every
`tools/call` to the user's identity, and counts guest calls against the
guest run limits. The reference prod has that proxy **off** (`noetl/ops`
`ci/manifests/noetl/interop-config/README.md`). So exposing a playbook
there makes it callable by anything that can already reach
`/api/execute`.

```admonish not-yet
Routing a `tools/call` to a daemon that is the only runtime able to run
the playbook (RFC §3.3, "Where it runs"), MCP progress notifications,
and a `callback_url` argument on `tools/call` are TARGET. Today the
server starts the playbook on its own workers, and a client that cannot
wait polls the helpers.
```

{{#quiz ../quizzes/ch18-03.toml}}
