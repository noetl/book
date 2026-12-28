# What Is Still TARGET

<span class="status status-target">TARGET</span>

The rest of this chapter describes what cross-instance execution does
today: two instances that trust each other, a playbook on A that imports
or delegates a playbook on B, and pins that hold both sides to one
answer per root. This section lists what it does **not** do. Each item
is checked against the released code. Most come from the design's own
list of what is still TARGET; idempotent delegation and the parked
worker slot come from reading the code, and are described in 17.2.

Most of the gaps share one cause. Delegation was built as a request
that A sends and then watches: A asks B to run a digest, and A's step
keeps asking A, which asks B, until B's run ends. Nothing travels the
other way on its own. B never tells A that it finished, A never tells B
that its caller gave up, and neither side records the other's run in a
form a graph query could follow. The first gaps below are the places
where that one-way design shows. The last ones are limits of what the
server and the CLI accept.

The badge is TARGET because none of these items is built. The chapter
as a whole stays PARTIAL: import and delegate are released, but the
catalog flags they need are off by default and not set in the prod
manifests recorded in `noetl/ops` ([17.0](ch17-00-cross-instance.md)).

## The gaps at a glance

| Gap | What happens today | Where it is decided |
|---|---|---|
| Push completion from B | A polls B, through A, every 2 s by default. A held wait of up to 10 s exists behind flags and is still a poll that A starts | 17.2 |
| Cross-instance cancel | Cancelling A's parent, or A's step timing out, leaves B's run going | 17.2 |
| Clock alignment | B's owner pin is B's watermark at A's first delegated call, not at A's root start | 17.3 |
| The ehgraph edge | A records the call in a table row; no graph edge joins A's call to B's execution | 17.2 |
| Batch delegation and `dedup` | `remote: delegate` with `dedup` is refused with 422; in a batch, the item fails and the batch reply is still 200 | 17.2 |
| Idempotent delegation | B does not dedupe by origin call id, so a retried call can run twice | 17.2 |
| A parked worker slot | A delegated await never parks, so A's worker slot stays busy for as long as the step waits on B | 17.2 |
| Local runtime and `serve` | The CLI and `noetl serve` refuse a remote reference by name | 17.5 |

## Push completion from B

