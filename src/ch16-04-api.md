# The HTTP API

<span class="status status-partial">PARTIAL</span>

The store in [16.3](ch16-03-datasets.md) is a Rust library. The
`catalog-api` crate puts HTTP in front of it, and its `catalog-server`
binary serves the result under `/api/catalog/*`. There is no SQL and no
query language: each question the catalog can answer is a route.

Three ideas explain most of the design:

1. **A read returns everything it was asked for, or an error.** There
   are no pages.
2. **A write needs a token. A read does not.**
3. **A delete appends.** Nothing is erased, so most removals can be
   undone.

Suppose the credential alias `shop_reader` is due for rotation (an
illustration, using the playbook from [16.2](ch16-02-model.md) and a
subscription, `shop/order_events`). The question "what uses it?" takes
two requests, because the catalog records the two kinds of user
differently. A playbook's alias is an attribute:

```text
GET /api/catalog/by-attribute?name=uses_credential.shop_reader

{ "name": "uses_credential.shop_reader",
  "count": 1,
  "paths": ["shop/nightly_report"] }
```

A subscription's alias is a `requires` edge that points at the
credential:

```text
GET /api/catalog/relations-to/shop_reader

{ "path": "shop_reader",
  "count": 1,
  "callers": [{ "from_path": "shop/order_events", "kind": "requires" }] }
```

Neither reply mentions the other. Somebody who stops after the first
request rotates the credential and may break the subscription.

## The routes

The router registers one group of routes for each shape in the model,
and a few for running the service. **Token** marks the routes that need
the internal token.

| Route | What it does | Token |
|---|---|---|
| `POST /api/catalog/types` | Declare a type | yes |
| `GET /api/catalog/types` | The names NoETL knows, and the names declared in this store | |
| `GET /api/catalog/types/{name}` | One declared type | |
| `POST /api/catalog/objects` | Register an object, optionally with extraction | yes |
| `GET /api/catalog/objects` | Paths of one type (`?type=`), or of every declared type | |
| `GET /api/catalog/objects/{path}` | The latest version, and a list of versions | |
| `DELETE /api/catalog/objects/{path}?version=N` | Archive one version | yes |
| `POST /api/catalog/restore` | Undo an archive | yes |
| `POST /api/catalog/attributes` | Set an attribute | yes |
| `GET /api/catalog/attributes/{path}` | Attributes on a path, optionally in one language (`?lang=`) | |
| `DELETE /api/catalog/attributes/{path}?name=N` | Unset an attribute, or one translation of it (`&lang=`) | yes |
| `GET /api/catalog/by-attribute?name=N` | Which paths carry this attribute | |
| `POST /api/catalog/relations` | Assert an edge | yes |
| `DELETE /api/catalog/relations` | Retract an edge | yes |
| `GET /api/catalog/relations/{path}` | Edges leaving a path | |
| `GET /api/catalog/relations-to/{path}` | Edges arriving at a path | |
| `POST /api/catalog/ingest` | Walk a source and register what it holds ([16.5](ch16-05-ingest.md)) | yes |
| `GET /api/catalog/constraints` | The limits on attribute names and values for an explicit write | |
| `POST /api/catalog/tick` | Run the store's maintenance pass | yes |
| `GET /api/catalog/health` | Status, version and part counts | |
| `GET /metrics` | Prometheus counters | |

A catalog path contains slashes, so `{path}` takes the rest of the URL.
That is why restore is a route of its own with the path in its body:
nothing can follow a segment that swallows everything after it.

The maintenance route exists because EHDB does not seal, merge or
reclaim old parts of a quiet dataset unless its caller asks. The
catalog server does not start a timer for this; something outside has to
call `tick`. [16.6](ch16-06-ehdb-pin.md) is where that requirement
belongs.

