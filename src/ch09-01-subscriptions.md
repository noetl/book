# Subscriptions: NATS, Pub/Sub, Kafka

<span class="status status-real">REAL</span>

A subscription is its own YAML document, `kind: Subscription`. It names
a **source**, and a **dispatch** target: the playbook to run per
message. This one uses the `timer` source, so it needs nothing else
running:

```yaml
{{#include ../examples/ch09/timer/subscription.yaml}}
```

```yaml
{{#include ../examples/ch09/timer/playbook.yaml}}
```

```console
$ noetl subscribe examples/ch09/timer/subscription.yaml --events ./trail.jsonl --max-messages 2
…
✓ subscription stopped — received=2 dispatched=2 spooled=0 replayed=0 failed=0 pending_spooled=0
  event-sourced trail: ./trail.jsonl
```

That is the real summary line from a run on CLI v6.4.1. The book's CI
does not run daemons, so this example is checked against the schema
only.

## Sources

The source implementations live in the shared tool library
(`src/tools/source/`, tools v4.6.0), the same code a worker's
subscription runtime uses:

| `source:` | Messages come from |
|---|---|
| `nats` | a NATS JetStream pull consumer (`url`, `stream`, `consumer`, credentials) |
| `pubsub` | a Google Pub/Sub subscription |
| `kafka` | a Kafka topic |
| `timer` | a clock: one message every `every` (at least 100 ms), with `payload` merged into each |

`kafka` and `pubsub` are optional build features of the tool library
(`#[cfg(feature = …)]`), and both are in its default features
(tools v6.4.0 `Cargo.toml`). CLI v9.21.0 depends on the tool library
with its default features (`Cargo.toml`), and nothing in its build sets
`--no-default-features`: the Linux binaries in its release workflow are
built with `cargo build --release --bins --features duckdb-integration`
(`.github/workflows/release.yml`), so they include Kafka and Pub/Sub. This book ran only the `timer` source.

Source credentials come from explicit fields or from `auth: <alias>`
plus `--credential <file>`. In local mode an alias is resolved from
that file and never from a server.

## One run per message

For each message, the daemon builds an envelope and runs the target
playbook **in-process** with the envelope as its **workload**. The
fields chosen by `dispatch.payload_from` are merged to the top level,
so a message field `order_id` is read as `{{ workload.order_id }}`
(`src/subscribe/dispatch.rs`). The loop dispatches a message before it
polls for the next one, so runs do not overlap.

The `timer` source's rules (tools v4.6.0 `source/timer.rs`):

- one tick per poll, so a run that overruns the period produces one
  catch-up tick, never a burst;
- the next tick is due `every` after the previous one **fired**;
- ticks are not acknowledged or redelivered: a failed tick is not
  retried, and the next tick is the retry;
- each message carries `payload` plus `tick` (counting from 1),
  `scheduled_at` and `fired_at`.

Useful flags: `--once` (drain once and exit), `--max-messages N`,
`--playbook-dir`, `--events`, `--spool-dir`, `-v`.

## Pub/Sub publish and extend in a playbook (CLI v9.21.0)

