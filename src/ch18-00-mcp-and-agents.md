# MCP and Agents

<span class="status status-real">REAL</span>

NoETL meets the AI tooling ecosystem in four directions. A playbook can
**call** an MCP server or an agent, and a playbook can **be** an MCP tool
or an agent that something else calls:

```text
                    outbound (a step calls out)
   playbook ──── kind: mcp ─────────────►  any MCP server
   playbook ──── kind: agent ───────────►  a model (Anthropic Messages API),
                                           its MCP servers and remote agents

                    inbound (something calls a playbook)
   MCP client ── POST /api/mcp ─────────►  playbooks with metadata.expose.mcp
   agent / app ─ POST /api/agents/send ─►  playbooks with metadata.expose.agent
```

Every code fact in this chapter was checked against **`noetl/server`
v3.165.5**, **`noetl/tools` v4.7.3** (the agent and MCP sources are
unchanged since v4.7.1, which is the version **`noetl/worker` v6.19.2**
pins exactly), **`noetl/worker` v6.19.2**, **`noetl/cli` v6.4.5** (the
book's examples pin v9.26.0, which
contains the MCP and agent code checked here, as v6.4.1 already did) and **`noetl/gateway` v3.22.2**. Prod facts come from
the dated as-built record in `noetl/ops` at `7695b1b` (2026-11-30),
which is a record in a repository, not a live read of the cluster.

## What exists today

| Piece | First release | Switch (default) | Reference prod, per the as-built record |
|---|---|---|---|
| `kind: mcp` and `kind: agent` accepted by the server | server v3.153.0 | `NOETL_TOOL_KIND_MCP`, `NOETL_TOOL_KIND_AGENT` (off) | **on** since 2026-11-11 |
| `kind: agent` registered on the worker | worker v6.12.0 | `NOETL_WORKER_AGENT_TOOL` (off) | **on** on the user pools since 2026-11-11 |
| `kind: mcp` on the worker | runs on any worker (noetl-tools `McpTool`) | none on the worker | on (needs only the server gate) |
| Playbook as an MCP server, `POST /api/mcp` | server v3.154.0 | `NOETL_MCP_SERVER` (off) | **on** since 2026-11-10; no playbook opted in per the record |
| Playbook as an agent, `/api/agents/*` | server v3.155.0 | `NOETL_AGENT_ENDPOINT` (off) | **on** since 2026-11-10; callbacks refused (no origins) |
| Playbook-bound agent tools on the cluster | worker v6.14.0 | `NOETL_WORKER_AGENT_PLAYBOOK_TOOLS` (off) | **off** |
| Local runtime: `kind: mcp`, external agents | cli v6.1.0 | none | n/a |
| `noetl serve` (MCP + agents on the local runtime and daemon) | cli v6.2.0 | none (loopback by default) | n/a |
| Gateway routes `/noetl/mcp`, `/noetl/agents/*` | gateway v3.21.0, v3.22.0 | `GATEWAY_MCP_PROXY`, `GATEWAY_AGENTS_PROXY` (off) | **off** |

Every switch above is a strict `== "true"` check: `1`, `yes` or `TRUE`
leave it off. The server reads its switches once at start, so changing
one takes a restart. Unset means the kind is refused at registration
and at execute, or the route does not exist.

The chapter badge is REAL because the four directions are released and
switched on in a documented deployment: the `noetl/ops` as-built
manifests (`ci/manifests/noetl/server-rust-embedded-sts-prod.yaml`,
`worker-rust-deployment-prod.yaml`) and the enablement record
`ci/manifests/noetl/agents-mcp-prod/README.md` (applied 2026-11-11). Two
parts are not on there, and the pages say so where they come up:
playbook-bound agent tools on the cluster (released, off, so PARTIAL),
and agent callbacks (on, but with no allowed origin every callback is
refused, so callers poll).

```admonish warning title="On is not the same as in use"
The ops note `ci/manifests/noetl/interop-config/README.md` calls the
inbound routes "live but inert": no playbook declares
`metadata.expose.mcp` or `expose.agent`, so `/api/mcp` lists only its
three helper tools and `/api/agents` lists no cards. Exposing a playbook
is a registration, not a flag, so this can change without a manifest
change. The book has no live read.
```

## The execution-model rule

NoETL's execution model (ai-meta `agents/rules/execution-model.md`)
says playbooks are ephemeral blueprints: "Invoked on demand; no
resident state between invocations beyond what the event log records." The MCP and
agent code follows it, and the places where it bends are worth knowing:

- **No resident MCP server.** `/api/mcp` is a route on the existing
  server, not a separate process. It rebuilds its tool list from the
  catalog on **every** `tools/list` and `tools/call`
  (`ServerBackend::registry`, `src/handlers/mcp_server.rs`), and issues
  no MCP session id. A call is an ordinary execution.
- **No resident agent.** A `kind: agent` step is one command on one
  worker. The conversation lives in that command's memory and ends with
  it. An exposed "agent" is a playbook started per request.
- **Where it bends.** The agent loop is not durable: if the worker dies
  mid-loop, the step retries from the first turn (18.2). The server's
  callback watchers are in-process tasks that do not survive a restart
  (18.4). `noetl serve` is, by design, a long-running listener on a
  laptop or edge box (18.5).

## The map of this chapter

- [18.1](ch18-01-kind-mcp.md) **`kind: mcp`.** One JSON-RPC call to an
  MCP server: endpoint resolution, credentials, timeouts, errors.
- [18.2](ch18-02-kind-agent.md) **`kind: agent`.** The model loop, its
  three tool sources, `framework: remote`, the budgets, and what a long
  agent step costs in worker slots.
- [18.3](ch18-03-playbook-as-mcp.md) **A playbook as an MCP server.**
  `metadata.expose.mcp`, `sync` and `async`, the helpers, `kind: Mcp`
  with `serve: true`.
- [18.4](ch18-04-playbook-as-agent.md) **A playbook as an agent.**
  Cards, tasks, polling, and callbacks behind an origin allowlist.
- [18.5](ch18-05-interop-matrix.md) **The interop matrix.** Local,
  daemon and distributed against the four directions, cell by cell.

[Chapter 19](ch19-00-project-mcp-agent.md) builds one of each: a
playbook exposed as an MCP tool, and an agent step that calls it.

{{#quiz ../quizzes/ch18-00.toml}}
