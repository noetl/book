# A Playbook as an Agent

<span class="status status-real">REAL</span>

A NoETL server can also present a playbook as an **agent**: something
with a card that says what it does, a way to send it a task, and a way
to learn how the task ended, either by polling or by a callback. The
"agent" is the playbook. Nothing resident answers: a task is one
execution, started when it is sent.

The server side is `src/handlers/agent_endpoint.rs`, first released in
**server v3.155.0** (commit `b782d430`, build plan item 7) and checked at
v3.165.5. It is mounted only when `NOETL_AGENT_ENDPOINT=true` (strict,
`src/main.rs:63`). The reference prod has it on since 2026-11-10, with
`NOETL_AGENT_CALLBACK_ORIGINS` **unset**, so every callback is refused
and callers poll (`noetl/ops` as-built record, `7695b1b`).

## The routes

| Route | Answer |
|---|---|
| `GET /api/agents` | The cards of every playbook with `metadata.expose.agent` |
| `GET /api/agents/cards/{path}` | One card, or 404 |
| `POST /api/agents/send` | `{agent, input, callback_url?, deadline_secs?}` → **202** `{task_id, agent, status: "submitted", callback_token?}` |
| `GET /api/agents/tasks/{task_id}` | `{task_id, agent, status, result \| error}` |

**The task id is the execution id.** Everything that already works on an
execution, such as the event log, `GET /api/executions/{id}` and the
gateway's owner check, works on a task. The task route answers for any
execution id it is given, with the agent's `result_step` when the
execution's playbook declares one.

Task states use the A2A vocabulary: `PENDING` and `STARTED` are
`submitted`, `COMPLETED` is `completed`, `FAILED` is `failed`,
`CANCELLED` is `canceled`, anything else is `working` (`task_state`). A
completed task carries `result`, chosen the same way as for `/api/mcp`
(18.3) and sanitized. A failed one carries the first `error` its events
hold.

## Opting a playbook in

```yaml
metadata:
  name: troubleshoot
  path: team/agents/troubleshoot
  expose:
    agent:
      card:
        name: team-troubleshooter            # required
        description: Answers network questions.   # required
        version: "1"                         # optional
        skills:                              # optional: strings, or mappings with an id
          - { id: network-troubleshooting, name: Network troubleshooting }
      input_schema:                          # required unless expose.mcp.input_schema is set
        type: object
        properties: { question: { type: string } }
        required: [question]
      result_step: analyze                   # optional
```

The keys match the server's DSL manifest (`metadata_extensions`, path
`metadata.expose.agent`) and the module doc of `agent_endpoint.rs`. The
input schema follows the same rule as the MCP one: written by hand, and
the argument allowlist (it uses the same `check_arguments`). A playbook
exposed both ways can state the schema once, under `expose.mcp`; the
agent block falls back to it.

The playbook's body can be anything. When it is a `kind: agent` step
(18.2), the result is an agent in the usual sense. When it is a
deterministic workflow, the caller cannot tell the difference, which is
often the point.

A card looks like this (the fields are fixed in `card()`):

```json
{
  "name": "team-troubleshooter",
  "description": "Answers network questions.",
  "version": "1",
  "agent": "team/agents/troubleshoot",
  "skills": [ { "id": "network-troubleshooting", "name": "Network troubleshooting" } ],
  "inputSchema": { "type": "object", "properties": { "question": { "type": "string" } }, "required": ["question"] },
  "defaultInputModes": ["application/json"],
  "defaultOutputModes": ["application/json"],
  "capabilities": { "callbacks": true, "streaming": false },
  "endpoints": { "send": "/api/agents/send", "task": "/api/agents/tasks/{task_id}" }
}
```

It borrows A2A's card fields **without claiming A2A conformance**: the
send is NoETL's own `POST /api/agents/send`, not A2A's JSON-RPC. A
`kind: agent` step reaches it with `framework: remote` and
`protocol: noetl`, or lists it under `agents:` (18.2).

## Sending a task

`POST /api/agents/send` checks everything before it starts anything:

