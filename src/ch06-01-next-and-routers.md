# `next` and Routers

<span class="status status-real">REAL</span>

`next` says where control goes when a step finishes. It has **four
forms**. The server tells them apart by the shape of the YAML when it
parses it: a string, a list (of names or of targets) or a map
(`NextSpec`, `orchestrate-core/src/playbook.rs`, v4.10.1):

| # | Form | Example | Taken on the server |
|---|---|---|---|
| 1 | one step name | `next: report` | always |
| 2 | a list of names | `next: [a, b]` | **all of them**, in parallel |
| 3 | a list of targets `{step, when?, args?}` | `next: [{step: a, when: …}, {step: b}]` | by mode, **exclusive** by default |
| 4 | a router `{spec: {mode}, arcs: [{step, when?, set?}]}` | see below | by mode, **exclusive** by default |

A map is always read as a router. From server v4.1.3, a map with `step`
but no `arcs`, such as `next: {step: end}`, is **refused** when the
playbook is parsed, with or without `spec`: as a router it would
dispatch nothing and end the run. Write `next: [{step: end}]` or
`next: {arcs: [{step: end}]}` instead (`TARGET_SHAPED_MAP`,
`orchestrate-core/src/playbook.rs`, v4.10.0).

An unknown key under `next` is usually accepted: the server's execution
parser ignores it without comment, and warning-enabled validation such
as `POST /api/dsl/validate` (on only with `NOETL_DSL_KB=true`) reports
it as `unknown_key`. Registration does not report it. At server v4.10.0
one kind is a hard parse error: a complex key (a sequence or map, such
as `? [a, b]: 1`) or a custom-tagged key (`!custom when: x`) placed
**directly** on a list target, a router arc or the router's `spec`.
Core tags are not custom: `!!str when` is the plain key `when`. The
same keys directly on the router map itself are accepted, and
warning-enabled validation reports them as `unknown_key`
(`orchestrate-core/src/parse.rs`, module docs and
`next_member_key_is_hard_error`; `src/handlers/dsl.rs`). Outside
`next`, a complex key on a step, its `spec`, `loop` or another closed
struct is also an error (noetl/server#622). A custom-tagged scalar key
there is read by its plain name: `!custom when` acts as `when`, and only
a name the struct does not know is reported as `unknown_key`. Inside
`tool.eval` entries a custom-tagged key is a hard error
(`outer_key`, `eval_key_is_hard_error`).

All four in one playbook (`examples/ch06/next-forms`, a distributed
example that CI validates against the schema):

```yaml
{{#include ../examples/ch06/next-forms/playbook.yaml}}
```

## Exclusive and inclusive

Forms 3 and 4 decide which targets to take by **mode**
(`evaluator.rs`, v4.10.1):

- **`exclusive`** (the default): take the **first** target, in the
  order written, whose `when` is true or absent. Later targets are not
  evaluated at all; they are recorded as skipped.
- **`inclusive`**: take **every** target whose `when` is true or
  absent. All are dispatched in the same pass, so they run in
  parallel.

A router reads its mode from `next.spec.mode`. A list of targets reads
it from the step's `spec.next_mode`. If neither is set, the mode is
exclusive. A misspelt mode value also means exclusive: any string
other than `inclusive` does.

```admonish myth
"`next: [{step: a}, {step: b}]` runs `a` and `b`." It runs only `a`.
A list of **targets** is exclusive by default, and a target without
`when` always matches, so the first one wins and `b` is skipped. To
run both, write a list of **names** (`next: [a, b]`), or set
`spec.next_mode: inclusive` on the step, or use a router with
`mode: inclusive`.
```

## Passing values along an arc

- A target in form 3 may carry **`args`**, a map merged as-is into the
  target step's dispatch context. It is not rendered.
- An arc in form 4 may carry **`set`**, a map whose values are rendered
  against the current context and written with the same `ctx.` / `iter.`
  / `step.` prefix-stripping as step-level `set:`
  ([4.2](ch04-02-workload-and-templating.md)). It affects the context of
  the step it dispatches. Unlike a step's own `set:`, it is not written
  to the event log as a `ctx.updated` event.

Routers do not take `args`, and the grammar's own comment says arc
`args:` is not supported. Use `set`.

## On the local runtime

The local runtime (CLI v6.4.1) implements forms 3 and 4 the way the
server does, except that "in parallel" becomes "one after another" in
one process. CI checks both:

- `examples/ch06/next-targets`: a list of targets runs only the first,
  so `executed_steps` is `["start","a"]`;
- `examples/ch06/next-router-inclusive`: an inclusive router runs both,
  so `executed_steps` is `["start","a","b"]`.

At CLI v6.4.1 it does **not** implement forms 1 and 2:

```yaml
{{#include ../examples/ch06/next-names-ignored-local/playbook.yaml}}
```

```json
{{#include ../examples/ch06/next-names-ignored-local/expected.json}}
```

From v6.4.6 the local runtime routes a bare name or a list of bare
names. On CLI v9.26.0 the same playbook runs `start`, `a` and `b`:

```json
{{#include ../examples/ch06/next-names-ignored-local/expected.v9.26.0.json}}
```

```admonish warning title="At CLI v6.4.1, `next: b` and `next: [a, b]` do nothing locally"
At CLI v6.4.1, a `next` that is a bare name or a list of bare names
is ignored. The run stops after the step, with status `ok` and no
warning. For a playbook that must run on CLI v6.4.1 locally too, write
targets (`next: [{step: b}]`) or a router. From v6.4.6 the bare-name
forms are routed locally as well.
```

## Check your understanding

{{#quiz ../quizzes/ch06-01.toml}}