A playbook step can also use the tool directly: `kind: subscription`
runs one bounded operation. With `source: pubsub`, tools v6.4.0 adds two
operations to `poll`, `ack`, `nack` (or `nak`) and `term`
(cli#183; tools v6.4.0 `src/tools/subscription.rs`):

| `operation:` | Pub/Sub call | What it does |
|---|---|---|
| `publish` | `topics:publish` | publishes one message (`data`, `attributes`, `ordering_key`) or a batch (`messages`) to `topic` |
| `extend` (aliases `modify_ack_deadline`, `lease_extend`) | `subscriptions:modifyAckDeadline` | resets the lease on `ack_ids` (or one `ack_id`) from an `ack: defer` poll to `ack_deadline_seconds` |

Adapted from the CLI's `examples/pubsub/publish_extend_ack.yaml`:

```yaml
- step: emit
  tool:
    kind: subscription
    source: pubsub
    operation: publish
    project: example-project      # short names need it; full paths do not
    topic: orders-topic           # required; publish needs no subscription
    data: { order_id: 42, status: created }
    attributes: { kind: order.created }
    ordering_key: customer-7

- step: keep_lease
  tool:
    kind: subscription
    source: pubsub
    operation: extend
    project: example-project
    subscription: orders-worker
    ack_ids: "{{ drain.ack_ids }}"  # from a poll with ack: defer
    ack_deadline_seconds: 120       # 0..=600; 0 releases for redelivery
```

The limits, from tools v6.4.0 (`src/tools/subscription.rs` and
`src/tools/source/pubsub.rs`):

- `topic` and `subscription` are a full `projects/<p>/…` path, or a
  short name plus `project`.
- `data_encoding` is `utf8` (the default; also `utf-8`, `text`), `json`
  or `base64` (the string is already base64).
- At most 100 `attributes`, with string values. `messages` is an array
  of 1 to 1,000 entries, exclusive with `data`; one request is at most
  10 MB.
- `ack_deadline_seconds` is required for `extend` and must be in
  `0..=600`.
- `timeout_ms` is the request deadline: by default 30 s for `publish`
  and 10 s for `extend`, capped at 600 s.
- An `http://` endpoint, or `PUBSUB_EMULATOR_HOST`, is an emulator, and
  no `Authorization` header is ever sent to it.

```admonish warning title="A publish that may have gone through is never retried"
A `publish` that times out, is answered with a 5xx, 408 or 499, or gets
a 2xx whose message ids cannot be read, may already have been published.
The tool reports it as `ToolError::AmbiguousSideEffect`, which a `retry:`
block never retries, so a retry cannot publish the message twice
(tools v6.4.0 `src/tools/source/pubsub.rs`, `src/error.rs`). A
definitive rejection (any other 4xx) is `ExecutionFailed` and is retried
as usual. If you retry an ambiguous publish yourself, make the consumers
idempotent. `extend` and `ack` keep their retries.
```

A `poll` whose own acknowledge fails no longer fails: it succeeds with
`acked: false`, the `ack_ids` and an `ack_error` (tools v6.4.0,
`PollOutcome.ack_error`). A step `retry:` does not see it. In a playbook
step the CLI logs a warning, and the messages are delivered again unless
you `ack` them. `noetl subscribe` acknowledges the batch once more before
it dispatches; if that also fails, the batch is still processed and is
delivered again (`src/subscribe/runtime.rs`).

```admonish note title="Since tools v6.4.2 (2026-12-13): a poll on real Pub/Sub always waits 5 s"
`timeout_ms` on a `poll` is the pull wait, capped at 5000 ms. Up to tools
v6.4.1 a caller could ask for less, and the worker's continuous runtime
did (its generic default is 1000 ms). On real Pub/Sub a short
synchronous pull can lease messages and release them undelivered: the
poll returned an empty drain, the backlog stayed, and nothing errored
(noetl/tools#57). From tools v6.4.2 `PubSubSource::poll` raises any
value below 5000 ms to 5000 ms on real Pub/Sub, whoever calls it
(`src/tools/source/mod.rs:103-121`); a longer value is cut to 5000. An
emulator keeps the configured value, `0` included. A plaintext
value (`http://` or bare `host:port`) counts as the emulator, whether it
comes from `endpoint` or, when there is no `endpoint`, from
`PUBSUB_EMULATOR_HOST`; an `https://` value counts as real Pub/Sub
(`src/tools/source/pubsub.rs:153`, `:959`). NATS, Kafka and the timer are
unaffected.

The cost is only on an empty subscription: it waits the full window, so
an idle subscription is probed about every 5 to 6 s. Messages that
arrive are returned at once. Worker v7.0.10 is the first worker release
that pins tools v6.4.2 (`Cargo.toml:313`). The CLI examples in this
chapter ran the `timer` source only, and this page does not check which
CLI release links tools v6.4.2.
```

## Check your understanding

{{#quiz ../quizzes/ch09-01.toml}}
