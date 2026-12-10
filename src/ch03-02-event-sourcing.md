# Event Sourcing: The Log Is the Truth

<span class="status status-real">REAL</span>

Every execution has an **event log**: a sequence of records, one for
each thing that happened. "The execution started." "This step's
command was issued." "A worker claimed it." "It completed with this
result." The log is **append-only**. Events are added, not edited in
place. A server comment puts the rule strongly: the event log "is
append-only, immutable, and never purged"
(`src/services/secret_material.rs`, server v4.10.1). That is why
registration refuses inline secrets ([4.4](ch04-04-keychain.md)): once
something is in the log, you cannot clean it up.

Two exceptions exist at v4.10.1, and neither is on by default:

- **Retention.** The cleanup policy has an `event_retention_days`
  setting. It defaults to `0`, which skips the event log entirely. Set
  deliberately, it drops whole old `noetl.event` partitions, and the
  executions in them can no longer be replayed
  (`CleanupPolicy`, `src/services/internal.rs`).
- **A guarded repair.** A backfill fills a missing
  `parent_execution_id` column on existing events. It writes only where
  the column is still empty, and only when two independent sources
  agree on the value; it is a dry run unless asked to apply
  (`src/handlers/ehdb_parent_backfill.rs`).

## State is a fold over events

NoETL does not keep an "execution status" record that it updates in
place. An execution's state (a `WorkflowState`) is a **fold** of its
events: apply each event in order and you get the state. When the
orchestrator needs to decide what to do next, it takes that state and
the **playbook** and computes the next commands. The output is the
next commands and the next events to append.

Folding the whole log on every decision would be slow, so the server
keeps two accelerators, both derived from the events
(`src/handlers/events.rs`, server v4.10.1):

- an in-memory cache, `orch_cache`, holding each active execution's
  built state, which it advances by applying only the new events;
- periodic snapshots of that state in `noetl.projection_snapshot`. A
  cold rebuild loads the latest snapshot and folds in the events after
  it, a bounded read instead of the whole log.

By default the drive runs as a WASM plug-in on a worker in the system
pool (`orchestrate_plugin_drive`, default `true`, `src/config/app.rs`).
The server dispatches `system/orchestrate` with entry `run_state`, and
its input carries the already-built state, not the raw events:

```rust
pub struct OrchestrateStateInput {
    pub state: WorkflowState,            // built from the execution's events
    pub latest_ts: Option<DateTime<Utc>>,
    pub playbook: Playbook,              // the blueprint
    pub trigger_event_type: Option<String>,
    // ...
}
```

(`plugins/orchestrate/src/lib.rs` and `dispatch_orchestrate_command`
in `src/handlers/execute.rs`, v4.10.1.) The plug-in also has an
event-slice input, `OrchestrateInput { events, playbook, … }`, which
folds the state itself. With the opt-in `NOETL_STATE_BUILDER=offserver`
(default `server`), the worker builds the state from the event stream
instead of the server. The server keeps an in-process fallback. All of
these run the same `orchestrate-core` code, which is why it can be
compiled to WASM at all: it is a pure function of its inputs.

The cache and the snapshots are only shortcuts: drop them and the
state can be rebuilt from the events. Nothing outside the log is
authoritative: whatever the cache or a snapshot holds is a fold of the
events and gives way to them. Even a `set:` value survives
between steps only because it is written into the log as a
`ctx.updated` event ([4.2](ch04-02-workload-and-templating.md)).

## The events you will see

These event types appear in the server and orchestrator code at
v4.10.1, among others:

| Event | Records |
|---|---|
| `playbook.started` | the execution began |
| `step.enter` | a step was entered (dispatched) |
| `command.issued` | a command for a step was put on the command bus |
| `command.claimed`, `command.started` | a worker took it and began |
| `call.done` | the tool call returned |
| `command.completed`, `command.failed` | the command's outcome, with its result or error |
| `step.exit`, `step.skipped` | a step finished, or was not taken ([6.2](ch06-02-when-guards.md)) |
| `ctx.updated` | `set:` values were persisted |
| `playbook.completed`, `playbook.failed` | the execution's terminal outcome |

[Chapter 10](ch10-05-one-execution.md) follows one execution through
all of them, in order, on a real cluster.

## Why it matters to you

- **Replay.** Because state is computed from events, any past moment
  of an execution can be reconstructed by folding its events up to
  that point.
- **No hidden state.** If something is not in the log, the engine does
  not know it. A value a step computed but did not return, or `set`,
  is gone after the step.
- **Big things don't belong in it.** A step result travels in an
  event. Above 100 KiB it is moved out to the result store and
  referenced ([5.3](ch05-03-results-and-references.md)). Large data
  belongs in a data store a step reads and writes.

## Check your understanding

{{#quiz ../quizzes/ch03-02.toml}}
