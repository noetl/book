# Two Catalogs

<span class="status status-partial">PARTIAL</span>

NoETL uses the word *catalog* for two different things, and keeping
them apart is the most important idea in this chapter. The
**internal catalog** is the platform's registry of its own objects:
playbooks, credentials, agents and the like. The **business catalog**
is a domain's data: the hotels, flights, items and orders that a
playbook reads and writes. The catalog repository's README draws this
line explicitly and says conflating the two is the mistake it exists
to prevent.

| | **Internal catalog** — this repository | **Business catalog** — not this repository |
|---|---|---|
| What it holds | NoETL's own objects | Domain data: hotels, flights, trips, items, orders, translations |
| Storage, as this repo states it | EHDB only. No external datastore | External Postgres, a third-party API, an object store |
| Interface | `/api/catalog/*` | A playbook step, under that playbook's policy |
| Who owns it | The platform | The domain |

The sentence the README asks the reader to keep:

> The internal catalog holds the playbook that reads the business data. It never holds the business data.

A playbook is the main bridge between the two catalogs. The playbook
is an object in the internal catalog; the data it reaches is not. The
README's concrete example is from `noetl/travel`. The playbook
`adiona/playbooks/catalog_list.yaml` is an internal object. The tables
it reads, `adiona.items`, `adiona.item_content` and
`adiona.item_category`, stay in external Postgres and are reached by a
`kind: postgres` step. The README says none of that business data
enters EHDB, and that it must not be pushed into this store as a
resource type, an attribute or a relation.

The same page says the business catalog is already the playbook
pattern, not a component to build: a domain that needs a catalog of
its data writes playbooks against its own stores. The README counts
**53** such playbooks under `adiona/playbooks/*.yaml` in the travel
example (MEASURED by `noetl/catalog`; count date not stated).

The table above is the repository's rule for its own store. It is not
a claim that a deployment serves this binary: the repository is still
marked design phase, and wiring it into the server (AC10) is open
([Chapter 16](ch16-00-distributed-catalog.md)).

## What the internal side says it holds

The README names six types: `playbook`, `credential`, `mcp`, `agent`,
`memory` and `subscription`. The code seed is
`noetl_resource_types` in `crates/catalog-model/src/noetl_types.rs`.
All six are constructed with `catalogued: true`, and the test in that
file asserts every seed has `catalogued: true`. `subscription` is
included with a module note that it is not a seeded `noetl.resource`
row. The function's own comment says the list is a convenience seed,
not an allowlist: an unknown name is reported, not refused.

Type names are case-normalized: `ResourceType::new` lowercases the
name. The wiki and the code comments tie this to a production problem:
the server's `noetl.catalog` table held rows under two spellings of the
same type, 875 as `Playbook` and 650 as `playbook` (MEASURED on
production by `noetl/catalog`; count date not stated, recorded at commit
`473b2d5`, dated 2026-10-07). A case-sensitive query then returned part
of the set and looked as if it had worked.

A resource type is not a tool kind. A resource type says what a catalog
entry *is*; a tool kind says what a workflow step *runs*. The two lists
overlap, which is why they are easy to confuse: `playbook` and
`subscription` are in both.
The model module says `agent` and `mcp` are resource types, and that
they are rejected as step tool kinds. The catalog's tests check its own
half of that: both names are known resource types, and setting
`uses_tool.agent` or `uses_tool.mcp` as an attribute is refused. The
server's rule has more to it, since it admits both as step kinds when a
flag is set ([5.1](ch05-01-tool-kinds.md)).

## Where the documents disagree about `credential`

```admonish note title="credential is catalogued in the seed and excluded in the spec"
At the commit this chapter describes, the repository says both of the following.

- The README, the wiki scope table, design spec §2.10, and `noetl_types.rs` include `credential` with `catalogued: true`. The seed test requires that flag.
- Design spec §1.1, §4.1 and §12 say `credential` is deliberately not catalogued, because the CLI diverts credentials elsewhere. `catalog-extract` records a `Requires` edge whose target type is `credential` and comments that the type is deliberately not held (`crates/catalog-extract/src/lib.rs`). The wiki's invariant list repeats "not catalogued". A unit test in `resource_type.rs` builds `ResourceType::new("credential", false, false)` to show the two booleans are independent. That call is not the seed.

This page follows the seed the API actually constructs, and it leaves the exclusion as an open disagreement inside one commit. It does not treat either sentence as overturned.
```

## `lang` is on the model and idle for NoETL objects

An attribute can carry a language, so that one entity could hold the
same attribute in several translations. For NoETL's own objects the
dimension is unused. `Attribute::new` sets `lang` to `None`, and the
store's neutral read keeps only those language-neutral values. The README
says this dimension was added from a business-catalog translation
pattern, that no internal consumer was found, and that it is not built
on further. Localized writes exist on the model (`Attribute::localized`)
and on the API; the README's "inert" is about NoETL's own objects, which
use `Attribute::new`.

## Sources

- [`noetl/catalog`](https://github.com/noetl/catalog) README, `docs/wiki` staging pages and `design/catalog-model.md` at git `473b2d5` (2026-10-07). The two-catalog table, the quoted sentence and the `noetl/travel` example are the README's.
- The count of **53** travel playbooks is the README's figure; this chapter did not re-count it.
- Seed types: `noetl_resource_types` in `crates/catalog-model/src/noetl_types.rs`. Lowercasing: `resource_type.rs`. The mixed-case production counts (875 and 650) come from code comments in `resource_type.rs:60-65` and `noetl_types.rs:167-169` and from the wiki, `docs/wiki/Home.md:82-85`. None of them says when the rows were counted. The wiki page dates its own refresh at 2026-10-06, which is not a count date. This chapter did not re-count those rows.
- Tool kinds: this chapter did not re-read the server's tool-kind enum; the rejection of `agent` and `mcp` as step tool kinds is as the catalog's model module states it. The overlap compares the seed (`noetl_types.rs:50-89`) with the catalog's copy of the tool-kind list (`constraints.rs:53-79`). The catalog's checks are the tests in `noetl_types.rs:193-204` and `constraints.rs:206-217`. The server flags are in [5.1](ch05-01-tool-kinds.md), at server v4.1.3.
- `credential`: README, wiki scope table and invariant list, design spec §1.1, §2.10, §4.1 and §12, `crates/catalog-extract/src/lib.rs`, and the unit test in `resource_type.rs`.
- `lang`: `crates/catalog-model/src/attribute.rs` (`Attribute::new`, `Attribute::localized`) and the `attributes` fold in `crates/catalog-store/src/store.rs`.

## Check your understanding

{{#quiz ../quizzes/ch16-01.toml}}
