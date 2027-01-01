# Not in These Sources

<span class="status status-partial">PARTIAL</span>

People expect more from a playbook catalog than this chapter has
described: fetching a playbook by the digest of its content, following a
`gs://` link, holding every version still while a run is in progress.

NoETL has work in several of these areas, but not in `noetl/catalog`.
This page lists six mechanisms that the catalog does not provide. For
each one it names the nearest thing the catalog *does* contain, because
the two are easy to confuse, and then points to where the book covers
the rest.

## Six absences

All of this is true at `473b2d5`:

| Mechanism | What the catalog has instead |
|---|---|
| Look up content by its digest | A checksum stored with each object |
| Follow a reference to a remote source | References to its own objects, by type and path |
| Hold versions still for one execution | A reference that *can* name a version |
| Find objects through bloom filters | EHDB's filters, which speed up its own reads |
| Hot-reload a playbook inside a pinned run | Nothing. The term does not appear |
| Run a `kind: wasm` step | The word `wasm` in a list of tool kinds |

### A checksum is not an address

Every object carries a required `content_sha256`, computed from the raw
bytes of the document. You can compare two of them to see whether two
documents are the same.

You cannot ask for the document that has a given checksum. No route
takes one, and no index is built on it. Objects are read by path, and
listed by type ([16.2](ch16-02-model.md)).

### A reference is not a resolver

An edge in the catalog points at an object by resource type, path and,
optionally, version. The catalog can turn a path into the latest version
it holds. That is the only step it takes.

A **resolver** would go further. Given `noetl://`, `gs://` or `db://`, it
would work out where the content is and fetch it. At `473b2d5` the
catalog has no such addresses and no code to follow them. Ingest does
read directories and git, but as a run somebody starts
([16.5](ch16-05-ingest.md)), not by following a reference.

### A version on an edge is not an execution pin

If an edge names a version, it means that version and no other. The
model calls such a reference *pinned*.

An **execution pin** is a different promise: everything one run calls
stays as it was when the run started. That needs something that knows
about runs. The catalog does not run anything. A comment in the model
mentions the snapshot event an execution writes, but the catalog neither
writes nor reads that event. Extraction does not fill in the target's
version either, so the edges it finds do not say which version they call.
The source end of such an edge does name the version that was registered.

### A filter inside a store is not discovery

A bloom filter answers "could this key be in here?" with *no* or
*maybe*. EHDB keeps filters for its own files, and the catalog picks the
key they cover: each dataset names one in `Dataset::index_key`
([16.3](ch16-03-datasets.md)). When you look up a path, EHDB can skip
files that do not hold it.

That makes a local read cheaper. It does not tell one installation what
another one holds. The catalog sends its filters nowhere and has no
list of other catalogs to ask.

### A name in a list is not an executor

`wasm` is one of the tool kinds the catalog recognises. A playbook with
a `wasm` step can be registered, and the fact `uses_tool.wasm` may be
recorded, so you can find the playbooks that have that fact. Extraction
misses some uses: it reads only top-level steps, and only the mapping
form of `tool:`, and the API extracts only when asked ([16.5](ch16-05-ingest.md), [16.4](ch16-04-api.md)). The catalog does not
store the module as an object of its own type, load it, or run it.

## What later releases add

Releases v1.1.0 and v1.2.0 come closer to some of these ideas. What they
add is **types**: code that can read and check a value in memory. At
v1.2.0 the store and the API do not use them.

| Added | What it can do | What it does not do |
|---|---|---|
| Reference grammar (v1.1.0) | Read `gs://`, `s3://`, `noetl://` and similar addresses, and refuse malformed ones | Fetch anything. The code says nothing in the crate resolves one |
| `canonical_digest` (v1.1.0) | Compute a digest of a document's *values*, so that comments and layout do not change it | Look up content by it. It is also not `content_sha256`, which covers the raw bytes |
| Version selectors such as `@latest` (v1.1.0) | Read the selector | Choose a version, or reload one during a run. The comments leave execution pinning to the server |
| `WasmModule` and the `wasm_module` type name (v1.2.0) | Describe a module | Hold its bytes or run it. The type is listed as not executable |

The type name is the one part a caller can see. At v1.2.0 the API
includes `wasm_module` among the types it knows.

The design document at v1.2.0, `design/unified-catalog.md`, goes further.
It plans a route that resolves references, a lookup of content by
digest, and a record of whether a playbook asks for hot reload. All of
that is **TARGET**. Even in that plan, the catalog never fetches a
source address, and enforcing what a wasm module may do stays with the worker.

## Where the book covers them

The mechanisms that exist are in the NoETL server and worker, and the
CLI can run a local `kind: wasm` step too. This page did not check them
again; each linked page names the releases it was checked at. Some have
a full explanation, and some have only a row in a table:

