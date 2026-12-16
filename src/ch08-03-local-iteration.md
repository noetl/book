# Iterating Without `loop:` — Arcs, SQL and Rhai

<span class="status status-real">REAL</span>

```admonish myth
"The local runtime runs `loop:`." At CLI v6.4.1 it parses `loop:` into
`Step.loop_config`, and **nothing reads that field**
(`git grep loop_config` finds only its declaration). A loop step runs
**once**, as if `loop:` were absent, and the run ends `ok` with no
warning. CI on CLI v6.4.1 recorded this:
`examples/ch08/loop-runs-once`.
```

```admonish note title="From CLI v9.0.0: a sequential loop runs every item"
From **v9.0.0** the local runtime runs a sequential `loop:` once per
item, binding `<iterator>`, `iter.<iterator>`, `_index` and `_total`,
and the step result is the list of iteration results (cli README at
v9.26.0, "One playbook language"). `loop.spec.mode: parallel` runs
sequentially, with a warning, and `loop.spec.mode: cursor` is refused at
load time because it needs the distributed runtime. On v9.26.0,
`examples/ch08/loop-runs-once` returns `["x","x","x"]` for its three
items instead of `"x"`. Its result on CLI v9.26.0 is shown below.
```

```json
{{#include ../examples/ch08/loop-runs-once/expected.v9.26.0.json}}
```

The reference page `docs/reference/rust_local_execution.md` in
`noetl/docs` lists `step.loop` under "current DSL semantics (what local
mode must preserve)". That is a requirement, and at v6.4.1 the code
does not meet it.

Three ways to iterate locally work on CLI v6.4.1 and on v9.26.0. All three
are CI examples. Later CLIs change some details:

- Step `vars:`, which the back-edge uses, is deprecated from v6.4.6 and
  still applied through 9.x, with a warning; `--strict` refuses it.
- From v9.0.0 the `db:` in the SQL example gives a `local_runtime`
  warning, and `--strict` refuses it. From v9.0.0 use `db_path:`
  instead; v6.4.1 does not read `db_path:`.
- From v9.24.0 the `duckdb` result is `{columns, rows, row_count}`, so
  the SQL example's output is that object instead of the rows array.

## 1. A back-edge with a `when` guard

Route back to an earlier step until a counter reaches its limit. The
counter travels in step `vars:` locally ([6.4](ch06-04-back-edges.md),
`examples/ch06/back-edge-local`; [Chapter 2](ch02-00-project-first-playbook.md)
uses one too). Each pass is a full step, and the guard is the only
thing that stops it.

## 2. Set-based SQL in one `duckdb` step

When the work is "do this to every item", let one query do it:

```yaml
{{#include ../examples/ch08/iterate-sql/playbook.yaml}}
```

Its result on CLI v6.4.1:

```json
{{#include ../examples/ch08/iterate-sql/expected.json}}
```

On CLI v9.26.0 the same query returns the `{columns, rows, row_count}`
shape:

```json
{{#include ../examples/ch08/iterate-sql/expected.v9.26.0.json}}
```

This is usually the best choice: one step, no orchestration per item,
and the database does the iteration. The list goes in as a bound
parameter and `unnest(from_json(…))` turns it into rows.

## 3. A loop inside one `rhai` step

```yaml
{{#include ../examples/ch08/iterate-rhai/playbook.yaml}}
```

```json
{{#include ../examples/ch08/iterate-rhai/expected.json}}
```

Rhai has `for`, `while` and arrays. Use it for small in-memory
transformations. Rhai has no default timeout and no operation limits
([Appendix B](appendix-02-tool-kinds.md)), so keep the loop bounded.

## Which to use

| Need | Use |
|---|---|
| A per-item side effect (an HTTP call per item) | a back-edge |
| Transform or aggregate a collection | set-based SQL |
| A small in-memory computation | Rhai |
| The same playbook must also run on a server | write `loop:` for the server. At CLI v6.4.1 it runs once locally; from v9.0.0 a sequential loop runs every item, a parallel loop runs sequentially (with a warning), and a cursor loop is refused at load time. |

## Check your understanding

{{#quiz ../quizzes/ch08-03.toml}}
