# The Catalog

<span class="status status-partial">PARTIAL</span>

The catalog is NoETL's registry of its own objects: the playbooks,
credentials, MCP servers, agents, memories and subscriptions the
platform runs on. It does not hold the business data those playbooks
read ([16.1](ch16-01-two-catalogs.md)). It records what each object
is, which versions of it exist, what is known about it, and what it
refers to, so that a question such as "what references this path?"
is an index read rather than a scan of every object.

The catalog lives in its own repository,
[`noetl/catalog`](https://github.com/noetl/catalog), as five Rust
crates that split the job into layers:

```text
  catalog-extract ──► catalog-ingest ──► catalog-store ◄── catalog-api
  (references found    (walk a directory    (append to four    (/api/catalog/*
   in a document)       or a git ref)        EHDB datasets)     over HTTP)

  shared vocabulary: catalog-model
  (resource types, entities, attributes, relations)
```

Arrows show the flow of data, not crate dependencies.

- **`catalog-model`** defines the vocabulary: a resource type, an
  entity named by `(resource_type, path, version)`, attributes on an
  entity, and relations between entities
  ([16.2](ch16-02-model.md)).
- **`catalog-store`** persists that vocabulary in EHDB, NoETL's
  append-only store, as four datasets
  ([16.3](ch16-03-datasets.md)). A new kind of object adds rows, not
  a new dataset.
- **`catalog-extract`** and **`catalog-ingest`** read documents and
  record the references they find ([16.5](ch16-05-ingest.md)).
- **`catalog-api`** serves the store at `/api/catalog/*`
  ([16.4](ch16-04-api.md)).

The repository also ships a `Dockerfile` and release workflows. Its
README calls the project **design phase**: the crates are scaffolding
plus a CI gate, the model lands incrementally behind flags, and the
design spec is the reference.

The chapter is **PARTIAL** because the code it describes is on `main`
at an untagged commit, with workspace version **0.1.0**, and that
commit's README still calls it design phase. (Tagged releases came
later; Sources says what this chapter checked in them.) The design's
acceptance criterion for wiring the catalog into the server (AC10) is
also still open: the catalog's own traceability test records that
`catalog-api` serves `/api/catalog/*` and that nothing in
`noetl/server` links `catalog-store`. The catalog is therefore
described here as its own service.

The store builds against ehdb **v0.4.5**, an older EHDB than the
**v0.15.1** that [Chapter 13](ch13-00-ehdb.md) describes. Those are
different pins; [16.3](ch16-03-datasets.md) and
[16.6](ch16-06-ehdb-pin.md) say what that means. This chapter does not
retell Chapter 13.

[4.1](ch04-01-header.md) links here for hot reload of a pinned
playbook. The catalog does not provide it. Nor does it look up content
by digest, resolve remote references, pin an execution, find objects
through bloom filters or run `kind: wasm` steps. Some of those words do
occur in its sources, for related but smaller things.
[16.7](ch16-07-not-in-these-sources.md) keeps the two apart, and says
where the book covers the server's side.

The pinned tree defines four datasets. Model types added in catalog
v1.1.0 and v1.2.0 are in-memory types only: at v1.2.0, the store and
the API do not persist or resolve them. Where the catalog's own
documents describe an older tree than the one they sit in, the chapter
follows the code;
the differences are listed under Sources.

## Sections

- [16.1 Two catalogs](ch16-01-two-catalogs.md) <span class="status status-partial">PARTIAL</span>
- [16.2 The model](ch16-02-model.md) <span class="status status-partial">PARTIAL</span>
- [16.3 Four datasets](ch16-03-datasets.md) <span class="status status-partial">PARTIAL</span>
- [16.4 The HTTP API](ch16-04-api.md) <span class="status status-partial">PARTIAL</span>
- [16.5 Ingest and a new type](ch16-05-ingest.md) <span class="status status-partial">PARTIAL</span>
- [16.6 What the EHDB pin requires](ch16-06-ehdb-pin.md) <span class="status status-partial">PARTIAL</span>
- [16.7 Not in these sources](ch16-07-not-in-these-sources.md) <span class="status status-partial">PARTIAL</span>

## Sources

