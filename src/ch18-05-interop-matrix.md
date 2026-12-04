# The Interop Matrix Across Runtimes

<span class="status status-partial">PARTIAL</span>

NoETL runs a playbook in three places ([Chapter 8](ch08-00-local-runtime.md)
and [Chapter 10](ch10-00-distributed-runtime.md)): the **local** runtime
(`noetl run -r local`), the **daemon** (`noetl subscribe`, which runs
what it receives on the same in-process runner by default), and the
**distributed** runtime (server and workers). This page puts the four
directions of this chapter against those three runtimes, one cell at a
time, each checked in code at the version named.

The local and daemon cells are checked at `noetl/cli` **v6.4.1** (the
version the book's examples pin) and are unchanged in v6.4.5. The
distributed cells are checked at server **v3.165.5**, worker
**v6.19.2** and noetl-tools **v4.7.3**, with the reference prod as
recorded in `noetl/ops` at `7695b1b`.

The page badge is PARTIAL because one cell is released but switched off
everywhere on record (playbook-bound agent tools on the cluster), the
distributed callback path refuses every callback on prod, and calls
*into* a local runtime from a cluster are not built.

## The matrix

| Direction | Local (`noetl run -r local`) | Daemon (`noetl subscribe`) | Distributed (server + workers) |
|---|---|---|---|
| **1. Call an MCP server** (`kind: mcp`) | REAL, cli v6.1.0, no gate. `server: mcp/<path>` refused before the run unless `NOETL_MCP_<SERVER>_ENDPOINT` or `NOETL_MCP_URL` is set | REAL, cli v6.1.0, same runner | REAL, server v3.153.0 gate `NOETL_TOOL_KIND_MCP`, any worker. **On** on the reference prod since 2026-11-11 |
| **2a. Agent step** (`kind: agent`, `framework: claude` or `remote`, `mcp_servers:`, `agents:`) | REAL, cli v6.1.0, no gate | REAL, same runner | REAL, gates `NOETL_TOOL_KIND_AGENT` (server v3.153.0) and `NOETL_WORKER_AGENT_TOOL` (worker v6.12.0). **On** on the reference prod's user pools since 2026-11-11 |
| **2b. `framework: claude-code`** | REAL (needs a signed-in `claude` binary on the machine) | same runner | **Refused** by design on every worker pool (`AgentTool::for_shared_pool`) |
| **2c. Agent tools bound to playbooks** (`tools: [{playbook: …}]`) | REAL: each call runs a sub-playbook in process. No 32-call cap; `max_turns` bounds the loop | same runner | **PARTIAL**: worker v6.14.0, `NOETL_WORKER_AGENT_PLAYBOOK_TOOLS` (off). **Off** on prod; the worker refuses the step |
| **3. Playbook as an MCP server** | REAL, `noetl serve`, cli v6.2.0: `POST /mcp` | REAL, `noetl subscribe --serve <addr>`, cli v6.2.0 | REAL, server v3.154.0, `POST /api/mcp` and `/api/mcp/{path}`, gate `NOETL_MCP_SERVER`. **On** on prod since 2026-11-10; no playbook exposed per the record |
| **4. Playbook as an agent** | REAL, `noetl serve`: `/api/agents/*`, callbacks to `--callback-origin` | REAL, `subscribe --serve` | REAL, server v3.155.0, gate `NOETL_AGENT_ENDPOINT`. **On** on prod since 2026-11-10; **callbacks refused** there (no origins), so callers poll |

## Where the runtimes differ

The four directions use the same code where they can. The MCP client,
the agent session and the remote-agent client are noetl-tools on every
runtime, and the serving surfaces answer the same JSON. The differences
are where a runtime cannot do what another can, or chose not to:

| | `noetl serve` / `subscribe --serve` (cli v6.4.1) | Server (v3.165.5) |
|---|---|---|
| MCP path | `POST /mcp` | `POST /api/mcp`, and `POST /api/mcp/{path}` for a `kind: Mcp` resource |
| Where exposed playbooks come from | A directory (`--playbooks`, DEFAULT `.`), rescanned on every request, at most 2,000 files | The catalog: the latest version of each playbook, queried on every request |
| Helper tools | `noetl.execution.status`, `noetl.execution.result` | Those two, and `noetl.execution.cancel` |
| Sync wait | DEFAULT 30 s, max 120 s | DEFAULT 30 s, max 120 s |
| How the playbook runs | In process, on the local runner. At most `--max-concurrent` (**DEFAULT 4**) at once; more get 503 | As an execution on the workers |
| Who may call | Loopback only by DEFAULT (`127.0.0.1:8765`). Any other address needs `--token-file`, and every route but `/healthz` then needs `Authorization: Bearer` | Not behind the server auth gate (same class as `/api/execute`); per-user rules are the gateway's (`GATEWAY_MCP_PROXY`, `GATEWAY_AGENTS_PROXY`, off on prod) |
| Agent tasks | In memory (the oldest finished dropped past 1,024), or with `--task-db FILE` (cli v6.3.0) in SQLite: survive a restart; working tasks rerun, at most 3 starts (at-least-once); owed callbacks delivered | The execution is durable (it is in the event log). The **callback** is not: the watcher lives in the server process |
| Callback origins | `--callback-origin` (repeatable; none refuses every `callback_url`) | `NOETL_AGENT_CALLBACK_ORIGINS` (unset refuses every `callback_url`) |

One consequence is easy to miss: with `--task-db`, `noetl serve` keeps
its owed callbacks across a restart, and the server does not.

`noetl serve` is a listener on the **local** runtime: each call runs
the playbook in that process. A daemon serves the same surface with
`noetl subscribe --serve <addr>` for as long as it runs (both commands in
`src/lib.rs`, the surface in `src/serve/mod.rs`, cli v6.4.1).

## Crossing runtimes

Because the inbound surfaces are plain HTTP and the outbound clients
speak them, the directions compose across runtimes:

```text
 local / daemon                                       cluster
 ──────────────                                       ───────
 kind: mcp ─────────── POST /api/mcp ───────────────► exposed playbook (a root execution)
 kind: agent ───────── POST /api/agents/send ───────► exposed playbook
   framework: remote,  GET  /api/agents/tasks/{id}
   protocol: noetl
                                                      kind: mcp ──► POST /mcp on noetl serve
                                                      (only if the worker can reach the
                                                       listener: loopback by default)
```

The authors' runs: the CLI's `tests/e2e/mcp_agents/run.sh` (**25/25**,
real processes, each direction crossing local and daemon) and the ops
kind test `ci/kind/e2e_agents_mcp_runtimes.sh` (**32/32**, including
local → cluster, on worker 6.12.0 and server 3.156.2). Both are MEASURED
by their authors on 2026-11-10 and 2026-11-11, n = 1 run each, as
reported in ai-meta `docs/rfc/interop-missing-tools-build-plan.md` and
the ops enablement record. The book has not re-run them.

## What is still TARGET

```admonish not-yet
- **Cluster → local or daemon calls.** A cluster reaches a laptop or an
  edge box only if that box's listener is reachable. A pull-based route
  (the daemon fetching work from an inbox) exists for the instance
  registry ([Chapter 17](ch17-00-cross-instance.md)), not for MCP or
  agent calls. Routing an MCP `tools/call` to a daemon is TARGET.
- **An orchestrator-driven agent loop**: one command per model turn,
  resumed from the recorded turns after a worker dies. Today the loop is
  one command, and a lost worker restarts it from turn 1 (18.2).
- **A durable server-side callback inbox** (`/api/callbacks`).
- **A2A streaming and push notifications**, and MCP progress
  notifications from `/api/mcp`.
```

These are design claims in ai-meta `docs/rfc/interop-topology-and-ai-mcp-playbooks.md`
and the build plan's status table ("Still TARGET", 2026-11-11). None has
released code at the versions above.

{{#quiz ../quizzes/ch18-05.toml}}
