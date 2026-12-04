# `kind: agent`: Agent Steps

<span class="status status-real">REAL</span>

A `kind: agent` step runs a model's tool-use loop **inside one step**.
The step sends the prompt, the model answers with either a final answer
or a list of tool calls, the host runs the tools, sends the results
back, and repeats until the model gives a final answer or a budget runs
out. The final answer is the step's result.

The loop is noetl-tools' `AgentSession` (`src/tools/agent.rs`, v4.7.3,
unchanged since v4.7.1). The session keeps the message history as
plain JSON and is driven turn by turn by a host: the CLI's local runtime,
the worker's registry tool, or the worker's hosted loop (below).

```admonish info title="Gates"
On the distributed runtime it takes **two** switches. The server must
accept the kind (`NOETL_TOOL_KIND_AGENT=true`, server v3.153.0 and
later), and the worker must register the tool
(`NOETL_WORKER_AGENT_TOOL=true`, worker v6.12.0 and later,
`src/executor/command.rs:1909`). With only the server gate on, the
playbook registers but the worker fails the command as an unknown tool.
The reference prod has both on since 2026-11-11, the worker flag on the
user pools (`worker-rust-deployment-prod.yaml`,
`worker-auth-pool-deployment-prod.yaml` in `noetl/ops` at `7695b1b`).
The local runtime has no gate (cli v6.1.0 and later).
```

## Three frameworks

`framework:` is required, so a playbook written for something else is
refused instead of run here.

| `framework` | What runs | Where |
|---|---|---|
| `claude` | A native loop against the Anthropic Messages API. `auth:` is **required**; there is no ambient API key | every runtime |
| `claude-code` | The Claude Code CLI run headless, billed to whatever account that CLI is signed in to | local runtime only. The cluster worker registers `AgentTool::for_shared_pool()`, which refuses it |
| `remote` | No model here. The step is one call to an external agent: a NoETL agent endpoint (18.4) or an A2A agent | every runtime |

`endpoint:` overrides the API base URL. The source comment limits it to
tests and API-compatible gateways.

## Three tool sources

A `framework: claude` agent can be given tools three ways:

```yaml
- step: triage
  tool:
    kind: agent
    framework: claude
    model: claude-sonnet-5-5
    system: You triage incidents.
    prompt: "Summarise what is wrong at {{ workload.site }}."
    max_turns: 6                   # model calls before the step fails (DEFAULT 8)
    auth: { type: api_key, credential: anthropic }   # keychain alias
    mcp_servers:                   # 1. an MCP server's tools
      - name: netmon
        endpoint: https://mcp.example.com/mcp
        auth: { type: bearer, credential: netmon_mcp }
        tools: [site.lookup]       # allowlist; unset exposes every tool listed
    agents:                        # 2. a remote agent as one tool
      - name: echo_agent
        endpoint: https://noetl.example.com
        agent: team/agents/echo    # the agent's playbook path (18.4)
        timeout: 120
    tools:                         # 3. a playbook as a tool
      - name: list_devices
        description: List the devices at one site.
        input_schema: { type: object, properties: { site: { type: string } } }
        playbook: team/tools/list_devices
  next: [ { step: end } ]
```

1. **`mcp_servers:`** The session lists each server's tools at start and
   offers them to the model as `<name>__<tool>` (characters outside
   `[A-Za-z0-9_-]` become `_`, cut to 64). The session answers these
   calls itself. Per-request timeout **DEFAULT 60 s**, clamped to 1–600
   (`agent.rs:464`).
2. **`agents:`** Each entry becomes one tool. Over `protocol: noetl`
   (DEFAULT) the session sends `POST {endpoint}/api/agents/send` and
   polls `GET {endpoint}/api/agents/tasks/{task_id}`, starting at 0.5 s
   and doubling to at most 5 s, until the task ends or its `timeout`
   (**DEFAULT 120 s**, max 3600) passes (`remote_agent.rs`). An empty
   `description` is filled from the agent's card. `protocol: a2a` speaks
   a subset of A2A: `message/send`, then `tasks/get`, text in, text and
   data out, no streaming and no push.
3. **`tools:`** with `playbook: <path>`. The host runs the playbook and
   returns its result. This is the source that depends on the runtime:
   the CLI runs it as a sub-playbook; the cluster refuses it unless the
   worker hosts the loop (below).

