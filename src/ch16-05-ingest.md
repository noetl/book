# Ingest and a New Type

<span class="status status-partial">PARTIAL</span>

Registering objects one request at a time ([16.4](ch16-04-api.md))
works for one playbook and not for a repository full of them. **Ingest**
is the bulk path: it walks a source, registers each YAML document it
finds, and records what each document refers to.

Two crates share the work:

```text
  source ──► catalog-ingest ──────────► catalog-store
  (directory   (find files, read kind,     (append entity, edges,
   or git ref)  path and version)           attributes)
                                               ▲
                               catalog-extract ┘
                               (what does this document refer to?)
```

`catalog-ingest` decides *which objects exist*. `catalog-extract` reads
one document and says *what it points at*. Extraction knows nothing
about files or storage, so the API uses the same code when an object is
registered with `extract` on.

## Choosing a source

Ingest reads from one of two places:

- **A directory**, as it is on disk now.
- **A git ref**, such as `origin/main`, read through `git` without
  touching the working tree.

The git form exists because of a wrong answer. The catalog's authors
searched a checkout for playbooks and found **none** under `adiona/`,
while `origin/main` of the same repository held **53** (both MEASURED by
`noetl/catalog`; date not stated, recorded at commit `473b2d5`; number
of runs not stated). The checkout was on an old side branch. Nothing had
failed: the search had read the wrong tree and reported it accurately. A
git ref in the source names the tree that was read.

There are two ways to start a run, and they spell the source
differently:

| | `catalog ingest` (command line) | `POST /api/catalog/ingest` |
|---|---|---|
| Directory | `--source /path` | `"source": "dir:/path"` |
| Git ref | `--source git:/repo@origin/main` | `"source": "git:/repo@origin/main"` |
| Git with no ref | Uses `HEAD` | Refused with 400 |
| Where paths are read | On the machine running the command | On the machine running the server |
| Store access | Opens the store directory itself | Goes through the server's lock |

Two consequences are easy to miss. Giving the command line the API's
`dir:` form makes it look for a directory literally named `dir:/path`,
which does not exist, so the run scans 0 files. And because the command
opens the store directly, it should not be pointed at a directory that a
running server is using: the store expects one writer.

A `subpath` narrows the run. For a directory it is a subdirectory. For a
git ref it is a plain text prefix, so `play` also matches `playbooks/`.

## From file to object

Ingest considers every `.yaml` and `.yml` file under the source. For
each one it needs two things from the document, and it skips the file if
either is missing:

| Read from the document | Becomes | If it is missing |
|---|---|---|
| Top-level `kind` | The resource type, lowercased | Skipped: "no top-level kind:" |
| `metadata.path` | The object's path | Skipped: "no metadata.path" |
| `metadata.version`, if it is a whole number | The version | Version 1 (DEFAULT) |

A file that is not valid YAML is the third reason to skip. There is no
fourth: **an unfamiliar kind is not a reason to skip a document.** An
earlier version of the code accepted only `playbook` and `subscription`,
and so refused four of NoETL's own six types.

The path comes from inside the document, not from the file's name. Two
files that declare the same `metadata.path` and version become one
object. The file read last wins, and both are counted as registered.

```admonish warning title="Ingesting a changed file usually replaces version 1"
A document without `metadata.version` is version 1 every time. The same goes for a version written as text, such as `"2.0"`. If the file changes and is ingested again, the new content replaces what version 1 returned, and no version 2 appears. Only the document is replaced: facts and edges found in the old content stay until somebody unsets or retracts them ([16.2](ch16-02-model.md)). The code's comment says this matches the server, which allocates a new version on each load. The ingest code does not allocate one.

If version 1 had been archived, ingesting the file again does not bring it back as the latest version ([16.4](ch16-04-api.md)).
```

A run is not a transaction. If the store fails partway, the run stops
with an error, and the documents already registered stay registered.
Nor does ingest remove anything: a playbook deleted from the source
stays in the catalog until somebody archives it.

## A report that shows its denominator

A count of registered documents sounds like success until you ask how
many files there were. So every run reports what it *scanned* next to
what it registered and what it skipped, with a reason for each skip. It
also reports counts by kind, and any type names that NoETL does not
know.

The run checks that `scanned` equals `registered` plus `skipped`. The
command exits with an error if it does not; the API returns the result
as `accounts_for_every_file`. The check is narrower than its name:

- **It covers the documents that were read.** A file that was found but
  could not be read is dropped before `scanned` is counted, without a
  message. The two sides still balance. For a git ref, git's default
  output also puts quotes around some file names, such as those with
  non-ASCII characters. The quoted name no longer ends in `.yaml` or
  `.yml`, so ingest skips that file too.
- **An empty run balances too.** A directory that does not exist gives
  0 scanned and no error. The command prints a warning for 0; the API
  leaves it to the caller to notice. A git ref that does not exist is an
  error in both.

Read `scanned` first, and compare it with the number of files you
expected.

`relations` counts edges *asserted*. A playbook that calls the same child
from two steps adds 2 to that count and one edge to the catalog.

