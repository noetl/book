# Purity: What Can Compile

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. Goals, sources and the quiz plan for this section are in
> [`docs/BOOK-PLAN.md`](https://github.com/noetl/book/blob/main/docs/BOOK-PLAN.md).

```admonish partial title="What has shipped so far (server v4.6.0, server#600)"
Checked at `noetl/server` v4.9.0 (`added5b`), `orchestrate-core/src/catalog.rs`
and `orchestrate-core/Cargo.toml`. This note records facts for the
section; it is not the section.

- The purity gate (`catalog::purity`) admits two tool kinds:
  `PURE_TOOL_KINDS = ["noop", "rhai"]`. Before v4.6.0 it was `noop` only.
- A `kind: rhai` step is pure only when its `code` and `args` are literal
  (no `{{`, `{%` or `{#`), it has no `auth`, and the script calls none of
  `noetl-rhai-pure`'s host-only functions (`http_*`, `timestamp*`,
  `sleep*`, `random_*`, `get_gcp_token`, the credential helpers) and
  none of `eval`, `Fn`, `call`, `curry`, `import`.
- The check is `noetl_rhai_pure::scan`, from the **`noetl-rhai-pure`
  0.1.1** crate on crates.io (published by `noetl/tools` v6.1.2,
  tools#133). It parses with rhai's own parser, pinned to
  `rhai =1.26.1`, and fails closed: a script that does not compile, or
  that contains a syntax node the scanner does not recognise, is impure.
- The scanner is **optional**. It sits behind orchestrate-core's
  `rhai-purity` feature, which is off by default. Only the compiled-
  playbook builder (`plugins/playbook-wasm`) turns it on. Without it,
  `purity` and `compile_check` refuse **every** `kind: rhai` step
  ("rhai steps are only accepted with noetl-orchestrate-core's
  `rhai-purity` feature"). The server binary depends on orchestrate-core
  without that feature, so it does not link rhai and does not compile
  playbooks; it compiles nothing to WASM.
```