```admonish note title="The server has its own /api/catalog routes"
`noetl/server` also serves routes under `/api/catalog/*`, over its own catalog ([3.4](ch03-04-two-catalogs.md)). Some names, such as `/api/catalog/restore`, exist in both. This section is about the separate `catalog-server` process, which nothing in `noetl/server` links ([Chapter 16](ch16-00-distributed-catalog.md)).
```

## Whole answers, with a count

A page of results is a partial answer. For "what uses this
credential?", a caller who misses the "next page" link rotates the
credential and breaks whatever was on page two. So the listings and
lookups return the complete set together with a `count`, and offer no
limit or offset. The cost is that a large answer is a large response.

The set is complete because of the fold described in
[16.3](ch16-03-datasets.md): many rows share one key, and the store
keeps the latest row for each member of the set, not only the last row
under the key.

"Complete" means complete with respect to what the catalog recorded.
An answer can list too little or too much, for six reasons:

- **An empty answer is not a "no".** The attribute and relation reads
  return 200 with a `count` of 0 for a path or name the catalog has
  never seen. Only an object or a type read by name returns 404.
- **One question can need two lookups.** `by-attribute` finds the
  playbooks that use a credential, and `relations-to` finds the
  subscriptions, as in the example above.
- **An object registered without extraction has no extracted facts.** The
  API extracts only on request. A playbook posted without `extract`
  appears in neither lookup unless somebody adds its facts by hand.
- **Extraction misses some uses** ([16.5](ch16-05-ingest.md)). In a
  playbook, it does not record a credential used only inside an ordered
  tool list or a nested step. It records none for other kinds, such as an
  `agent`, except a subscription. An alias written as a template cannot
  be found under its real name. Calls to child playbooks can be missed
  too, when a tool list uses nested labels.
- **Old facts stay.** Registering a playbook again adds the facts found
  now and removes none, so one that no longer uses `shop_reader` is still
  listed ([16.2](ch16-02-model.md)). Archiving removes none either: an
  archived playbook leaves the object listing, but not these lookups.
- **An undeclared type is missing from the untyped listing,** which
  walks declared types only.

So use both lookups to find what a rotation may affect, check each
result against the current document, and do not treat the list as proof
that nothing else is affected.

Translated attributes add a gap of their own. `by-attribute` keeps one
entry per path and name, whatever the language:

- Unsetting the language-neutral value removes the path from the answer,
  even if translations remain.
- Unsetting one translation never removes the path, even if it was the
  last value left.

`GET /api/catalog/attributes/{path}` without `lang` returns and counts
only the neutral values; its `languages` field names the languages it
left out. NoETL's own objects do not use languages
([16.1](ch16-01-two-catalogs.md)), so this matters only to a client that
writes translations itself.

```admonish warning title="relations-to can lose a caller"
The forward log keeps an edge to `shop/send_mail` and an edge to version 3 of `shop/send_mail` as two edges. The reverse index does not store the target's version, so both share one reverse entry per caller and kind. Retracting either edge marks that entry as gone. `relations-to` then omits the caller, although `relations` on the caller's own path still shows the other edge. This is from reading the code at `473b2d5`, and the logic is the same at v1.2.0; the catalog has no test for it.
```

## Writes: one token, one writer

A write must carry `Authorization: Bearer <token>`, and the token must
match `NOETL_INTERNAL_API_TOKEN` in the server's environment. The
variable is read once, at startup. Two failures are kept apart:

| Reply | Meaning | Who has to act |
|---|---|---|
| **503** | The server has no token configured, or a blank one | The operator |
| **403** | The header is missing, is not a bearer token, or does not match | The caller |

The 503 is the more important choice. A server that treated "no token
set" as "no token needed" would open its write path whenever a
deployment forgot the variable. This one refuses every write instead,
and keeps answering reads. It prints a warning at startup if the
variable is unset; a variable that is set but blank gets the 503 without
the warning.

It is one shared token, not a set of permissions. Anyone who holds it
can archive an object as easily as add one, and the logs do not record
who made a change.

Behind the token, every store operation takes one lock. EHDB expects a
single writer for each partition, and the catalog keeps to that with a
mutex around the whole store. Reads take the same lock, so a long write
also holds up reads. The longest one is ingest, which keeps the lock
while it walks its source. If a write panics while it holds the lock,
later store requests get a 500 rather than an answer from a store whose
order may be broken.

```admonish warning title="Reads are open, including the sensitive one"
Reads need no token, because the catalog holds an inventory of the platform's objects and not tenant data. But `by-attribute` will tell anybody who can reach the port which playbooks use a given credential alias, and `relations-to` does the same for subscriptions. A comment in the crate at `473b2d5` calls `by-attribute` an exception to open reads; the handler has no check. The comment was corrected by v1.2.0, where a test pins the open lookup as a known gap.

Object reads also return the stored document. Extraction skips a credential written as a mapping, but registering a document stores its whole text, including any secret in it. If a secret is pasted where an alias belongs, extraction takes it for a name and records that too ([16.5](ch16-05-ingest.md)).

The binary listens on `127.0.0.1:8091` (DEFAULT). The repository's container image sets `0.0.0.0:8091` (DEFAULT for the image), so there the network around the container is what limits who can read.
```

## Registering an object

A registration names a type, a path and a version, and usually carries
the document:

```json
{
  "resource_type": "playbook",
  "path": "shop/nightly_report",
  "version": 3,
  "content": "kind: Playbook\n...",
  "extract": true
}
```

- **`version`** is the caller's choice, and is 1 if left out (DEFAULT).
  Sending the same path and version again replaces what that version
  returns ([16.2](ch16-02-model.md)).
- **`extract`** is off unless requested (DEFAULT). When it is on, the
  store also records the edges and facts it finds in `content`. The
  reply counts them.
- **Extraction does not decide whether the object is accepted.** If
  `content` is not valid YAML, the object is still registered, and the
  reply says 0 relations and 0 attributes. A valid document that refers
  to nothing gets the same reply.
- **The document's own `kind` steers extraction,** not `resource_type`.
  The API does not compare the two.

An explicit write to `/attributes` is treated more strictly, because the
caller is asserting a fact. Three attribute names, `spec.source`,
`spec.mode` and `spec.activation`, have a fixed set of allowed values.
For `uses_tool.<kind>`, the kind must be one the catalog accepts and the
value must be a flag, true or false. `/constraints` publishes these
limits so that a refused caller can see what would be accepted.

An attribute value may be plain JSON, such as `true` or `"data"`, or the
tagged form that reads return, such as
`{"type": "text", "value": "data"}`. Accepting the tagged form means a
client can write back exactly what it read.

## Removing and restoring

`DELETE` on an object archives **one version**, and the version is
required. The store appends an archive operation. `latest` is the
highest live version, so it moves only if that is the version you
archived: archiving version 1 while version 3 is live leaves `latest` at
3. The path leaves the listing only when no live version is left.
`restore` appends the opposite operation.

The other two deletes also append. Unsetting an attribute or retracting
an edge has no restore route: the way back is to set or assert it again.
A retraction takes the same body as the assertion, because an edge has
no id of its own.

The checks before a removal are light. The archive route returns 404
only if the path has no live version at all. Archiving version 9 of a
path that has only version 1 returns 200, and so does restoring a
version that was never registered. A 200 means that the operation was
appended, not that something changed.

### `latest` and `versions` can disagree

`GET /api/catalog/objects/{path}` returns two fields computed in two
different ways, and archiving separates them:

- **`latest`** replays every operation on each version. It tracks the
  document and the archived state separately.
- **`versions`** looks only at the *last* operation on each version, and
  includes the version only if that operation was a registration.

| Operations on version 1, in order | In `versions`? | Is it `latest`? |
|---|---|---|
| register | yes | yes |
| register, archive | no | no |
| register, archive, **restore** | **no** | **yes** |
| register, archive, **register again** | **yes** | **no** |

In the third row the object is live again, and `versions` still leaves
it out. In the fourth, registering an archived version again does not
bring it back: only `restore` clears the archived state, although the
object listing and `versions` both show the path. So use `latest` to
decide whether an object is live, and do not read `versions` as the list
of live versions.

The table is from reading the store's code at `473b2d5`; this chapter
did not run it. The code is the same at v1.2.0, where the catalog's own
API page documents the third row.

## Status codes

| Status | When |
|---|---|
| 200 | The read was answered, or the write was appended |
| 400 | The request is wrong: an unknown relation kind, a refused attribute value, an empty type name, an unusable ingest source |
| 403, 503 | The token checks above |
| 404 | No object, or no declared type, by that name |
| 500 | The store failed, or its lock is poisoned |

Two details matter to a client that retries on 500 and gives up on 400.
The API chooses between them by matching words in the store's error
message, and anything it does not recognise becomes a 500. Ingest is the
exception: once a run has started, it reports every failure as 400,
including a storage failure partway through.

The table covers the replies that the catalog's own code writes. The web
framework, axum, parses the query and the body before the handler runs.
If it cannot, for example because a required field is missing, it
answers by itself, with a status of its own choosing that no catalog
test checks. So a malformed write is rejected as malformed even when it
has no token.

## What later releases change

The route list is the same at catalog v1.1.0 and v1.2.0. Inside, the API
now talks to a `CatalogRepository` trait instead of the store type. At
v1.2.0 the types that the API reports as known include ten more names,
and declaring one of them takes its flags from the seed.

The later design document, `design/unified-catalog.md`, keeps these
routes and plans several changes. All of them are **TARGET** at v1.2.0:

- A separate token scope for sensitive reads, which `by-attribute` would
  require for `uses_credential.*`. Publish and admin scopes would join
  it, each falling back to today's token.
- A refusal when an existing version is registered with different
  content.
- An actor recorded on object, attribute and relation operations.
- A list of directories that ingest may read, empty unless set.

## Sources

- Code facts are from [`noetl/catalog`](https://github.com/noetl/catalog) at git `473b2d5` (2026-10-07). Routes: `router`, `crates/catalog-api/src/lib.rs:81-135`; the restore route's shape, `:100-104`. Every handler is in `crates/catalog-api/src/handlers.rs`.
- Token: `crates/catalog-api/src/auth.rs:16-52`; read once at startup, `lib.rs:43-69`; the startup warning tests only for an unset variable, `src/main.rs:16-23`. No caller identity: `EntityOp`, `AttributeOp` and `RelationOp` in `crates/catalog-store/src/datasets.rs`.
- Lock: `lib.rs:12-19` and `handlers.rs:46-58`; ingest holds it, `handlers.rs:826-830`. `/metrics` and `/constraints` do not touch the store.
- Listen address: `src/main.rs:8-9`; the image's values, `Dockerfile` (`CATALOG_BIND=0.0.0.0:8091`, `CATALOG_STORE_ROOT=/data/catalog`).
- Whole answers: `handlers.rs:271-315`, `:580-633` and `:712-764`; 404 for objects and types, `:176-188` and `:471-486`. The reply of `relations-to`, `:737-764`. Health, `types`, one object and `constraints` have no `count`.
- Credential uses: a playbook's alias becomes an attribute, `crates/catalog-extract/src/lib.rs:187-189` and `:407-460` (top-level steps with a mapping-form `tool:`); a subscription's becomes an edge, `:275-289`. A playbook's templated alias is skipped, `:436-441`. A tool-list item with a nested label gives no edge, `:300-367`. Without `extract`, only the entity is appended, `handlers.rs:237-260`. Registering again only adds facts and edges, `crates/catalog-store/src/store.rs:597-633`.
- Translations: unsetting the neutral value writes a reverse tombstone, `crates/catalog-store/src/store.rs:387-403`; unsetting one language writes none, `:780-796`; the reverse lookup folds by path, `:815-840`; the neutral read, `:691-718`; the `languages` field, `handlers.rs:568-599`.
- Archive leaves facts in place: `archive`, `crates/catalog-store/src/store.rs:240-252`, writes only to the entity log.
- `relations-to` and versioned edges: the forward identity includes the target's version, `datasets.rs:437-457`; the reverse row does not, `store.rs:484-503`, and it is folded by caller and kind, `:518-541`; retraction writes it unconditionally, `:479-480`.
- Registration: `handlers.rs:194-260`; a parse failure is treated as "nothing found", `store.rs:607-611`; the kind comes from the document, `crates/catalog-extract/src/lib.rs:132-151`. Attribute values: `handlers.rs:531-559`. Published constraints: `handlers.rs:869-901`.
- Removal: `handlers.rs:341-393`, `:403-462`; the type listing after an archive, `store.rs:268-307`. `versions` and `latest`: `store.rs:641-686`. The catalog's API test for archive and restore, `crates/catalog-api/tests/removal_and_enumeration.rs:105-163`, checks the listing and not `versions`.
- Status mapping: `handlers.rs:29-44`; ingest errors, `:828-829`. Framework rejections: handlers take `Json` and `Query` as arguments, so parsing comes before the token check, for example `:221-226`; `Cargo.lock` has axum 0.8.9. The message prefixes come from `EhdbError` in ehdb v0.4.5, `crates/ehdb-core/src/lib.rs:27-37`.
- Maintenance: `tick`, `store.rs:869-952`; `src/main.rs` starts no timer.
- Where the catalog's docs and its tree disagree (at `473b2d5`; the page follows the code):
  - The README's route list omits both `DELETE` routes for objects and attributes, `DELETE /api/catalog/relations`, `/restore`, `/ingest` and `/constraints`. The router registers all of them.
  - The README says every read returns its set with a count. Not every read has one, as above.
  - The README describes `objects/{path}` as "latest + every version". `versions` leaves out archived and restored versions.
  - The comment on the archive handler gives the undo route as `/api/catalog/objects/{path}/restore`. The router has `/api/catalog/restore`. The comment is still there at v1.2.0.
  - The crate comment says `by-attribute` is an exception to open reads (`lib.rs:26-29`). The handler, `handlers.rs:621-633`, takes no headers.
- v1.1.0 (`0d68521`) and v1.2.0 (`77889e8`): the `versions` note is in `docs/wiki/Ingest-and-API.md:47` at v1.2.0; the open lookup is pinned by `gap_by_attribute_unauthenticated_answers_uses_credential_queries` in `crates/catalog-api/tests/gap_characterization.rs`. Planned changes: `design/unified-catalog.md` at v1.2.0, §2.1 (the actor field), §4.2, §6 and the roadmap table (PRs 6, 9, 11 and 21 there).

## Check your understanding

{{#quiz ../quizzes/ch16-04.toml}}
