# Dispatching to a Server

<span class="status status-real">REAL</span>

## `--dispatch server`

By default each message runs a playbook **locally**
(`--dispatch local`). With `--dispatch server`, the daemon instead
sends each message to a NoETL server as `POST /api/execute`
(`--server-url`, or the resolved base URL). The daemon becomes an
**ingress**: it listens at the edge and the cluster does the work.
That is how you run playbooks with `python`, `postgres` or `loop:`
from a subscription the cluster cannot reach directly. Combined with
the spool, messages survive a server outage.

## `noetl serve`: MCP and agents, locally

```console
$ noetl serve --playbooks ./playbooks
```

`noetl serve` scans a directory, recursively and on every request, for
playbooks that opt in with `metadata.expose`
([4.1](ch04-01-header.md)). It publishes them as:

- an **MCP server**: `POST /mcp`, one MCP tool per playbook with
  `expose.mcp`;
- **agents**: `/api/agents/*`, for playbooks with `expose.agent`, with
  callbacks to origins allowed by `--callback-origin`.

Defaults and limits (CLI v6.4.1 `noetl serve --help`):

| Option | Default |
|---|---|
| `--listen` | `127.0.0.1:8765`. Any non-loopback address needs `--token-file` |
| `--max-concurrent` | 4 playbooks at once; more are refused with 503 |
| `--task-db` | none: agent tasks are **in memory** and lost on restart |

`--task-db <file>` keeps agent tasks in **SQLite**, so they survive a
restart: finished tasks stay readable, working ones are rerun, and
owed callbacks are delivered. It was added in **CLI v6.3.0**
(2026-11-11, CHANGELOG "serve: durable agent tasks with --task-db").

`noetl subscribe --serve <addr>` serves the same surface for as long
as the daemon runs. [Chapter 18](ch18-00-mcp-and-agents.md) covers MCP
and agents in depth, including the server-side equivalents, which are
gated.

### Pub/Sub push webhooks (CLI v9.20.0)

`noetl serve --webhooks` also serves `POST /hooks/<path>` for playbooks
with `metadata.expose.webhook`. From **v9.20.0** (cli#168) a route can
take Google Pub/Sub **push** deliveries (`src/serve/pubsub.rs`,
`src/serve/google_oidc.rs`, CLI v9.21.0):

```yaml
metadata:
  expose:
    webhook:
      path: orders/events          # POST /hooks/orders/events
      format: pubsub_push
      auth:
        kind: google_oidc
        service_accounts: [orders-push@example-project.iam.gserviceaccount.com]
        audience: https://orders.example.com/hooks/orders/events
      timeout: 30                  # keep below the ack deadline
      input_schema:                # required on every route; checks the decoded data
        type: object
        required: [order_id]
```

The route accepts a request only with a Google-signed ID token in
`Authorization: Bearer`:

- an RS256 signature that verifies against the `kid` it names, from
  Google's published keys (JWKS);
- `iss` is `accounts.google.com` or `https://accounts.google.com`;
- `exp` not passed and `iat` not in the future, each with 60 s of skew;
- `aud` equal to the route's audience: `audience:`, else
  `--public-url` + `/hooks/<route>`, never the request's `Host` header;
- `email_verified` true, and `email` in `service_accounts`.

Every token failure is the same `401`. If the keys cannot be fetched at
all, the answer is `503`.

The push envelope (Pub/Sub's default, wrapped format) becomes the
workload. Its values are typed, `{{` is defanged, and nothing is
template-rendered:

| Workload key | From the envelope |
|---|---|
| `workload.message.data` | `message.data`, base64-decoded: JSON when it parses, else text |
| `workload.message.attributes` | `message.attributes` (strings, at most 100) |
| `workload.message.message_id`, `publish_time` | `messageId`, `publishTime` (both required) |
| `workload.message.ordering_key`, `delivery_attempt` | when present |
| `workload.subscription` | `subscription` (required) |

`input_schema:` is required, as on every webhook route, and checks the
decoded data, not the envelope (`src/serve/webhook.rs`). Pub/Sub
treats `102`, `200`, `201`, `202` and `204` as an ack and anything else as
a nack, which it redelivers:

| Outcome | Status |
|---|---|
| the run finished | `204` (ack) |
| a redelivery of a message whose run finished | `200` without a new run (ack) |
| the run failed / timed out | `500` / `504` (redelivered) |
| a redelivery while the first run is still going | `409` (redelivered) |
| a bad envelope / data against `input_schema` | `400` / `422` (redelivered; set a dead-letter topic) |

The route keys idempotency on the message id within its subscription,
and a failed run releases the key. The keys are held per instance, so
keep the playbook's writes idempotent too. A `pubsub_push` route must be
`mode: sync`: a `202` would ack the message before the run.

## Check your understanding

{{#quiz ../quizzes/ch09-03.toml}}