| Check | Refusal |
|---|---|
| `agent` (the playbook path) present | 400 |
| An exposed agent at that path | 404 "no such agent" |
| `input` passes the schema | 422 |
| `deadline_secs`, if given, is 1–3600 | 400 |
| `callback_url`, if given, is allowed (below) | 400 |
| Fewer than **256** callbacks pending on this server (`MAX_WATCHERS`) | 503 "poll the task instead" |
| The execution starts | 502 |

A refused callback therefore never leaves an orphan run behind.

## Poll, or be called back

**Polling always works.** `GET /api/agents/tasks/{task_id}` until the
status is `completed`, `failed` or `canceled`. NoETL's own client
(`framework: remote`) polls starting at 0.5 s and backing off to 5 s
(18.2).

**A callback** is opt-in per task and per server:

```text
 caller                              server                           receiver
 ──────                              ──────                           ────────
 POST /api/agents/send
   callback_url: https://hooks.example.com/noetl
                            ───────► origin in NOETL_AGENT_CALLBACK_ORIGINS?
                                     start the playbook
 ◄─── 202 {task_id, callback_token}  spawn a watcher (in process)
                                     poll the task every 1 s
                                     … until terminal, or deadline_secs
                                     POST callback_url ─────────────► check Bearer == callback_token
                                       Authorization: Bearer <token>
                                       x-noetl-task-id: <task_id>
                                       body: the task, as GET returns it
```

The rules, all in `agent_endpoint.rs`:

- **Destinations are an allowlist of origins.** The URL's
  `scheme://host[:port]` must be listed in `NOETL_AGENT_CALLBACK_ORIGINS`
  (comma-separated). **Unset or empty refuses every `callback_url`**
  ("callbacks are not enabled on this server …; poll the task
  instead"). The URL must be `http` or `https` and carry no credentials.
  Redirects are not followed. This keeps the server from being used to
  reach arbitrary internal addresses.
- **The token is per task.** A random 256-bit, URL-safe token, minted for
  this task and returned only in the 202. The receiver compares the
  bearer with it and shares no key with the server.
- **The watcher waits** for the task to end or for its deadline
  (**DEFAULT 15 min**, max 60 min, `deadline_secs`). At the deadline it
  sends `status: "working"` with an error that says to poll.
- **Delivery is best effort.** Up to **4** attempts with a 10 s client
  timeout, backing off 1 s, 2 s, 4 s. A 2xx ends it. A 4xx other than
  408 or 429 also ends it, because a retry cannot change it.
- **It does not survive a restart.** The watcher is a task in the server
  process. If the server restarts, the callback is never sent, and the
  caller must poll. That is the one place this design keeps state
  outside the event log (18.0).

```admonish note title="The RFC said otherwise; the code wins"
The interop RFC (§3.3, §4) and the build plan's item 7 describe a card at
`GET /api/agents/{path}/card`, an A2A-style `tasks/send`, and callbacks
through a durable `/api/callbacks` with single-use HMAC tokens. The
released server serves cards at `/api/agents/cards/{path}`, takes
`POST /api/agents/send`, and signs callbacks with a random per-task
bearer delivered by an in-process watcher. The build plan lists the
durable callback inbox as a follow-up, so it is TARGET.
```

## Who may call it

Like `/api/mcp`, the agent routes are not behind the server's auth gate.
They are listed in `tests/auth_gate_wiring.rs` `PUBLIC_BY_DESIGN` as
"the execute + status capability of `execution_routes`, narrowed". The
gateway's `/noetl/agents/*` (gateway v3.22.0 and later,
`src/agents_proxy.rs`, behind `GATEWAY_AGENTS_PROXY=true`) adds the
per-user rules: the card list filtered to what the user may start, 404
for an agent they may not start, `input` bound to their session, guests
held to the guest run limits, tasks readable only by the user who
started them, and `callback_url` refused with 403 for everyone but
administrators. The reference prod has that proxy **off** per the
`noetl/ops` record.

Releasing an agent publicly is therefore a decision about the gateway as
much as about the playbook.

{{#quiz ../quizzes/ch18-04.toml}}
