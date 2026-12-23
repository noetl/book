# The Model

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> **Not yet written.** This section will explain the catalog's data
> model: how every object is an *entity* of some *resource type*,
> named by `(resource_type, path, version)`; how *attributes* attach
> facts to an entity and *relations* connect one entity to another;
> and how each fact records its *provenance*: `Declared`, `Extracted`
> or `Observed`. Adding a kind of object means declaring a new
> `ResourceType`, which adds rows rather than a new dataset
> ([16.3](ch16-03-datasets.md)). The disagreement over
> whether `credential` is catalogued is already covered in
> [16.1](ch16-01-two-catalogs.md).

Catalog v1.1.0 and v1.2.0 add identity, lifecycle and version-metadata
types to `catalog-model`. They are in-memory types only: at v1.2.0, the
store and the API do not persist or resolve them, and persisting and
resolving them is still design. Sources lists what each release added.

## Sources

- When written, the section will describe `crates/catalog-model` at git `473b2d5` (2026-10-07), the commit the rest of the chapter uses, and facts will stay on that commit.
- Later release tags (v1.1.0 and v1.2.0, 2026-12-11). Everything below is a type in `catalog-model`. At v1.2.0, `catalog-store` and `catalog-api` use none of it except the type names:
  - **Reference grammar** (v1.1.0): `[catalog://] (path[@selector] | digest) [#digest]`. A digest is `sha256:` plus 64 lowercase hex digits. The text after `@` is read in a fixed order: all digits is a revision (`@3`), then a digest, a full semver, a range (`^ ~ = < > *`), `latest`, then a tag. Forms such as `2.0`, `v1.2.3` or `Prod` are refused.
  - **`canonical_digest`** (v1.1.0): the `sha256` of the canonical JSON of a YAML document. The code calls it byte-identical to the server's playbook digest, and a fixture test with server-produced vectors checks that. Formatting and comments do not change it.
  - **`Lifecycle`** (v1.2.0): `Draft`, `Published`, `Deprecated`, `Yanked`, with five allowed transitions. `Yanked` is terminal, but an exact revision or digest still resolves it. Self-transitions are refused. `Archived` stays the separate v1 soft-delete.
  - **`VersionMeta`** (v1.2.0): per-version metadata: a required content digest and media type, and optional API version, semver, bundle manifest digest, publisher, lock, TTL and source. The media types include `application/vnd.noetl.playbook+yaml`. It travels next to an entity, not inside it.
  - **Typed facades** (v1.2.0): `PlaybookVersion`, `ToolDef`, `WasmModule`, `Bundle`, `PublisherKey` and `TrustPolicy`, each convertible to and from the generic parts. Nothing verifies a signature or loads a trust policy.
  - **Ten v2 resource types** (v1.2.0): `tool`, `wasm_module`, `bundle`, `schema`, `lock`, `dataset`, `artifact`, `model`, `publisher_key` and `trust_policy`. They come from the design, not from `noetl.resource`. All ten are catalogued and not executable.
- Later releases, all in `crates/catalog-model`: reference grammar `src/ids.rs:10-15`, refused forms `:17-29`; `canonical_digest` `src/ids.rs:1225`, parity test `tests/canonical_digest_parity.rs`; `Lifecycle` `src/lifecycle.rs:9-33` and `:83-94`; `VersionMeta` `src/lifecycle.rs:293`, media types `:226-240`, placement `:3-7`; typed facades `src/typed/`, no signature verification `src/lib.rs:37-45`; v2 types `src/noetl_types.rs`. Persisting and resolving them is described in `design/unified-catalog.md`.