- Code facts are from [`noetl/catalog`](https://github.com/noetl/catalog) at git **`473b2d5`** (2026-10-07), the tip of `main` when the chapter was outlined. `git ls-remote --tags` returned no tags then. Design spec: [`design/catalog-model.md`](https://github.com/noetl/catalog/blob/473b2d558e143a0346cb93465fd43682d189463d/design/catalog-model.md). Crate list and release workflows: workspace `Cargo.toml` and `.github/workflows/`.
- AC10: `crates/catalog-store/tests/spec_acceptance_traceability.rs`. This chapter did not re-check `noetl/server` itself.
- EHDB pin: `Cargo.toml` pins `ehdb-l0` and `ehdb-core` to ehdb tag v0.4.5 (commit `688924f`).
- Staging wiki: the pages under `docs/wiki/` are a staging copy. `docs/wiki/Home.md` says the GitHub wiki repository had not been created, and dates its own refresh at 2026-10-06.
- Configuration and routes: `crates/catalog-api/src/lib.rs:41` and `src/main.rs:16-21` (`NOETL_INTERNAL_API_TOKEN`); `main.rs:8-9` (`CATALOG_STORE_ROOT`, `CATALOG_BIND`); `router`, `lib.rs:81-134`. `NOETL_CATALOG_MODEL` was searched for across the whole tree at `473b2d5` and found only in `design/catalog-model.md`.
- Later releases: v1.1.0 is `0d68521` (`crates/catalog-model/src/ids.rs`; `design/unified-catalog.md` and its ADRs were added in `7296dd9`). v1.2.0 is `77889e8` (`crates/catalog-model/src/lib.rs:37-45`, `src/noetl_types.rs`; seed flags in `crates/catalog-api/src/handlers.rs:136-142` and `:160`; ehdb pin at `Cargo.toml:37-38`).
- Where the catalog's docs and its tree disagree (at `473b2d5`; the chapter follows the code):
  - The staging wiki's home page lists only `catalog-model` as landed. The workspace `Cargo.toml` lists five crates.
  - That wiki page says the `Dataset` impl count is 0 until a later phase. [16.3](ch16-03-datasets.md) shows the store test expects 4, and the model test expects 0 only inside `catalog-model`.
  - The README says the model lands behind flags. The only `NOETL_` variable the API binary reads is `NOETL_INTERNAL_API_TOKEN`. Unset or blank, writes return 503. The process also reads `CATALOG_STORE_ROOT` (default `./catalog-store`) and `CATALOG_BIND` (default `127.0.0.1:8091`). Those two are not `NOETL_` names.
  - The design spec's plan names `NOETL_CATALOG_MODEL=shadow` as the gate for a later read path. That name appears only in the design spec. No Rust file reads it. The plan table also marks the store and the extractor "off by default". No flag in the crates turns those crates off.
  - The README's route list has no `DELETE`, no `/api/catalog/restore`, no `/api/catalog/ingest` and no `/api/catalog/constraints`. The router registers all four.
- Later release tags (v1.1.0 and v1.2.0, 2026-12-11). The repository now has release tags, from v1.0.0 on; this chapter stays on the untagged commit above. Two tags add model code, and the workspace version in `Cargo.toml` is still 0.1.0 at both:
  - **v1.1.0** adds identity types to `catalog-model`: canonical paths, revisions, digests, version selectors, a reference grammar, and `canonical_digest`. They follow a newer design, `design/unified-catalog.md`, and its ADRs. [16.2](ch16-02-model.md) has the details.
  - **v1.2.0** adds `Lifecycle`, `VersionMeta`, six typed facades and ten more resource types.
  - The identity types, `Lifecycle`, `VersionMeta` and the facades are pure, in-memory types. The crate docs say nothing in them is persisted yet. At v1.2.0, `catalog-store` and `catalog-api` do not use them. Storing and resolving them is still design.
  - The ten new type names are in the seed list. The API reports them as known types, and declaring one takes its flags from the seed.
  - At both tags `Cargo.toml` pins `ehdb-l0` and `ehdb-core` to ehdb **v0.15.1**, not v0.4.5.
  - Later tags exist, from v1.3.0 through v1.7.0 (the latest release, 2026-12-13). This chapter does not cover them.
- Mechanisms the catalog does not provide: lookup by content digest, resolvers, execution pinning, bloom-filter discovery, hot reload and running `kind: wasm` steps were searched for across the whole tree at `473b2d5`. None is there. Related things are: the `content_sha256` checksum, references that can name a version, EHDB's own bloom filters, and `wasm` as a tool-kind name. [16.7](ch16-07-not-in-these-sources.md) has the details.

## Check your understanding

{{#quiz ../quizzes/ch16-00.toml}}