| Mechanism | Where to read | How much is there |
|---|---|---|
| Content by digest | [Appendix C](appendix-03-flags.md), `NOETL_CATALOG_CAS`; its place in the setup order in [17.4](ch17-04-flags-and-allowlist.md) | A flag row and a setup step |
| References to another NoETL instance | [17.3](ch17-03-pins-across-instances.md) | Explained, for `noetl://` |
| Fetching from a source address | [Appendix C](appendix-03-flags.md), `NOETL_CATALOG_URI_FETCH`; [Appendix D](appendix-04-resource-model.md#limits) | A flag row, and a detailed row of timeouts and size limits |
| Execution pins | The start of [17.3](ch17-03-pins-across-instances.md); [Appendix C](appendix-03-flags.md), `NOETL_CATALOG_PINNING`; [Appendix D](appendix-04-resource-model.md#limits) | A short explanation, a flag row and a limits row |
| Bloom filters in EHDB | [13.3](ch13-03-bloom-and-floor.md) | Explained, for the event log |
| Discovery between instances | [17.4](ch17-04-flags-and-allowlist.md); [Appendix C](appendix-03-flags.md), `NOETL_CATALOG_DISCOVERY` | Explained in 17.4, plus a flag row. It is about signed requests to trusted peers and does not mention bloom filters |
| Hot reload | [4.1](ch04-01-header.md), `metadata.catalog.hot_reload`; [Appendix C](appendix-03-flags.md); [Appendix D](appendix-04-resource-model.md#limits); [17.3](ch17-03-pins-across-instances.md) | Table rows, plus one sentence in 17.3: a hot-reload rule does not apply to delegated runs. The 4.1 row points to this chapter. No chapter explains hot reload yet |
| `kind: wasm` steps | [Appendix B](appendix-02-tool-kinds.md#kind-wasm); [8.2](ch08-02-local-kinds.md) for the CLI; [21.3](ch21-03-limits.md) for limits | A reference entry, an explanation of local runs and a table of limits |

The server flags in this table are off unless somebody sets them
(DEFAULT).

```admonish note title="Two things called the catalog"
The server has its own catalog, reached at `/api/catalog/*`, and the flags above belong to it. `noetl/catalog` is a separate service that uses the same path prefix. At `473b2d5` nothing in the server links to it ([chapter opener](ch16-00-distributed-catalog.md)). When a page says "the catalog pins" or "the catalog resolves", check which one it means.
```

## Sources

- Searched: the whole tree of [`noetl/catalog`](https://github.com/noetl/catalog) at git `473b2d5`, including the README, `docs/wiki`, `design/catalog-model.md` and all five crates, for digest, resolver, `noetl://`, pin, bloom, hot reload and wasm.
- Checksum: `crates/catalog-model/src/entity.rs:91-96`; computed from raw bytes at `crates/catalog-api/src/handlers.rs:233` and `crates/catalog-ingest/src/lib.rs:333` and `:351`. Routes: `crates/catalog-api/src/lib.rs:81-134`.
- References: `EntityRef`, `entity.rs:11-55`; the comment about the snapshot event, `:26`. No version from extraction: `crates/catalog-extract/src/lib.rs:230-251`.
- Bloom filters: the only mention is `design/catalog-model.md:714`. The reads that use them are EHDB's: `read_index_after` in `crates/ehdb-l0/src/engine.rs:1380-1467` at ehdb v0.4.5.
- wasm: `TOOL_KINDS`, `crates/catalog-model/src/constraints.rs:78`; `noetl_types.rs:34`; `design/catalog-model.md:261`.
- v1.1.0 (`0d68521`), `crates/catalog-model/src/ids.rs`: nothing persisted, `:4-6`; `@latest`, `:57-60`; nothing resolved, `:66-69`; the address schemes, `:155-167`; execution pinning left to the server, `:602`; `canonical_digest`, `:1225`.
- v1.2.0 (`77889e8`): `crates/catalog-model/src/typed/wasm.rs`; `noetl_types.rs:113-118`; `lib.rs:37-45`. A search of the store, API, ingest and extract crates found no use of these types. Planned work in `design/unified-catalog.md`: source addresses never resolved, `:115`; hot reload recorded, `:502`; the resolve route, `:521`; content by digest, §4.3 and `:681`; wasm capabilities, `:655`.
- Server, worker and CLI: taken from the book's own pages linked above. `noetl/server`, `noetl/worker` and `noetl/cli` were not read again for this page. That nothing in the server links the catalog's store is recorded by the catalog's own test, `crates/catalog-store/tests/spec_acceptance_traceability.rs`.

## Check your understanding

{{#quiz ../quizzes/ch16-07.toml}}
