# The Model

<span class="status status-partial">PARTIAL</span>

The catalog has to describe playbooks, credentials, agents and object
kinds nobody has thought of yet, without a new table for each. It does
that with four shapes, defined in the `catalog-model` crate:

```text
  ResourceType ──< Entity >── Attribute
                     │
                     └──< Relation >── Entity
```

- A **resource type** says what kind of object something is.
- An **entity** is one object of that type, at one version.
- An **attribute** is a typed fact about an object.
- A **relation** is a directed edge from one object to another, with a
  note of how the catalog learned about it.

Take a playbook `shop/nightly_report`, version 3 (an illustration, not
a shipped example). It carries the label `team: data`, one of its steps
queries Postgres with the credential alias `shop_reader`, and another
calls the playbook `shop/send_mail`. Each step has a single tool,
written as a mapping (`tool:` with `kind:` directly under it).
Registering the playbook with extraction turned on records:

| Shape | What is recorded |
|---|---|
| Entity | `playbook`, `shop/nightly_report`, version 3 |
| Attribute | `labels.team` = the text `data` |
| Attributes | `uses_tool.postgres` and `uses_tool.playbook`, each a true flag |
| Attribute | `uses_credential.shop_reader`, a true flag |
| Relation | `invokes` → the playbook `shop/send_mail`, provenance `Extracted` |

The same four shapes hold a subscription or an agent. What extraction
finds does depend on the kind of document: the `uses_tool` and
`uses_credential` facts, for example, are collected from playbooks
only. How facts are read out of a document is the subject of
[16.5](ch16-05-ingest.md); this section is about the shapes.

## A resource type is a row

A `ResourceType` is a small record, not a table or a code enum:

| Field | Meaning |
|---|---|
| `name` | The type's identity, lowercased when it is constructed |
| `executable` | Whether the platform can execute an object of this type |
| `catalogued` | Whether objects of this type belong in the catalog |
| `attribute_schema` | Optional: a declared shape for the type's attributes |
| `supertype` | Optional: a more general type that this one specializes |

EHDB's own catalog dataset, `d7_catalog`, makes the opposite choice:
its kind is a closed enum of `playbook`, `tool` and `resource`, so a
fourth kind there would be a code change in ehdb. In `noetl/catalog`
the type is a string on the entity plus a row that describes it.

The row describes; it does not enforce. The API copies `executable` and
`catalogued` into the declaration, but nothing in the store or the API
refuses an object because of either flag. `attribute_schema` and
`supertype` are further behind: the types can carry them, but no seeded
type sets them, the API's declare request has no field for them, and no
code reads them. The design spec suggests that `agent` could specialize
`playbook`. The seed does not declare that.

The six seeded names, and the disagreement over `credential`, are in
[16.1](ch16-01-two-catalogs.md). A resource type is also not a tool
kind, which that section explains.

## An entity is one object at one version

An entity is named by `(resource_type, path, version)`. The path is
chosen by the author, so its case is kept; only the type name is
lowercased. Beside the name, an entity carries:

- **`content`**, the source document. It is optional, and absent means
  "not fetched", which is different from an empty document.
- **`content_sha256`**, a checksum of the content. It is required, so a
  listing without bodies can still be compared with a copy held
  elsewhere. The checksum describes the entity; it does not name it.
  One case needs care: if an API request leaves `content` out, the API
  stores the checksum of an empty document. Only the `content` field
  then shows that the body was never supplied.
- **`archived_at`**, a soft-delete time. The store does not fill this
  field in when it archives; it appends an archive operation for that
  version, which then stops being returned as the latest.
- **`entity_id`**, a numeric id.

`version` is an unsigned 32-bit number. The model's comments compare
it with the server's existing Postgres column, a `SMALLSERIAL`, whose
limit of 32,767 versions per path could be reached by routine reloading.

When one object mentions another, it uses an **entity reference**: a
type, a path and an optional version. Leaving the version out means
"whichever is latest when this is resolved". A playbook step that names
a child by path alone has said nothing about a version, so the catalog
records none. Filling one in would be a claim the source never made.

```admonish note title="Where the code is looser than the model's description"
The triple is the model's identity, but the store does not enforce all of it. At `473b2d5`, and still at v1.2.0:

- **The caller picks the version.** The model's comment calls it monotonic per path. The store does not allocate or check it; the API uses 1 if the request gives none (DEFAULT). "Latest" is the highest version number that is not archived.
- **A version can be overwritten.** Registering the same path and version again, with different content, replaces what that version returns.
- **The type is not part of the storage key.** Entities are keyed by path, so two types registered under one path share one version history.
- **`entity_id` is not a usable handle.** The comments describe a stable id that can still find an archived entity. Ingest stores 0, the API defaults to 0 (DEFAULT), and the store has no lookup by id.

At v1.2.0 the catalog's own tests pin the overwrite and the shared path as known gaps.
```

