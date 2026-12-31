# Four Datasets

<span class="status status-partial">PARTIAL</span>

The catalog stores everything it knows in EHDB, an append-only store
in which each *dataset* is a log of rows with a partition key and a
fold that turns the rows for one key into a current answer. The
catalog keeps four such logs, one for each thing a reader asks about:
entities, relations, attributes and types. It does not reuse ehdb's
own `d7_catalog` dataset. The four are:

| Constant | Dataset id | Forward key | What a forward read returns |
|---|---|---|---|
| `c1` | `c1_catalog_entity` | `path` | The versions of that path |
| `c2` | `c2_catalog_relation` | `from_path` | Edges leaving that path |
| `c3` | `c3_catalog_attribute` | `path` | Attributes on that path |
| `c4` | `c4_catalog_type` | `name` | That resource type |

The split follows the partition key. Entity and attribute reads are
by path, so those logs are keyed by path; but "what references X"
would be a full scan of a path-keyed log, so relations get a log of
their own. The README states the result as an invariant named AC3:
adding a resource type adds rows, not a fifth dataset.

## `d7_catalog` is already an ehdb dataset

EHDB reserves the names `d1` through `d10` for its own datasets, and
one of them, `d7_catalog`, is already a catalog. The catalog crate's
comment gives that as the reason it implements `Dataset` downstream
and uses a `c` prefix. That comment matches ehdb's exports more
closely than it matches ehdb's own file header.

At **ehdb v0.4.5**, the tag the catalog builds against:

- ehdb implements `Dataset` for `d7_catalog`. The file header calls it
  the playbook, tool and resource registry, one `CatalogOp` per
  register or deregister, folded by taking the last op for a path.
- ehdb exports dataset ids D1 through D10.
- The same crate's header still says "Still OUT (later work): the
  D3…D10 dataset impls".

The same registry is present at **ehdb v0.15.1**, the tag
[Chapter 13](ch13-00-ehdb.md) describes, and it still defines
`DATASET_D7_CATALOG`. Chapter 13 does not describe that dataset.

So at the pin the catalog builds against, ehdb already has a catalog
dataset with a different shape (`CatalogKind` of playbook, tool or
resource; content as a string; a deleted flag). `noetl/catalog`'s four
logs sit beside that dataset. They are not a documented replacement for
it in either repository's README.

## Reverse rows share the four logs

A second query dimension does not add a dataset. Each reverse index is
another row kind in an existing log, under a key that starts with the
control character U+0001. The README lists the first three; the fourth
is only in the code:

| Dataset | Constant | Synthetic key |
|---|---|---|
| `c1` | `TYPE_KEY_PREFIX` | `\u{1}type/<kind>` |
| `c2` | `EDGE_TO_KEY_PREFIX` | `\u{1}to/<path>` |
| `c3` | `REVERSE_KEY_PREFIX` | `\u{1}attr/<name>` |
| `c4` | `TYPE_REGISTRY_KEY` | `\u{1}alltypes` |

`c4`'s sentinel is one key for every declared type name, not one key
per type. The comment on `TYPE_REGISTRY_KEY` says a type listing that
only walked the six seeded names hid any type declared later, and that
the sentinel keeps the `Dataset` count at four.

Reverse lookups depend on EHDB matching an index key by exact string
equality: `read_index_after` returns rows whose `index_key` equals the
requested value, with no prefix matching.

Because many rows share one synthetic key, the fold for that key has
to accumulate a set. Taking only the last row is wrong, and wrong in
a quiet way. The catalog's authors report four readings from folds that
got this wrong: **1 of 49** objects using one attribute, **0 of 48**
after one of them unset it, **1 of 53** playbooks, and **1 of 40**
callers of one path (all four MEASURED by `noetl/catalog`; date and
number of runs not stated, recorded at commit `473b2d5`, dated
2026-10-07). The README's point is that the wrong answer looked
successful: a short plausible list, or an empty one, rather than an
error. The store's actual fold accumulates the set.

The repository gives differing accounts of where the readings came from:

