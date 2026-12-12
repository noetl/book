# The Model

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. This section will cover `ResourceType`, `Entity`
> `(resource_type, path, version)`, attributes, relations and
> provenance (`Declared`, `Extracted`, `Observed`) as
> `crates/catalog-model` defines them at git `473b2d5`. The
> `credential` disagreement is already in
> [16.1](ch16-01-two-catalogs.md). Facts stay on that commit.

```admonish note title="Since this section was planned: catalog v1.1.0 and v1.2.0 (2026-12-11)"
Two tags add to `crates/catalog-model`. Everything below is a type in that crate. At v1.2.0, `catalog-store` and `catalog-api` use none of it except the type names. Persisting and resolving it is still design (`design/unified-catalog.md`).

- **Reference grammar** (v1.1.0, `src/ids.rs:10-15`): `[catalog://] (path[@selector] | digest) [#digest]`. A digest is `sha256:` plus 64 lowercase hex digits. The text after `@` is read in a fixed order: all digits is a revision (`@3`), then a digest, a full semver, a range (`^ ~ = < > *`), `latest`, then a tag. Forms such as `2.0`, `v1.2.3` or `Prod` are refused (`:17-29`).
- **`canonical_digest`** (v1.1.0, `src/ids.rs:1225`): the `sha256` of the canonical JSON of a YAML document. The code calls it byte-identical to the server's playbook digest, and a fixture test with server-produced vectors checks that (`tests/canonical_digest_parity.rs`). Formatting and comments do not change it.
- **`Lifecycle`** (v1.2.0, `src/lifecycle.rs:9-33`, `:83-94`): `Draft`, `Published`, `Deprecated`, `Yanked`, with five allowed transitions. `Yanked` is terminal, but an exact revision or digest still resolves it. Self-transitions are refused. `Archived` stays the separate v1 soft-delete.
- **`VersionMeta`** (v1.2.0, `src/lifecycle.rs:293`): per-version metadata: a required content digest and media type, and optional API version, semver, bundle manifest digest, publisher, lock, TTL and source. The media types include `application/vnd.noetl.playbook+yaml` (`:226-240`). It travels next to an entity, not inside it (`:3-7`).
- **Typed facades** (v1.2.0, `src/typed/`): `PlaybookVersion`, `ToolDef`, `WasmModule`, `Bundle`, `PublisherKey` and `TrustPolicy`, each convertible to and from the generic parts. Nothing verifies a signature or loads a trust policy (`src/lib.rs:37-45`).
- **Ten v2 resource types** (v1.2.0, `src/noetl_types.rs`): `tool`, `wasm_module`, `bundle`, `schema`, `lock`, `dataset`, `artifact`, `model`, `publisher_key` and `trust_policy`. They come from the design, not from `noetl.resource`. All ten are catalogued and not executable.
```