## An attribute is a typed fact

An attribute has a name, a value and an optional language. The name is
free text with dots by convention, such as `labels.team`. The value is
one of seven variants:

| Variant | Holds |
|---|---|
| `Text` | A string |
| `Integer` | A 64-bit whole number |
| `Measure` | A floating-point number |
| `Flag` | True or false |
| `Timestamp` | Microseconds since the epoch, in UTC |
| `Ref` | An entity reference |
| `Json` | Opaque structured data |

Keeping the types apart means the text `"1"` and the number `1` remain
different values after a round trip. `Json` is the escape hatch. The
model's rule is that anything a reader will filter on gets a real
variant, and `is_queryable` returns false for `Json`. That rule is
advice today: outside the model's own tests nothing calls
`is_queryable`, and the store's reverse lookup finds objects by
attribute *name*, not by value.

This explains the shape of `uses_credential.shop_reader`. The alias is
in the name and the value is only a flag, so "which objects use this
credential?" is a lookup by name.

```admonish warning title="The credential lookup can miss playbooks"
Extraction collects `uses_tool.*` and `uses_credential.*` only from a step at the top level of `workflow:` whose `tool:` is a single mapping. A step that uses an [ordered tool list](ch05-02-ordered-tool-list.md) adds neither, so a playbook whose only use of `shop_reader` is inside a list is missing from the answer. Do not rotate a credential on this lookup alone.

Edges are collected separately, and that code does read lists: a `kind: playbook` item with a flat `name:` still produces its `invokes` edge. The catalog's own tests at v1.2.0 pin the missing attributes as a known gap.
```

**Attributes belong to a path, not to a version.** The `Attribute`
struct has an `entity_id`, but the store files attributes by path and
keeps the latest value for each name and language. Registering version
4 of a playbook sets the facts found in version 4. It does not unset a
fact that only version 3 had; that takes an explicit unset.

**Explicit writes are checked, extracted facts are not.** Setting an
attribute through the API checks four names against values the platform
accepts: `spec.source`, `spec.mode`, `spec.activation` and
`uses_tool.<kind>`. Everything else is accepted. Extraction skips the
check on purpose: if a document names a tool kind the platform would
reject, the catalog should record that, so that somebody can find it.

The language field is unused for NoETL's own objects
([16.1](ch16-01-two-catalogs.md)).

## A relation is a directed edge

A relation goes from one entity reference to another and has a kind:

| Kind | Meaning | Written by extraction? |
|---|---|---|
| `invokes` | One object runs another by path | Yes: a `kind: playbook` tool, or the playbook a subscription dispatches |
| `requires` | A declared dependency | Yes: the credential alias in a subscription's `spec.auth` |
| `derives_from` | Lineage | No |
| `supersedes` | A version replaces an earlier one | No |
| `annotates` | One object describes another | No |
| `references` | A foreign key, with its nullability, cardinality and delete rule | No |

All six can be asserted through the API. For `references`, the API
takes only the kind's name and stores a placeholder for the foreign-key
details, so those details are meaningful only when a Rust caller builds
the relation. The design spec lists five kinds; `references` is in the
code and not in that list.

A credential shows up in two different ways. A playbook's alias becomes
an attribute (`uses_credential.…`), while a subscription's becomes a
`requires` edge.

The store does not check that either end of an edge exists. That is
useful: an edge to a missing child is visible in the catalog before a
run fails on it. One edge is identified by its source path, target path,
target version and kind. Asserting it again replaces the earlier
assertion. An edge without a target version and an edge to version 3 of
the same path are two edges.

**Edges outlive the version that made them.** The source's version is
not part of an edge's identity, and registering a new version only adds
edges. If version 3 of a playbook calls `shop/send_mail` and version 4
does not, the edge is still there after version 4 is registered, until
someone retracts it. So an extracted edge means that some registered
version named the target, not that the latest one does. This is the same
rule as for attributes.

## Provenance: how the catalog knows

Two edges can look the same and mean different things. "The document
says it calls this playbook" is a statement of intent; "execution 42
called this playbook" is evidence. The model keeps them apart in the
relation's `discovered_by` field:

| Provenance | Claim | Written today by |
|---|---|---|
| `Declared` | Someone stated it | An edge posted to the API |
| `Extracted` | It was parsed out of the document, at a given time | Registration with extraction, and ingest |
| `Observed` | A real execution, named by id, showed it | Nothing |

Only `Observed` counts as evidence of execution. The type exists and
survives a round trip in the tests, but no code in the repository writes
it. So every edge in the catalog today is a claim, not a record of
something that ran.