## What extraction finds

Extraction looks at the document's own `kind` and answers two separate
questions.

**What does this document point at?** The answer becomes edges:

| Document | Where it looks | Edge |
|---|---|---|
| `subscription` | `spec.dispatch.playbook` | `invokes` a playbook |
| `subscription` | `spec.auth`, when it is a string (a template is stored as written) | `requires` a credential |
| **Any other kind** | Each `kind: playbook` (or `playbooks`) tool with a `path`, at any depth under `workflow:`, written as a mapping or as a flat list item | `invokes` a playbook |

**What is true about this document?** The answer becomes attributes:

| Document | What is recorded |
|---|---|
| Any kind | `labels.<name>` for each entry in `metadata.labels` |
| `subscription` | `spec.source`, `spec.mode`, `spec.activation`, `spec.stream` and `spec.consumer`, when they are single values |
| `playbook` | `uses_tool.<kind>` and `uses_credential.<alias>` |

The two questions are answered by different code, and the difference
shows in playbooks. The search for edges goes through the whole
`workflow:` tree and reads both forms of `tool:`, a mapping and an
[ordered list](ch05-02-ordered-tool-list.md). The search for tools and
credentials reads only the top-level steps, and only the mapping form.

The search for edges has a gap of its own. A list item can carry its
label in two ways, and only the flat one is understood:

```yaml
tool:
  - name: send              # flat label: gives an edge
    kind: playbook
    path: shop/send_mail
  - archive:                # nested label: gives no edge
      kind: playbook
      path: shop/archive_report
```

The search expects `kind` directly on the item. In the second item it is
one level down, so the call to `shop/archive_report` is passed over
without a message. Before you retire a playbook because `relations-to`
shows no callers, search the source for its path as well.

The gap in tool and credential facts matters in practice. Of **166** NoETL
test documents that have a
`tool:` key, **20** used only the list form and **37** used both
(MEASURED by `noetl/catalog`; date not stated, recorded at commit
`473b2d5`; number of runs not stated). A playbook written only with
lists has no `uses_credential` facts at all.

Four rules explain what you will find in the catalog afterwards:

- **Extraction does not turn a credential mapping into a fact.** A mapping
  under `auth:` may hold the secret itself, so extraction skips it. A string
  is taken to be an alias. Extraction cannot tell an alias from a secret
  pasted in its place, so such a secret would be recorded, in an
  attribute's name or as the target of an edge. Ingest still stores the
  whole document as written, including any secret in it, and object reads
  need no token ([16.4](ch16-04-api.md)).
- **A templated alias is skipped in a playbook only.** `{{ … }}` is not
  yet the name of anything, so it produces no `uses_credential` fact. A
  subscription's `spec.auth` has no such check: the template is stored
  as written, as an edge to a credential with that literal name.
- **The document is recorded as written.** If it names a tool kind the
  platform would reject, the fact is stored without a check, so that
  somebody can find it. A child's `path` is also stored as written, even
  if it is a template.
- **No version is invented.** The source names a child by path, so the
  edge has no target version.

Extraction runs only as part of registering a document. Ingest always
runs it. The API runs it only if the request sets `extract` to true; it
is off otherwise (DEFAULT). Improving extraction does not change what is
already in the catalog; the documents have to be ingested again.

## Adding a new type

The catalog has never heard of a `dashboard`. Here is one, as an
illustration:

```yaml
kind: Dashboard
metadata:
  path: shop/sales_board
  labels:
    team: data
workflow:
  - step: refresh
    tool:
      kind: playbook
      path: shop/nightly_report
panels:
  - title: Orders
    playbook: shop/orders_by_day
```

Ingesting it needs no code, no configuration and no new dataset:

1. The type `dashboard` is declared, because this run has not met it
   before.
2. `shop/sales_board` is registered as version 1.
3. `labels.team` is recorded.
4. The `refresh` step becomes an `invokes` edge to
   `shop/nightly_report`.
5. The report lists `dashboard` among the types NoETL does not know. If
   the file had said `Dashbaord`, that name would appear instead: a typo
   is reported, not refused.

Step 4 may be a surprise. A comment in the extraction code says that a
kind it does not know yields no references. The code does something
else: **every kind except `subscription` is searched the way a playbook
is.** An unknown kind yields no edges only when that search finds no
playbook tool under a `workflow:` block.

Two things are missing from the result:

- **`uses_tool.playbook` is not recorded.** Tool and credential facts
  are read only when the kind is `playbook`.
- **The panel's reference is not recorded.** Nothing looks under
  `panels:`, and nothing reports that it was passed over.

### When code is needed

So storing a new type is free, and *understanding* it may not be. If a
new kind keeps its references in a place of its own, such as `panels:`,
somebody has to add a case to `find_references`, and to
`find_attributes` for its facts. Subscriptions are the worked example:
they have no `workflow:` at all, and supporting them took a case in each
function and no change to storage.

### Whether it can be executed

