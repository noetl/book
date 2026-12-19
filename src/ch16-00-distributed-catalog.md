# The Catalog

<span class="status status-partial">PARTIAL</span>

This chapter is the repository
[`noetl/catalog`](https://github.com/noetl/catalog) at git **`473b2d5`**
(2026-10-07), the tip of `main` when this outline was written. The
workspace version in `Cargo.toml` is **0.1.0**. `git ls-remote --tags`
returned no tags, so there is no release to pin a reader to. Code facts
below are from that commit. The design spec is
[`design/catalog-model.md`](https://github.com/noetl/catalog/blob/473b2d558e143a0346cb93465fd43682d189463d/design/catalog-model.md).
The pages under `docs/wiki/` are a staging copy: `docs/wiki/Home.md`
says the GitHub wiki repository had not been created, and it dates its
own refresh at 2026-10-06.

The README calls the status **design phase**. It says the crates are
scaffolding plus a CI gate, that the model lands incrementally behind
flags, and that the design spec is the reference. The tree at
`473b2d5` contains five crates (`catalog-model`, `catalog-store`,
`catalog-extract`, `catalog-ingest`, `catalog-api`), a `Dockerfile`,
and release workflows under `.github/workflows/`. The store implements
four EHDB datasets ([16.3](ch16-03-datasets.md)).

The chapter is **PARTIAL** for that reason: the code is on `main`, and
it is not a tagged release. The design spec's AC10 stays open. The
traceability test records why: `catalog-api` serves `/api/catalog/*`,
and nothing in `noetl/server` links `catalog-store`
(`crates/catalog-store/tests/spec_acceptance_traceability.rs`). This
chapter does not re-check the server.

`Cargo.toml` pins `ehdb-l0` and `ehdb-core` to **ehdb tag v0.4.5**
(commit `688924f`). [Chapter 13](ch13-00-ehdb.md) describes **ehdb
v0.15.1**. Those are different pins. This chapter does not retell
Chapter 13.

[4.1](ch04-01-header.md) links here for hot reload of a pinned
playbook. Content addressing, resolvers, bloom discovery, hot reload
and `kind: wasm` do not appear in the catalog README, `docs/wiki`, or
the design spec. [16.7](ch16-07-not-in-these-sources.md) records that
absence. It does not describe those mechanisms.

## Sections

- [16.1 Two catalogs](ch16-01-two-catalogs.md) <span class="status status-partial">PARTIAL</span>
- [16.2 The model](ch16-02-model.md) <span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>
- [16.3 Four datasets](ch16-03-datasets.md) <span class="status status-partial">PARTIAL</span>
- [16.4 The HTTP API](ch16-04-api.md) <span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>
- [16.5 Ingest and a new type](ch16-05-ingest.md) <span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>
- [16.6 What the EHDB pin requires](ch16-06-ehdb-pin.md) <span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>
- [16.7 Not in these sources](ch16-07-not-in-these-sources.md) <span class="status status-stub">STUB</span>

```admonish note title="The catalog's docs and its tree disagree"
Several representations at `473b2d5` describe an older tree than the one they sit in.

- `docs/wiki/Home.md` lists only `catalog-model` as landed. The workspace `Cargo.toml` lists five crates.
- That wiki page says the `Dataset` impl count is 0 until a later phase. [16.3](ch16-03-datasets.md) shows the store test expects 4, and the model test expects 0 only inside `catalog-model`.
- The README says the model lands behind flags. The only `NOETL_` variable the API binary reads is `NOETL_INTERNAL_API_TOKEN` (`crates/catalog-api/src/lib.rs:41`, `src/main.rs:16-21`). Unset or blank, writes return 503. The process also reads `CATALOG_STORE_ROOT` (default `./catalog-store`) and `CATALOG_BIND` (default `127.0.0.1:8091`) (`main.rs:8-9`). Those two are not `NOETL_` names.
- The design spec's plan names `NOETL_CATALOG_MODEL=shadow` as the gate for a later read path. A search of the tree at `473b2d5` finds that name only in `design/catalog-model.md`. No Rust file reads it. The plan table also marks the store and the extractor "off by default". No flag in the crates turns those crates off.
- The README's route list has no `DELETE`, no `/api/catalog/restore`, no `/api/catalog/ingest` and no `/api/catalog/constraints`. `router` (`lib.rs:81-134`) registers all four.
```

```admonish note title="Since this chapter was written: catalog v1.1.0 and v1.2.0 (2026-12-11)"
The repository now has release tags, from v1.0.0 on. This chapter stays on `473b2d5`. Two tags add model code. The workspace version in `Cargo.toml` is still 0.1.0 at both.

- **v1.1.0** (`0d68521`) adds identity types to `catalog-model` (`crates/catalog-model/src/ids.rs`): canonical paths, revisions, digests, version selectors, a reference grammar, and `canonical_digest`. The design they follow is `design/unified-catalog.md` and its ADRs, added in `7296dd9`. [16.2](ch16-02-model.md) has the details.
- **v1.2.0** (`77889e8`) adds `Lifecycle`, `VersionMeta`, six typed facades and ten more resource types (`crates/catalog-model/src/lib.rs:37-45`, `src/noetl_types.rs`).
- The identity types, `Lifecycle`, `VersionMeta` and the facades are pure, in-memory types. The crate docs say nothing in them is persisted yet. At v1.2.0, `catalog-store` and `catalog-api` do not use them. Storing and resolving them is still design.
- The ten new type names are in the seed list. The API reports them as known types, and declaring one takes its flags from the seed (`crates/catalog-api/src/handlers.rs:136-142`, `:160`).
- At both tags `Cargo.toml` pins `ehdb-l0` and `ehdb-core` to ehdb **v0.15.1**, not v0.4.5 (`Cargo.toml:37-38`).

Later tags exist, from v1.3.0 through v1.7.0 (the latest release, 2026-12-13). This note does not cover them.
```

## Check your understanding

{{#quiz ../quizzes/ch16-00.toml}}