Three details matter when reading provenance:

- **It is on relations only.** An attribute has no provenance field, so
  an extracted `uses_tool.postgres` and one set by hand look the same.
- **It is not part of the edge's identity.** If an extracted edge is
  later posted by hand, the edge reads as `Declared`. The API's relation
  reads return the other end of the edge and its kind, and leave
  provenance out.
- **Its time is in the wrong unit.** The model documents the
  `Extracted` time as microseconds. The API and the ingest command pass
  seconds. The same is true of the time passed when a version is
  archived. A reader that trusts the comment will get dates in 1970.

## Adding a new type

Because a type is a row, adding one takes no schema change:

1. **Declare it.** Append a `ResourceType`, for example by posting a
   name to `/api/catalog/types`.
2. **Register objects of it.** They go into the same datasets as every
   other type ([16.3](ch16-03-datasets.md)).
3. **Teach extraction, only if you need to.** If the new kind of
   document keeps its references somewhere new, `catalog-extract` needs
   code to read them ([16.5](ch16-05-ingest.md)).

The model crate has a test for this property: it builds a type called
`widget` that the code has never heard of, gives it an entity, two
attributes and a relation, and asserts that the crate's `Dataset` count
did not change.

Step 1 is not a gate. The store accepts an entity whose type was never
declared, and there is no list of permitted names. Three consequences
follow:

- **A typo becomes a type.** Declaring a type through the API returns
  whether NoETL already knows the name, and ingest reports names it does
  not recognize. Neither refuses. Registering an object through the API
  gives no hint at all: its reply does not mention the type.
- **An undeclared type is easy to miss.** Listing objects without
  naming a type walks the declared types only. Ingest avoids this by
  declaring each type the first time it meets it.
- **Known names keep their seeded flags.** Declaring `credential` as
  executable has no effect; the API takes the flags from the seed.

The extraction code's comment says that an unknown kind yields no
references. The code is a little broader: for references, every kind
except `subscription` is read as a playbook would be, so a new kind that
has a `workflow:` block gets its `kind: playbook` steps recorded as edges
without any new code. Attributes are narrower. Labels are read from any
kind, but `uses_tool.*` and `uses_credential.*` only when the kind is
`playbook`, so an `agent` document with the same workflow gets the edges
and not those facts.

## What later releases add

The four shapes above are the same at catalog v1.1.0 and v1.2.0: the
source files for types, entities, attributes, relations and constraints
are identical to those at `473b2d5`. By v1.1.0 the records that wrap
them in the logs had moved from `catalog-store` to `catalog-model`,
next to a `CatalogRepository` trait that the API is now written against.

The two releases also add identity, lifecycle and version-metadata types
to `catalog-model`. They are in-memory types only: at v1.2.0, the store
and the API do not persist or resolve them, and persisting and resolving
them is still design. Sources lists what each release added.

The later design document, `design/unified-catalog.md`, plans to close
several of the gaps on this page: refuse a second registration of an
existing version with different content, allow one type per path, write
`Observed` edges, and store extraction times in microseconds. All four
are **TARGET** at v1.2.0.

## Sources