For a type outside NoETL's own list, ingest declares `executable: true`
and `catalogued: true` (DEFAULT), because it has nothing better to go
on. It does this in every run, without looking at an earlier
declaration, and the latest declaration wins. If you declared
`dashboard` through the API with `executable: false`, the next ingest
that registers a dashboard sets it back to true. For NoETL's own types
the flags come from the seed, so ingest does not disturb them.

Nothing in the catalog acts on the flag today
([16.2](ch16-02-model.md)), so for now the effect is a wrong
description, not a wrong run.

## What later releases change

The extraction code and the `catalog` command are the same at catalog
v1.1.0 and v1.2.0 as at `473b2d5`. Ingest follows the same rules. The
one visible difference is at v1.2.0, where ten more type names are
known, such as `dataset` and `schema`. Ingest no longer reports them as
unfamiliar, and declares them as not executable.

The later design document, `design/unified-catalog.md`, plans these
changes. All are **TARGET** at v1.2.0:

- Read tool lists and nested steps when collecting tool and credential
  facts.
- Read more kinds of reference, including those in `mcp` and `agent`
  documents.
- Let the store allocate the version instead of taking it from
  `metadata.version`.
- Limit which directories the API's ingest may read. Today a caller with
  the token can point it at any path the server process can read.

## Sources

- Code facts are from [`noetl/catalog`](https://github.com/noetl/catalog) at git `473b2d5` (2026-10-07). Ingest: `crates/catalog-ingest/src/lib.rs`. The command: `crates/catalog-ingest/src/main.rs`. Extraction: `crates/catalog-extract/src/lib.rs`.
- Sources: directory and git walks, `catalog-ingest/src/lib.rs:151-224`; the git prefix test, `:181`; the stale checkout, `:19-31`. The command's source syntax, `main.rs:76-92`; the API's, `crates/catalog-api/src/handlers.rs:855-867`. One writer: `StoreConfig::shard_count` in `crates/catalog-store/src/store.rs:31-38`.
- Documents: kind, path and version, `catalog-ingest/src/lib.rs:243-300`; skip reasons, `:44-67`; the former allowlist, `:268-278`; registration, which stores the whole document, `:327-346`. The re-versioning comment is at `:228-230`.
- Report: `Ingested`, `:69-122`. Unreadable files are dropped at `:192-197` (git) and `:217-219` (directory). A missing directory returns an empty list, `:206-208`; a bad ref is an error, `:166-177`. The command's checks, `main.rs:117-135`. The catalog's tests: `crates/catalog-ingest/tests/ingest_accounting.rs`.
- `relations` counts assertions: `crates/catalog-store/src/store.rs:613-618`; one edge for each target and kind, `datasets.rs:437-457`.
- Edges: `catalog-extract/src/lib.rs:132-153`, `:257-290` and `:300-367`. `collect_tool` reads `kind` from the list item itself, `:335-341`, so a nested label hides it; this is from reading the code, and the crate's list tests use flat labels only. Registering again removes no fact or edge: `crates/catalog-store/src/store.rs:597-633`. Attributes: `:161-206`; tool and credential facts, `:407-460`; the subscription fields, `:106`. The two playbook tool kinds, `:100`. The template check is in the playbook code only, `:432-441`; a subscription's `spec.auth`, `:275-289`. When extraction runs: `catalog-ingest/src/lib.rs:336-338` for ingest; `handlers.rs:206-207` and `:238` for the API. No version on the target: `:230-251`. Unchecked extracted facts: `store.rs:343-377`.
- The fixture counts (166, 20 and 37, and 109 with only the mapping form) are from the comment at `catalog-extract/src/lib.rs:40-47`, and the counts of 0 and 53 playbooks from the comment at `catalog-ingest/src/lib.rs:19-31`, both at `473b2d5`. Neither comment gives a date. This chapter did not re-count them, or the 53 playbooks.
- Declared flags: `catalog-ingest/src/lib.rs:302-325`; the latest declaration wins, `store.rs:859-867`. The two values for an unknown type: `:321`.
- A `Dashboard` document that registers without a code change is in the catalog's own test, `ingest_accounting.rs:54-58` and `:102-126`. That document has no `workflow:`. The example on this page is an illustration traced through the code, not a recorded run.
- Where the catalog's comments and its code disagree (at `473b2d5`; the page follows the code):
  - The comment on `find_references` says an unknown kind yields an empty list (`catalog-extract/src/lib.rs:124-127`). The `match` below it sends every kind except `subscription` to the playbook search (`:141-151`).
  - The comment on `ingest` says defaulting to version 1 matches the server's re-versioning (`catalog-ingest/src/lib.rs:228-230`). The code allocates no version.
- v1.1.0 (`0d68521`) and v1.2.0 (`77889e8`): `catalog-extract/src` and `catalog-ingest/src/main.rs` are identical to `473b2d5`. In `catalog-ingest/src/lib.rs` only the store's type and the wording about known types differ. The ten names are in `crates/catalog-model/src/noetl_types.rs` at v1.2.0. Planned changes: `design/unified-catalog.md` at v1.2.0, §4.1 and §4.2.

## Check your understanding

{{#quiz ../quizzes/ch16-05.toml}}