When B finishes a delegated run, nothing tells A. A's waiting step
learns the result only by asking: every `poll_interval` (DEFAULT 2 s)
it reads `/api/catalog/remote/calls/{call_id}/status` on A, and A
turns that read into one signed request to B
([17.2](ch17-02-import-vs-delegate.md#what-waiting-costs)).

The held wait added in server v3.163.0 cuts how many asks there are,
but does not change who starts them. It needs three flags:
the worker's execution-wait flag, and `NOETL_CATALOG_REMOTE_PUSH`
on A and on B. Then A sends one signed request that B holds until the
run is terminal or 10 s pass (`MAX_PEER_WAIT_SECS`, DEFAULT). It is
still A that starts every request. B does not open a connection to A
when the run ends. So push completion, in the sense the design uses, is
still TARGET, and the held wait is PARTIAL: released, off by default,
and not set on prod.

Server v4.8.0's push delivery does not close this gap. It pushes a
*new task* from the instance task board to a `reach: push` instance
([17.1](ch17-01-instance-registry.md#push-delivery-v480-server569)).
It does not push a delegated execution's completion from B to A.

## Cross-instance cancel

A delegated run on B is a separate execution in B's own database. A's
cancel route, `POST /api/executions/{execution_id}/cancel`, writes a
cancellation event for the execution it names, on A. Nothing in the
remote path reads A's `noetl.catalog_remote_call` rows to find B's
execution and cancel it there. So cancelling A's parent does not cancel
B's run, and B keeps going.

The same holds when A's step gives up on its own. A delegated await is
never parked, so it waits on the blocking path. At noetl-tools v4.7.3
that path ignores the `timeout` key of a single `tool:` block for the
wait, and waits the DEFAULT 180 s with `return_result: true` (300 s
with the legacy `return_step`). With neither, the step does not wait.
From noetl-tools v6.0.2 that key is honoured. When the wait runs out,
the step fails with a timeout under `return_result`; under
`return_step` the tool returns a result with `status: "timeout"`.
Either way, B's run is not told
([17.2](ch17-02-import-vs-delegate.md#what-waiting-costs)).

## Clock alignment

On one server, a pin is a watermark: the largest `catalog_id` when the
root started. Across instances that number cannot be shared, because
B's catalog ids come from B's database
([17.3](ch17-03-pins-across-instances.md)). The owner pin works around
this by taking **B's** watermark at the moment of A's **first delegated
call** from that root, and holding it for every later call from the
same root.

That moment is not A's root start. If B registers a new version between
A's root start and A's first delegated call, the delegated run sees the
new version. Nothing tries to line the two instances up by clock, and
the design does not propose it. Within one root, the pin still holds
after that first call.

## The ehgraph edge

A's event log holds the parent step's events, and the step's
`call.done` carries the call id. The link from that call to B's
execution is one row in `noetl.catalog_remote_call` on A, with the
reverse row in `noetl.catalog_remote_exec` on B
([17.2](ch17-02-import-vs-delegate.md#what-a-records)). There is no
ehgraph edge from A's call to B's execution, so a topology query cannot
walk from one to the other. The instance graph can record a
`delegated_to` edge, but only when its topology writer is on (off by
default), and that edge is for a task handoff on the instance task
board, not for a catalog delegation.

## Batch delegation and `dedup`

A delegated call that carries `dedup` on the single execute route,
`POST /api/execute`, is refused with 422: "a delegated (remote:
delegate) call takes no dedup and is not batchable". Through the batch
execute route, `POST /api/execute/batch`, the same refusal happens
inside the batch handler, which catches each item's error. The
delegated item comes back with `status: "error"` and that message, the
other items still run, and the batch reply itself is 200, not 422. This
holds at server v3.165.5 and v4.11.8. The design's §12.5 says the batch
route is refused with 422; the page follows the code. Batching
delegated calls is TARGET.

## Idempotent delegation

Each `delegate` attempt on A mints a fresh `call_id`. B records
`origin_call_id` in `noetl.catalog_remote_exec`, but that column is
nullable and not unique, and the table's only key is `execution_id`.
B starts the run before it answers A. If A's request fails after that
point, B's run keeps going with no row on A pointing to it, and a retry
of the step makes B run the same digest again. A delegated call is
at-least-once on retry, so its targets should be idempotent
([17.2](ch17-02-import-vs-delegate.md#at-most-once-no-what-a-retry-does)).

## A parked worker slot

The server parks a `return_result` await, and frees the worker slot,
only for a fresh local child. A delegated call is never parked, even
when await parking is on, so A's worker slot is held
for as long as the step waits on B
([17.2](ch17-02-import-vs-delegate.md#what-waiting-costs)).

## The local runtime and `serve`

The local runtime and `noetl serve` refuse a remote reference by name
(cli v6.4.0). The refusal is real, but it is a refusal: letting them
follow a reference to another instance is TARGET
([17.5](ch17-05-runtimes.md)).

## Sources

- Gap list: ai-meta `docs/rfc/distributed-playbook-catalog.md` §12.5
  (push completion, cross-instance cancel, clock alignment, the ehgraph
  edge, batch delegation) and §12.3 (the local runtime and `serve`).
  The RFC is a design record; each gap was checked in the code.
  Idempotent delegation and the parked slot are from the code, as
  described in 17.2.
- Held wait, owner pin, call rows, `origin_call_id` and the batch and
  `dedup` refusal: `noetl/server` v3.165.5
  `src/services/catalog_remote.rs` (`PUSH_ENV`,
  `MAX_PEER_WAIT_SECS`, `origin_pin`, the `catalog_remote_exec`
  schema) and `src/handlers/execute.rs` (the `dedup`/batch refusal in
  `execute_one`, `fresh_local`). `catalog_remote.rs` is unchanged
  through server v4.11.8; `execute.rs` changed, but the cited refusal
  and `execute_batch` are the same at v4.11.8. The batch handler
  (`execute_batch`) turns an item's error into `status: "error"` and
  returns 200.
- Cancel: `noetl/server` v4.11.8 `src/handlers/executions.rs`
  (`cancel`) and `src/services/execution.rs` (`ExecutionService::cancel`),
  which write a cancellation event for the named execution only; no
  reference to `catalog_remote_call` outside `catalog_remote.rs`.
- Task-board `delegated_to` edge and its writer switch:
  `noetl/server` v4.11.8 `src/instances/graph.rs`.
- Push delivery: `noetl/server` v4.9.0 `src/instances/mod.rs`, as in
  17.1.
- Polling, timeout and slot costs: noetl-tools v4.7.3
  `src/tools/playbook.rs` (blocking wait timeout, `poll_interval`,
  `execution_wait_enabled`, the async start when neither
  `return_result` nor `return_step` is set, and the timeout result
  under `return_step`), as in 17.2. The `timeout` key of a `tool:` block is
  a named `ToolConfig` field (noetl-tools v4.7.3 `src/registry.rs`) and
  is honoured on the blocking path from noetl-tools v6.0.2
  (`f921e73`), first pinned by worker v7.0.0; checked at v6.7.0.
- CLI refusal: `noetl/cli` v6.4.5 and v9.28.0
  `src/playbook_runner.rs` (`refuse_remote_reference`), as in 17.5.
- Prod flags: `noetl/ops` `7695b1b`, as on the chapter opener.

{{#quiz ../quizzes/ch17-06.toml}}