- **A defect that was later corrected.** The README says the folds
  returned all four before they were keyed correctly. Two code comments
  say the 1 of 49 was measured on the real corpus before the correction.
- **A mistake planted on purpose**, to show that the tests catch it. The
  wiki says all four came from planting a fold that takes `.last()`. The
  test files say the same for the first three.
- **A different planted mistake for 1 of 40.** The header of that test
  file says the fold was changed to group by the key that every caller
  shares. It does not mention `.last()`.

A defect could have been found first and planted again later, but the
sources do not say so, and this page does not choose between the
accounts. None of them says that a production catalog served these
answers.

## Two tests, two counts

`catalog-model`'s AC3 test counts `impl Dataset` lines under that
crate's `src/` and expects **0**. The message in the test still says
"P1 is model-only" and that a later phase will land four datasets.

`catalog-store`'s AC3 test counts the same pattern under the store
crate and expects **4**. Its header says the model test remains true
and would now pass vacuously, because the impls moved.

The README on the same commit says AC3 asserts exactly four, so the
store test is the one that describes the tree. The model test's 0 only
covers `catalog-model`.

## Sources

- Catalog code at [`noetl/catalog`](https://github.com/noetl/catalog) git `473b2d5` (2026-10-07). Dataset constants and key prefixes: `crates/catalog-store/src/datasets.rs`, including the comments on the partition-key split, the `c` prefix and `TYPE_REGISTRY_KEY`.
- ehdb v0.4.5 (commit `688924f`, the tag in the catalog's `Cargo.toml`): `crates/ehdb-l0/src/registry.rs` (`d7_catalog`) and `crates/ehdb-l0/src/lib.rs` (D1–D10 exports and the "Still OUT" header). At ehdb v0.15.1 the same `registry.rs` still defines `DATASET_D7_CATALOG`. The rest of v0.15.1's `d1`–`d10` list was not audited, and Chapter 13 was not edited.
- Exact-match index reads: the catalog comment cites ehdb `engine.rs:1489`. At ehdb v0.4.5 the comparison `D::index_key(...) == index_value` is at `engine.rs:1445` and `:1454`. The behaviour is as the comment says; its line number is stale.
- Sentinels: the README's reverse-index table (`README.md:146-150`) has the `c1`, `c2` and `c3` keys. `TYPE_REGISTRY_KEY` is in `datasets.rs:186`.
- The four ratios (1 of 49, 0 of 48, 1 of 53, 1 of 40) are in the README (`README.md:130-134`), which says they were returned "before they were keyed correctly"; the header of `crates/catalog-api/tests/api_acceptance.rs` (`:10-14`) says the same. The 1 of 49 "on the real corpus" before the correction is in `crates/catalog-store/src/store.rs:809-811` and `datasets.rs:233`. The planted `.last()` for all four, and what each ratio counts, are in the wiki (`docs/wiki/Home.md:302-317`). In the `catalog-store` tests, `.last()` is named by the headers of `reverse_attribute_index.rs:11-24` (1 of 49, 0 of 48) and `type_index.rs:7-8` (1 of 53), while `reverse_edge_index.rs:22-36` attributes 1 of 40 to the closure in `relations_to` keyed on `index`. None of them gives a measurement date; the wiki page's 2026-10-06 is a refresh date. The accumulating fold is `fold_latest_by` in `crates/catalog-store/src/lib.rs`. This chapter did not re-run any of the faulty folds.
- AC3 tests: `crates/catalog-model/tests/adding_a_resource_type_costs_no_schema.rs` (expects 0) and `ac3_dataset_count_is_fixed.rs` in `catalog-store` (expects 4).
- Stale wiki: the staging wiki's home page, `docs/wiki/Home.md` (refreshed 2026-10-06), still says the count is 0 until a later phase (line 144). The same page also says the count "is still exactly four" (line 124), so it contradicts itself. The 0 matches the model test's wording, which only covers `catalog-model`, not the README or the store test on the same commit.

## Check your understanding

{{#quiz ../quizzes/ch16-03.toml}}
