# Parity and Limits

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. Goals, sources and the quiz plan for this section are in
> [`docs/BOOK-PLAN.md`](https://github.com/noetl/book/blob/main/docs/BOOK-PLAN.md).

```admonish partial title="What has shipped so far (server v4.6.0, server#600)"
Checked at `noetl/server` v4.9.0 (`added5b`),
`plugins/playbook-wasm` (`RhaiLimits`). This note records facts for the
section; it is not the section.

- A compiled `kind: rhai` step runs with the same pure functions, JSON
  bridge and scope the worker's rhai tool uses, and
  `tests/rhai_parity.rs` compares the bytes against the worker's
  `RhaiTool`.
- The compiled module sets its own script limits (`RhaiLimits::DEFAULT`):
  `max_operations` 10,000,000, `max_call_levels` 64, `max_expr_depths`
  (64, 32). There are no string, array or map size limits; data size is
  bounded by the worker's WASM host (fuel, timeout and memory cap,
  [21.3](ch21-03-limits.md)).
- **These limits exist only in the compiled module.** The worker's
  `RhaiTool` builds an engine with no rhai limits. A script past 10M
  operations therefore succeeds on a worker and fails when compiled.
  The test `scripts_past_the_ops_rail_run_on_the_worker_but_not_compiled`
  pins that difference until the worker adopts the same limits.
- A failed compiled step **traps** the module's `run` export, because
  the WASM ABI has no error channel; the message is available from the
  `last_error` export.
```
