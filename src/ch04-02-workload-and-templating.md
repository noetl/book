# `workload`, `vars` and Templating

<span class="status status-real">REAL</span>

A playbook gets its inputs from `workload` and reads them, and other
values, through **templates**: `{{ … }}` expressions inside strings.
This section covers both. It also covers the most important
portability fact in this chapter: **the server and the local runtime
do not fully share a variable model**. A playbook that passes values between
steps will behave differently on the two unless it is written for
both.

Server facts here were checked at **server v3.161.2** (commit
`983e36e`) and worker v6.15.0. Local facts were checked at **CLI
v6.4.1**, and updated for **CLI v9.27.0** (where local templating
switched to minijinja); the v9.27.0 results shown below are run in CI on
CLI v9.27.0.

## `workload`: inputs

`workload` is a map of inputs with their default values:

```yaml
workload:
  greeting: hello
  who: world
```

Every template can read it as `{{ workload.<key> }}`. A run can
override it:

- locally, with `noetl run … --set who=cli` (repeatable) or
  `--payload '{"who": "cli"}'`;
- on a server, with the payload of the execute request
  ([Chapter 10](ch10-00-distributed-runtime.md)).

On the server, workload keys are also available without the prefix,
as `{{ who }}` (`build_context`, `orchestrate-core/src/state.rs`).
Locally, `--set who=cli` sets both `{{ workload.who }}` and `{{ who }}`.

## Templates

### On the server: Jinja (minijinja)

The server and the worker render templates with
[minijinja](https://docs.rs/minijinja), a Rust implementation of
Jinja2. Filters, comparisons, arithmetic and `if` expressions work as
they do in Jinja. Undefined values are **chainable**:
`{{ a.b.c }}` with no `a` renders as an **empty string** rather than
an error (`UndefinedBehavior::Chainable`, `orchestrate-core/src/template.rs`,
and the same in noetl-tools).

The names a step's templates can see on the server are:

| Name | What it is |
|---|---|
| `workload.<key>`, or plain `<key>` | the workload |
| `<step>.<field>`, `<step>.data.<field>` | a completed step's result data |
| `steps.<step>` | a completed step's full result envelope |
| `<key>`, `ctx.<key>` | values set by `set:` (below) |
| `output.<field>` | in a step's own `set:` and in its `next` arcs: that step's result |
| `iter.<name>`, `<name>`, `_index`, `_total` | inside a `loop` body ([6.3](ch06-03-loop.md)) |
| `keychain.<alias>.<field>` | a credential, rendered only on the worker ([4.4](ch04-04-keychain.md)) |
| `execution_id`, `path`, `version` | the execution's identity |

### On the local runtime: minijinja from v9.27.0 (token substitution on v9.26.x and earlier)

On CLI **v9.26.x and earlier**, the local runtime did **not** run a
Jinja engine. It substituted tokens in a single pass (`render_template`,
`executor/src/template.rs`, checked at CLI v6.4.1 and v9.26.0):

- `{{ name }}` was replaced only when written with **exactly one space**
  inside each brace; `{{name}}` was left as it was.
- Four filters existed: `lower`, `upper`, `trim` and `default`.
- An unknown name was **left in place**, braces and all, not rendered
  empty.
- There were no expressions: no arithmetic, no `if`, and no comparison
  except in conditions ([6.2](ch06-02-when-guards.md)).

From **CLI v9.27.0** (noetl/cli#195, commit `aa8a17b`), the local
runtime uses the server's minijinja renderer
(`noetl_orchestrate_core::template::TemplateRenderer`): standard Jinja
spacing, filters (`tojson`, `b64encode`, `default`, `length`, `keys`,
`items`, `get`, and minijinja built-ins), `{% if %}` / `{% for %}` /
`{% set %}` statements, array indexing, and chainable undefined (an
unknown name renders as `""`). Malformed templates, unclosed openers
(`{{`, `{%`), and unknown filters or tests fail the step locally;
`when:` guards still use the local condition evaluator
([6.2](ch06-02-when-guards.md)).

This example is run in CI:

```yaml
{{#include ../examples/ch04/templating/playbook.yaml}}
```

Its result on CLI v9.27.0:

```json
{{#include ../examples/ch04/templating/expected.v9.27.0.json}}
```

Both `b` (no spaces) and `c` (`upper` filter) render, and `d` (an
unknown name) renders as an empty string, matching the server. From
v9.24.0 the `shell` result is `{exit_code, stdout, stderr}`, written as
text. On CLI v6.4.1 (and v9.26.x and earlier for the template output), `b`
and `d` stayed literal, and v6.4.1 returned the stdout text itself:

```json
{{#include ../examples/ch04/templating/expected.json}}
```

## Passing values between steps

Here the runtimes really diverge. There are three variable mechanisms
in the grammar, and each runtime honours a different subset:

| Mechanism | Server (v4.10.1) | Local (CLI v6.4.1) | Local (CLI v9.27.0) |
|---|---|---|---|
| top-level `vars:` | parsed; **nothing reads it** | not loaded | not loaded |
| step `vars:` (extract from the result) | parsed; **nothing reads it** | **works**: sets `{{ vars.<key> }}` | **works**: deprecated from v6.4.6, applied through 9.x |
| step `set:` | **works**: values persisted as a `ctx.updated` event, read as `{{ <key> }}` or `{{ ctx.<key> }}` | parsed; **nothing reads it** | **works**, from v9.0.0 |
| a step's result | `{{ <step>.<field> }}`, `{{ output.<field> }}` | `{{ <step>.result }}` (the whole result as text) | `{{ <step>.result }}` (the whole result as text) |

The server claims were checked by searching every reader of these
fields in the server and worker at the versions named. Step `vars` and
top-level `vars` have none. Step `set:` is applied in the orchestrator
(`orchestrate-core/src/orchestrator.rs`, "a step's `set:` fires once
per completion, and the rendered values are persisted to the event
log as a `ctx.updated` event").

This local example uses all three mechanisms. This is its result on
CLI v9.27.0:

```yaml
{{#include ../examples/ch04/variables-local/playbook.yaml}}
```

```json
{{#include ../examples/ch04/variables-local/expected.v9.27.0.json}}
```

Step `vars:` worked (`step_vars=42`), and so did `set:` (`set=on` and
`ctx_set=on`). Top-level `vars` is still not loaded, so under
minijinja (from v9.27.0) `{{ vars.colour }}` is undefined and renders
empty (`top_vars=`); on CLI v9.26.x and earlier it stayed literal. On CLI v6.4.1,
`set:` is ignored too, and the `shell` result is plain text:

```json
{{#include ../examples/ch04/variables-local/expected.json}}
```

```admonish myth
"Use `vars:` to pass a value to the next step." That is true **only on
the local runtime**. On a server at v4.10.1, nothing reads step
`vars:` or top-level `vars:`. Use `set:` there, for example
`set: {ctx.answer: "{{ output.value }}"}`, then read it as
`{{ answer }}`. No single mechanism works on both runtimes at CLI
v6.4.1; from CLI v9.0.0 the local runtime applies `set:` too.
```

### How `set:` names work on the server

A `set:` key may carry a scope prefix. `ctx.`, `iter.` and `step.` are
stripped, so `ctx.offset` writes a variable called `offset`. Any other
key is written exactly as given, dots included (`apply_set_mutations`,
`orchestrate-core/src/state.rs`). Because each completion's values go
into the event log, they survive the re-dispatch that loops need
([6.4](ch06-04-back-edges.md)).

## Check your understanding

{{#quiz ../quizzes/ch04-02.toml}}