A failed tool call, from any source, comes back to the model as an
`is_error` tool result, not a failed step, so the model can recover. On
the worker, a tool name the model invents fails the step ("model
requested undeclared tool").

The model's tool input is untrusted data. The CLI passes it to a
sub-playbook as `workload.*` verbatim, never template-rendered, and
defangs `{{` markers so the child's renderer cannot expand them
(`noetl/cli` v6.4.1 `src/playbook_runner.rs`, `run_agent_tool_call`).

## `framework: remote`

```yaml
- step: ask
  tool:
    kind: agent
    framework: remote
    remote:
      endpoint: https://noetl.example.com   # base URL for protocol noetl
      protocol: noetl                       # or a2a (then the JSON-RPC URL)
      agent: team/agents/echo
      timeout: 120
    input: { who: book }                    # noetl: an object; a2a: text or JSON
  next: [ { step: end } ]
```

This is the shape of the kind test `ci/kind/agents/d2_remote_noetl.yaml`
in `noetl/ops`, with the in-cluster address replaced. With `input`
unset, the step sends `{prompt}` (`noetl`) or the `prompt` text (`a2a`).
On the cluster the server delivers a step's `input:` to the tool as
`args`; noetl-tools accepts both names.

## Budgets the model cannot change

| Limit | Value | Where |
|---|---|---|
| `max_turns`: model calls per step | **DEFAULT 8**; `0` is refused | `agent.rs:79` |
| `max_tokens` per model call | **DEFAULT 4096** | `agent.rs:83` |
| HTTP timeout per model call (the tool's `ToolConfig.timeout`) | **DEFAULT 300 s** | `agent.rs:429` |
| Tool calls per step, hosted loop only | **DEFAULT 32** (`NOETL_AGENT_MAX_TOOL_CALLS`) | worker `agent_host.rs:50` |
| Wait per playbook-bound child, hosted loop only | **DEFAULT 180 s** (`NOETL_AGENT_TOOL_TIMEOUT_SECS`) | worker `agent_host.rs:51` |

`agent.rs` is noetl-tools v4.7.3 `src/tools/agent.rs`; `agent_host.rs`
is `noetl/worker` v6.19.2 `src/executor/agent_host.rs`.

`max_turns` is checked before each model call: once the session has
made that many calls without a final answer, the step fails with "agent
did not finish within max_turns".

```admonish warning title="The 32-call budget is not on every path"
`NOETL_AGENT_MAX_TOOL_CALLS` and `NOETL_AGENT_TOOL_TIMEOUT_SECS` are read
only by the worker's **hosted** loop (`src/executor/agent_host.rs`),
which runs only when `NOETL_WORKER_AGENT_PLAYBOOK_TOOLS=true` and the
step has a playbook-bound tool. The registry path, which is what the
reference prod runs, and the CLI's loop do not cap tool calls: there the bound is `max_turns` model calls, and the number of
tool calls the model asks for in each turn. Each MCP or remote-agent
call is still bounded by its own timeout.
```

## Playbook-bound tools on the cluster

```admonish partial title="Released, off by default, off on prod"
Worker **v6.14.0** (`noetl/worker` commit `6bd273b`, build plan item 8)
can host the loop itself, so `tools:` entries bound to playbooks work on
the cluster. It needs `NOETL_WORKER_AGENT_PLAYBOOK_TOOLS=true` on top of
both gates. The flag is not set in any prod manifest in `noetl/ops` at
`7695b1b`, and the enablement record says "Playbook-bound agent `tools:`
are refused on the cluster". Without the flag the worker refuses such a
step before the first model call.
```

With the flag on (`agent_host.rs`, worker v6.19.2):

- Each playbook-bound call starts a **child execution** through the
  control plane: `kind: playbook`, `return_result: true`, the agent's
  execution as parent, `timeout` set to the 180 s budget. The child is
  routed and claimed like any execution, on the pool its playbook
  targets. Its result is the next turn's tool result. An optional
  `result_step:` on the tool entry picks the child step whose result is
  returned; without it, the child's last step result is used.
- Calls run **one after another**, in the order the model listed them.
- Every turn and call is an event on the agent's execution:
  `agent.turn` (turn, outcome, the calls), `agent.tool_call` (tool,
  binding, playbook, child execution id, `is_error`, `duration_ms`, and
  2 KiB previews of input and result) and `agent.final` (turns, tool
  calls, child ids, duration, or `refused: tool_call_budget`).
- Call 33 ends the step: `agent.final` with `refused: tool_call_budget`,
  and the step fails.
- **Not durable.** The loop lives in one command on one worker. If that
  worker dies mid-loop, the step retries from the first turn, and
  children that already ran **run again**. An orchestrator-driven loop
  that resumes from the recorded turns is TARGET.

## What a long agent step costs

The step holds its worker slot for **the whole loop**: every model call
and every awaited tool, including every playbook-bound child (the
resource model at server v3.165.5, kind `agent`, `holds_slot`). On the
hosted path the upper bound from the DEFAULTs is:

```text
  32 tool calls × 180 s per child          = 5,760 s = 96 min of waiting
+  8 model calls × 300 s HTTP timeout      = 2,400 s = 40 min
                                           ≈ 136 min of one held slot
```

That is arithmetic from DEFAULT values, not a measurement
(NOT_YET_MEASURED). The often-quoted "96 minutes" counts only the
children. A worker has **4** slots by DEFAULT (`WORKER_MAX_CONCURRENT`),
so one worst-case agent step pins a quarter of a worker for over two
hours. The only measured agent latency in the resource model is a
candidate small model on unoptimised local serving, **p50 9.2 s / p95
13.1 s per turn** (MEASURED by the `noetl/travel` project, local, n not
stated). A hosted-model call inside a real playbook step is
NOT_YET_MEASURED.

GUIDANCE: keep agent steps short. Lower `max_turns` on the step, and
the two worker budgets on pools that run hosted agents. Work that takes
minutes belongs in a playbook the agent's caller runs after the agent
step, not in a tool the agent waits on.

{{#quiz ../quizzes/ch18-02.toml}}