- Code facts are from [`noetl/catalog`](https://github.com/noetl/catalog) at git `473b2d5` (2026-10-07), the commit the rest of the chapter uses. The four shapes: `crates/catalog-model/src/resource_type.rs`, `entity.rs`, `attribute.rs` and `relation.rs`.
- Types: declare request and seeded flags, `crates/catalog-api/src/handlers.rs:95-142`; seed, `crates/catalog-model/src/noetl_types.rs:50-104`; listing without a type, `handlers.rs:283-315`; ingest's declaration on first use, `crates/catalog-ingest/src/lib.rs:312-325`.
- Entities: version folding and "latest", `crates/catalog-store/src/store.rs:641-686`; the API's defaults, `handlers.rs:194-211`; the checksum of a request without `content`, `handlers.rs:227-234`; the reply to registering an object, `handlers.rs:213-219`; ingest's `entity_id` of 0, `catalog-ingest/src/lib.rs:327-335`.
- Attributes: fold by name and language, `store.rs:691-718`; checked and unchecked writes, `store.rs:322-377`; the four constraints, `crates/catalog-model/src/constraints.rs:98-160`; extracted names, `crates/catalog-extract/src/lib.rs:161-206` (the playbook-only test is at `:187-189`) and `:407-460` (top-level steps with a mapping-form `tool:`, `:422-444`).
- Relations: edge identity, `crates/catalog-store/src/datasets.rs:437-457`; registration only asserts edges, `store.rs:597-633`; explicit retraction, `store.rs:454-482`; extraction, `catalog-extract/src/lib.rs:132-153`, `:230-290` and `:335-367`; the API's assertion, `Declared` provenance and placeholder foreign key, `handlers.rs:652-694`, with `relation.rs:143-157`; the API's edge view, `handlers.rs:705-730`.
- Provenance time unit: documented as microseconds in `relation.rs:199-200` and `datasets.rs:43-46`; passed as seconds in `handlers.rs:239-242`, `:353-356` and `:821-824`, and in `crates/catalog-ingest/src/main.rs:97`.
- New type test: `crates/catalog-model/tests/adding_a_resource_type_costs_no_schema.rs`.
- EHDB's closed kind: `CatalogKind` in ehdb `crates/ehdb-l0/src/registry.rs:33-40`. The file is identical at ehdb v0.4.5 (the tag `473b2d5` pins) and v0.15.1.
- Where the catalog's docs and its tree disagree about the model (at `473b2d5`; the page follows the code):
  - The design spec, §4.4, lists five relation kinds. The code has six.
  - The design spec, §4.3, shows an attribute without a language. The code has one; §12 of the same document records the reversal.
  - The design spec, §4.3, maps today's `workload:` and `workflow:` blocks to `Json` attributes. `find_attributes` records neither.
  - The model's comments call `version` monotonic and `entity_id` a stable id that still finds an archived entity. The store does neither.
  - The README calls an object `(resource_type, path, version)`. The store's key for an entity is the path.
- Known gaps at v1.2.0, each pinned by a test named `gap_…`: overwriting a version and two types on one path, `crates/catalog-store/tests/gap_characterization.rs`; extraction time in seconds, `crates/catalog-api/tests/gap_characterization.rs`; no `uses_tool.*` or `uses_credential.*` from a tool list, `gap_sequence_form_tool_is_missing_from_uses_tool_facts` in `crates/catalog-extract/tests/gap_characterization.rs`. The extraction source is identical at `473b2d5` and v1.2.0. `design/unified-catalog.md` at v1.2.0 says that nothing writes `Observed`.
- Later release tags (v1.1.0 and v1.2.0, 2026-12-11). Everything below is a type in `catalog-model`. At v1.2.0, `catalog-store` and `catalog-api` use none of it except the type names:
  - **Reference grammar** (v1.1.0): `[catalog://] (path[@selector] | digest) [#digest]`. A digest is `sha256:` plus 64 lowercase hex digits. The text after `@` is read in a fixed order: all digits is a revision (`@3`), then a digest, a full semver, a range (`^ ~ = < > *`), `latest`, then a tag. Forms such as `2.0`, `v1.2.3` or `Prod` are refused.
  - **`canonical_digest`** (v1.1.0): the `sha256` of the canonical JSON of a YAML document. The code calls it byte-identical to the server's playbook digest, and a fixture test with server-produced vectors checks that. Formatting and comments do not change it.
  - **`Lifecycle`** (v1.2.0): `Draft`, `Published`, `Deprecated`, `Yanked`, with five allowed transitions. `Yanked` is terminal, but an exact revision or digest still resolves it. Self-transitions are refused. `Archived` stays the separate v1 soft-delete.
  - **`VersionMeta`** (v1.2.0): per-version metadata: a required content digest and media type, and optional API version, semver, bundle manifest digest, publisher, lock, TTL and source. The media types include `application/vnd.noetl.playbook+yaml`. It travels next to an entity, not inside it.
  - **Typed facades** (v1.2.0): `PlaybookVersion`, `ToolDef`, `WasmModule`, `Bundle`, `PublisherKey` and `TrustPolicy`, each convertible to and from the generic parts. Nothing verifies a signature or loads a trust policy.
  - **Ten v2 resource types** (v1.2.0): `tool`, `wasm_module`, `bundle`, `schema`, `lock`, `dataset`, `artifact`, `model`, `publisher_key` and `trust_policy`. They come from the design, not from `noetl.resource`. All ten are catalogued and not executable.
- Later releases, all in `crates/catalog-model`: reference grammar `src/ids.rs:10-15`, refused forms `:17-29`; `canonical_digest` `src/ids.rs:1225`, parity test `tests/canonical_digest_parity.rs`; `Lifecycle` `src/lifecycle.rs:9-33` and `:83-94`; `VersionMeta` `src/lifecycle.rs:293`, media types `:226-240`, placement `:3-7`; typed facades `src/typed/`, no signature verification `src/lib.rs:37-45`; v2 types `src/noetl_types.rs`; the moved log records `src/ops.rs` and the trait `src/repository.rs` (both present at v1.1.0). Persisting and resolving the new types is described in `design/unified-catalog.md`.

## Check your understanding

{{#quiz ../quizzes/ch16-02.toml}}
