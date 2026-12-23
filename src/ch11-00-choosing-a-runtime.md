# Choosing a Runtime, and When Not to Use NoETL

<span class="status status-real">REAL</span>

The same playbook grammar runs in three places. They are not
interchangeable. This page puts them side by side, with each cell tied
to the chapter or source it comes from. Sections 11.1–11.7 then ask
the earlier question: whether NoETL is the right tool at all, compared
with a program, an existing tool, an AI agent, an MCP server or a
microservice. The versions each column was checked at are listed
under [Sources](#sources).

## At a glance

| | Local (`noetl run -r local`) | Daemon (`noetl subscribe` / `serve`) | Distributed (server + workers) |
|---|---|---|---|
| **Runs where** | in the CLI process | in a long-running CLI process | on a NoETL server's worker pools |
| **Started by** | you, once | each message, timer tick or HTTP call | `POST /api/execute`, the gateway, another playbook |
| **Tool kinds** | 11 local kinds; **no** `python`, `postgres`, `workbook`, …: refused up front ([8.2](ch08-02-local-kinds.md)). At CLI v9.26.0 there are 15: `postgres` and `python` run locally (`postgres` from v9.3.0, `python` from v9.25.0), and a `kind: workbook` reference runs as the action it names (from v9.0.0) | the same as local, unless `--dispatch server` ([9.3](ch09-03-dispatch-to-server.md)): with `--dispatch local` it runs the playbook in-process with the same `PlaybookRunner` as `noetl run -r local` (cli `src/subscribe/dispatch.rs`), so the v9.26.0 local kinds apply to it too | 19 kinds accepted by default (server v4.1.3), plus `agent` and `mcp` behind flags; six retired kinds are always refused ([5.1](ch05-01-tool-kinds.md)) |
| **`loop:`** | runs once at CLI v6.4.1, one item at a time from v9.0.0 ([8.3](ch08-03-local-iteration.md)) | runs once at CLI v6.4.1, one item at a time from v9.0.0 (local runtime) | sequential, parallel, cursor ([6.3](ch06-03-loop.md)) |
| **Tool lists** | parse error at CLI v6.4.1; runs in order from v9.0.0 ([5.2](ch05-02-ordered-tool-list.md)) | parse error at CLI v6.4.1; runs in order from v9.0.0 (local runtime) | one `task_sequence` command ([5.2](ch05-02-ordered-tool-list.md)) |
| **Passing values** | step `vars:` (deprecated from v6.4.6, still applied through 9.x); from CLI v9.0.0 also step `set:` and router-arc `set:` | step `vars:` (deprecated from v6.4.6, still applied through 9.x); from CLI v9.0.0 also step `set:` and router-arc `set:` (local runtime) | step `set:` ([4.2](ch04-02-workload-and-templating.md)) |
| **Concurrency** | none: targets run one after another ([8.1](ch08-01-in-process-interpreter.md)) | one message at a time; `serve` runs up to 4 playbooks at once (`--max-concurrent`, DEFAULT) ([9.3](ch09-03-dispatch-to-server.md)) | replicas × slots. The user pool is 8 slots at minimum and 80 at maximum, the system pool 4 (DEPLOYED, resource model `concurrency.pools`, as of 2026-11-11) |
| **Durability** | none. The optional event buffer is a record, not a resume point ([8.4](ch08-04-event-buffer.md)) | the local_disk spool survives outages; `--task-db` keeps agent tasks ([9.2](ch09-02-spool-and-trail.md), [9.3](ch09-03-dispatch-to-server.md)) | an append-only event log; state is folded from it ([3.2](ch03-02-event-sourcing.md)) |
| **Credentials** | the local store, `noetl credential` ([4.4](ch04-04-keychain.md)); from CLI v9.22.0 also the playbook's own root `keychain:` | a `--credential` file for the source; the local store for steps, and from CLI v9.22.0 the playbook's root `keychain:` | the keychain, resolved on the worker ([4.4](ch04-04-keychain.md)) |
| **Fixed cost per step** | small: in-process, no bus | the same as local per run | ~4.5 s per step on prod in 2026-08 (MEASURED, resource model); hops ~9–15 s ([7.2](ch07-02-what-a-hop-costs.md)) |
| **Needs** | the CLI | the CLI (and a message source, unless `timer`) | a server, a bus and worker pools ([Chapter 10](ch10-00-distributed-runtime.md)) |
| **Refuses or ignores** | at CLI v6.4.1: non-local kinds (refused); `loop:`, bare-name `next`, `set:` (ignored) ([8.1](ch08-01-in-process-interpreter.md)). Bare-name `next` is routed from v6.4.6; from v9.0.0 `loop:`, `set:` and tool lists are applied, a parallel loop runs sequentially, and `loop.spec.mode: cursor`, tool `eval:` and tool `spec.policy` are refused at load time; non-local kinds are still refused | the same as local (local runtime) | `case:` blocks; retired kinds (always refused); gated kinds and features unless their flags are on ([5.1](ch05-01-tool-kinds.md), [4.1](ch04-01-header.md)) |

```admonish warning title="Mind the per-step cost figure"
"~4.5 s per step" is a 2026-08 measurement of one playbook on prod.
The resource model warns that several of its figures "predate later
dispatch fixes". A later latency-reduction plan, merged on 2026-11-17,
reports ~0.95 s per step on prod on 2026-11-02 (n = 4). Treat both as dated
measurements and measure your own cluster
([Chapter 22](ch22-00-orchestration-overhead.md)).
```

## How to choose

1. **Does it need `python`, `postgres` or another cluster-only kind, or
   real `loop:` fan-out?** (At CLI v6.4.1 `python` and `postgres` are
   cluster-only. Later CLIs run both locally (`postgres` from v9.3.0), as the Tool kinds row says, and run a sequential
   `loop:` item by item, never in parallel.) Then distributed, or the daemon with
   `--dispatch server`.
2. **Is it triggered by messages, a schedule or HTTP calls, on one
   machine?** The daemon.
3. **Is it a one-off, a CI check or a fast edit-and-run loop, using
   local kinds?** Local.
4. **Must it run on both?** Write it for the server's rules, then
   check it against the local differences table
   ([8.1](ch08-01-in-process-interpreter.md)) before trusting a local
   run.

## Sources

- Versions: **CLI v6.4.1**, **server v3.161.2** (resource model
  `as_of` 2026-11-11), worker v6.15.0. The distributed tool-kind counts
  in the table are **server v4.1.3**. Later CLI behaviour is tied to
  the release named in each cell.
- The ~0.95 s per-step figure (prod, 2026-11-02, n = 4) is from the
  latency-reduction plan, ai-meta PR
  [#556](https://github.com/noetl/ai-meta/pull/556)
  (`docs/rfc/latency-reduction-plan.md`), merged on 2026-11-17.

## Check your understanding

{{#quiz ../quizzes/ch11-00.toml}}
