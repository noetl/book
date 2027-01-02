# What the EHDB Pin Requires

<span class="status status-partial">PARTIAL</span>

The catalog keeps its records in EHDB, but there is no EHDB server to
run. EHDB is a library inside the catalog's own process, and it leaves
its upkeep to the program that links it. Somebody has to choose when
records are forced to disk, call the function that tidies the files, and
make sure only one process writes.

The **pin** is the exact ehdb release the catalog builds against. At
`473b2d5` that is **v0.4.5**. It matters for two reasons: it decides
what the catalog must do for itself, and it is older than the v0.15.1
that [Chapter 13](ch13-00-ehdb.md) describes, so some of what you read
there is not true of this store.

## Five requirements

The catalog's design lists what EHDB asks of it. This is how the code
answers:

| Requirement | At `473b2d5` |
|---|---|
| Limit how long a record waits in an open file, **and** call the function that enforces the limit | Limit set to 5 s (DEFAULT). **Nothing calls the function on a timer** |
| Force each write to disk before reporting success | Met: `FlushPolicy::EveryAppend` |
| Never keep an unlimited number of old manifests | Met: EHDB's own limit of 32 (DEFAULT) is left alone |
| Use one ehdb release for every process that shares a store directory | Left to the operator, and only partly checked |
| Have one writer | One shard (DEFAULT) and a lock inside the server. Nothing stops a second process |

The first row is where most of the trouble is, so it comes first.

## Where a record lives

A new record goes through three places:

```text
  append ──► active part ──seal──► sealed part ──copy──► substrate
             (open file,           (closed file,         (second copy,
              synced each time)     never changes)        listed in the
                                                          manifest)
```

The record is readable and on disk from the first step. **Sealing**
closes the active part. A background thread then copies the sealed part
to the *substrate*, EHDB's name for the durable copy, and records it in
the durable manifest ([13.2](ch13-02-append-log.md)).

After each append, EHDB asks whether the part should be sealed. Any one
of three things is enough: 1,024 records, 8 MiB (both DEFAULT), or a
first record older than the age limit, which the catalog sets to 5 s.

So an ordinary write can seal. Register one playbook, wait longer than
5 s, register another, and the second write seals the part, with its own
first record inside.

What an append cannot do is help a log that gets no more of them. A
catalog may go for days without a new record. Its last few records stay
in the active part for as long, past the limit, because nothing looks.
EHDB's documentation says so, and tells the caller to run
`seal_aged_parts` on a timer.

## Nothing drives the tick

The catalog wraps this upkeep in one function, `CatalogStore::tick`. For
each of the four datasets it seals what is old enough, merges small
parts, and deletes files the manifest no longer needs.

The comment above it says it must be called on a timer. **No timer
exists.** The server starts, opens the store and serves requests. The
only thing working in the background is EHDB's copy thread, and that
does not call `tick`. A tick happens only when somebody asks:

| Who asks | What happens |
|---|---|
| `POST /api/catalog/tick`, with the write token | One tick in the running server |
| `catalog tick` | One tick (DEFAULT) in a separate process that opens the store itself |
| `catalog tick --every 10 --max-ticks 6` | A limited series. `--every` is refused without `--max-ticks` |
| `catalog ingest --tick` | One tick after the run |

For a running server, use the HTTP route. The command would be a second
writer. It is also a poor sealer on its own: EHDB restarts the age clock
when it opens a store, so a single `catalog tick` finds nothing old
enough.

The design's acceptance list asks for a timer, with a test that shows it
fires (AC7). The catalog's audit counts AC7 as covered, and cites three
tests:

- One calls `tick` straight after a write and expects **0** sealed parts.
- One calls `tick` in a loop until small parts have merged.
- One waits 6 s, calls `tick`, and checks that the files a merge replaced
  are gone.

Each test makes the call itself. Together they show that `tick` works
when called. None shows that anything calls it.

Monitoring will not reveal the gap either. `catalog_tick_total` counts,
in the process that serves it, the work done: parts sealed, merges
performed, and files or stored copies deleted. It does not count ticks.
A tick with nothing to do leaves it unchanged, which looks the same as
no tick at all.

## What sealing protects

The design warns that an unsealed playbook could be "lost on pod
replacement". The code is kinder than that in one way and harsher in
another.

- **An unsealed record is not only in memory.** Each append is synced to
  the active file. On the next start EHDB reads that file back, with the
  exception described below.
- **A sealed record is not somewhere safer.** The catalog puts the
  substrate in a directory beside the log, under the same root. If you
  lose the volume, you lose both copies.

So what protects the catalog from a replaced pod is a persistent volume,
not a tick. The `Dockerfile` says the same: without a volume mounted at
`/data/catalog`, the catalog starts empty after a restart.

## Restarting at v0.4.5

Active files are numbered: `part-000000.active`, then `part-000001`, and
so on, one step for each seal. At v0.4.5, a process that starts always
opens number **0**.

If the log never sealed while the last process ran, number 0 is the
right file, and everything that process wrote comes back. If it did
seal, the newest records are in a file with a higher number, and the new
process does not look there. Records that an earlier process left in
such a file stay hidden too.

It takes very little to get there. Registering a playbook appends two
rows to the entity log: the playbook itself, then a row that puts it in
the listing for its type ([16.3](ch16-03-datasets.md)). Suppose you
register A, and then B more than 5 s later:

1. B's own row is appended. The part is now too old, so it seals, with
   B's row inside.
2. B's listing row goes into the next active file, number 1.
3. The sealed part is copied. Later the process restarts, and opens
   number 0.

You can still find B by its path, but it is missing from the list of
playbooks. Nobody called `tick`, and nobody wrote 1,024 records.

```admonish warning title="After a seal, a restart can hide the newest records"
At ehdb v0.4.5, records written after a log's last seal are not read back when the process restarts. They were reported as saved, and they are still on disk, but the catalog does not show them. If the new process later seals, it can open the old file and bring those records back, with sequence numbers that newer records may already be using.

A sealed part that was not yet copied when the process stopped is exposed too. It is not in the durable manifest, so the next tick treats it as waste and deletes it. Copying starts right after the seal, so this window is normally short.

This comes from reading the code. The book did not run it. A later ehdb release describes the first problem in its own comments and handles it.
```

Leaving the tick out is no way around this, because ordinary writes seal
too. Any ingest that causes a seal is exposed. Examples are a run that
writes to one log for longer than 5 s, a run that writes more than 1,024
records or 8 MiB to it, and, through a running server, a short run that
starts while the active part already holds a record older than 5 s.
Whatever follows the last seal is in a file that the next process will
not open.

A tick after the last write helps, because it moves those records into a
sealed part. So, before a planned stop at this pin (GUIDANCE, derived
from the code and not tested):

1. Stop all writes.
2. Wait longer than 5 s, then call `POST /api/catalog/tick`.
3. Allow time for the copy, then stop the process. No route reports that
   copying has finished. `parts` in the health answer counts sealed
   parts, copied or not.
4. Keep a copy of the whole store directory before you start the new
   process.
5. After the restart, and before the next tick, compare the catalog with
   what you expect. If records are missing but reads still work, ingest
   again from source. If a read returns an error, do not tick and do not
   ingest into this store: the manifest can list a copy that is gone, and
   a new ingest only appends. Keep the directory, because the sealed local
   file may still be there until a later tick deletes it, and ingest into
   a new, empty store directory. That brings back only what the source
   holds, not facts, edges or archives written through the API.

Steps 4 and 5 are there because the tick has a hazard of its own.

```admonish warning title="A tick can delete a copy that was just made"
One tick seals parts and then cleans up, while the background thread is copying what was sealed. The thread writes the copy first and records it in the manifest afterwards. If cleanup runs between those two moments, it sees a copy that the manifest does not list, and deletes it. The manifest then lists a copy that is gone.

Nothing looks wrong until a restart, because the running process reads its own local file. The new process reads the listed copy, so reads that need that part fail. A later tick can then delete the local file as well. Waiting after the tick does not prevent this: the deletion happens during the tick.

This also comes from reading the code. It was not reproduced, and how often it happens is NOT_YET_MEASURED.
```

The catalog's reopen test covers neither problem. It ticks immediately
after writing, when nothing is old enough to seal, so it never reopens a
log that has sealed.

## The other four requirements

**Sync every write.** EHDB can sync each append, sync in groups, or
leave it to the caller. Catalog writes are rare and each one matters, so
the store asks for a sync every time. That is also EHDB's default.

**Keep a limited number of manifests.** Each change to the list of parts
writes a new manifest. EHDB keeps the newest 32 (DEFAULT). A setting of
`0` turns the cleanup off. Before EHDB had this cleanup, keeping every
snapshot once left **6,770** of them, taking
**19.4 GB** beside **71.8 MB** of data, and stopped every append
(MEASURED by `noetl/ehdb` on a production store; date and number of runs
not stated). The catalog leaves the limit alone. Its wiki reads as if
`0` were the default; it is not, at this pin.

**Share a directory only between equal releases.** EHDB writes a
`FORMAT_VERSION` file into each log's substrate and refuses to open a
log whose number differs. The design says this blocks two ehdb releases
from using one directory. It blocks less than that. The number names the
*file layout*, and it is `1` in both v0.4.5 and v0.15.1, so the check
lets either one open the other's files. Keeping releases equal is up to
you.

**Have one writer.** The server puts the store behind a lock, so its own
requests take turns. Between processes there is nothing: EHDB at this
pin takes no file lock and expects its caller to be the owner. A
`catalog` command that opens a store opens it as a writer, even to read:
`list` and `show` do. (`catalog metrics` without `--store` opens none.)
Do not point one at a live server's directory.

## What the pin gap means

Chapter 13 describes v0.15.1. For the catalog at `473b2d5`, read it with
these differences in mind:

| | v0.4.5, used at `473b2d5` | v0.15.1, used at v1.1.0 and v1.2.0 |
|---|---|---|
| Active file opened at start | Always number 0 | Of the files that start after every sealed part, the one with the newest record. If there is none, a fresh file |
| Older active files left behind | Not looked for | Sealed and added, if their sequence numbers overlap nothing; otherwise left in place |
| Sealed parts missing from the manifest | Deleted by the next tick | Added at start. Cleanup deletes one only if its records are covered elsewhere |
| Copying the unsealed tail to another place | Not available | Available, off by default. The catalog does not turn it on |
| Newer bloom-filter format | Cannot be read | Can be read; written only if `EHDB_BLOOM_SCHEME=2` |

Much is the same in both: the seal limits, the limit of 32 manifests,
the merge rules, the format number, and an age limit that is off unless
set and needs a caller when the log is idle. The order of work behind the
tick hazard above is also the same in v0.15.1, so the newer pin does not
remove it.

The last row of the table shows why the format number is not enough. A
v0.15.1 process set to write the newer filters produces a manifest that
v0.4.5 cannot read, under the same number `1`. An upgrade is one-way
once that setting is used.

## What later releases change

Catalog v1.1.0 and v1.2.0 pin ehdb v0.15.1. That brings the better
restart behaviour in the table without a change to the catalog's own
store settings. A comment in `Cargo.toml` says stores written under
v0.4.5 reopen unchanged, and names the catalog's reopen tests as
evidence. Those tests write and reopen with the *same* release, so they
do not show it. The equal format number and manifest code make it
likely. Back up the directory before you upgrade (GUIDANCE).

**The timer is still missing.** The server's `main.rs` is the same file
at v1.2.0. A server on either release needs something outside it to call
the tick route.

One question has been settled on paper. The first design leaned towards
sharing a store directory with the NoETL server. The later design, at
v1.2.0, keeps the catalog as a separate service that the NoETL server
calls over HTTP (ADR-3, accepted 2026-12-11). The server is not meant to
open these files.

## Sources

- Catalog code: [`noetl/catalog`](https://github.com/noetl/catalog) at git `473b2d5`. EHDB code: `noetl/ehdb` at v0.4.5 (`688924f`) and v0.15.1, crate `ehdb-l0`. Everything here was read from code and documents. No catalog or ehdb test was run for this page.
- Requirements: `design/catalog-model.md` §6.1–§6.5 and the operational table in `docs/wiki/Home.md:426-434`. AC7: `design/catalog-model.md:781`.
- Store settings: `crates/catalog-store/src/store.rs:27` (5 s), `:31-87` (one shard, `EveryAppend`, manifest limit left alone), `:151-167` (substrate beside the log). `tick`: `:921-952`. The server's lock: `crates/catalog-api/src/lib.rs:12-19`.
- No timer: `crates/catalog-api/src/main.rs`, the whole file. Callers of `tick`: `crates/catalog-api/src/handlers.rs:910-921`; `crates/catalog-ingest/src/main.rs:145-151` and `:155-183`; tests. Commands open a writer through `open_store`, `main.rs:67-74`; `metrics` only with `--store`, `:271-283`. A registration's two rows: `crates/catalog-store/src/store.rs:171-189`. Metric: `crates/catalog-store/src/metrics.rs:135-142`. Volume: `Dockerfile`.
- Tests: the audit, `crates/catalog-store/tests/spec_acceptance_traceability.rs:97-114`; the three it cites for AC7, `tests/acceptance.rs:233-257`, `tests/merge_lifecycle.rs:38-59` and `tests/orphan_reclaim.rs:78-100`; reopening, `tests/reopen_durability.rs` (the same file at v1.1.0 and v1.2.0).
- ehdb v0.4.5, `crates/ehdb-l0/src`: limits and defaults, `engine.rs:53-96` and `:144-148`; the single-owner rule, `:308-312`; format check before the manifest is read, `:392-402`; open and recovery, `:485-517`; the seal check after each append, `:810-820`, with `part.rs:391-409` and the test `a_later_append_also_notices_the_age` in `tests/age_seal.rs:121`; background copy, `:623-691` (the copy is written at `:650` and recorded at `:663-672`); `seal_aged_parts`, `:1041-1080`; cleanup, `:1197-1253`; reads that prefer the local file, `:1316-1321` and `:1434-1440`; manifest pruning, `:1802-1862`. The durable manifest drops local paths: `catalog.rs:318-333`. Active files: `part.rs:122-193` (numbering starts at 0) and `:203-261` (reading back; the age clock restarts). Format number: `format_version.rs:33-78`.
- Manifest figures (6,770, 19.4 GB, 71.8 MB): the comment at ehdb v0.4.5 `engine.rs:56-68`, repeated in the catalog's design and wiki. Not re-measured.
- ehdb v0.15.1: choosing the live file, with the comment that describes the earlier problem, `part.rs:189-196` and `:748-820`; older active files, `engine.rs:603-646`; sealed parts missing from the manifest, `:723`; background copy, `:955-985`; cleanup, `:1970-2038`, where a part still being copied already counts as covered (`:2642-2693`); tail copying, `:110-128`; bloom formats, `bloom.rs:40-58`. `format_version.rs`, `catalog.rs` and `merge.rs` are identical to v0.4.5. This page does not say which release between the two first changed the restart behaviour.
- Later catalog releases: `Cargo.toml:32-38` at v1.1.0 (`0d68521`) and v1.2.0 (`77889e8`). ADR-3 is in `design/unified-catalog.md` at v1.2.0; the earlier leaning is `design/catalog-model.md` §13, item 4.
- Where the catalog's documents and the code disagree (the page follows the code):
  - Design §6.1 and a comment in `store.rs` say an unsealed record could be lost on pod replacement. Appends are synced and read back, and the substrate is on the same volume.
  - Design §6.4 and the wiki say `FORMAT_VERSION` blocks two ehdb releases from sharing a directory. It is `1` in both releases.
  - The wiki calls `0` "that default" for the number of manifests kept. The default is 32.
  - The audit test counts AC7 as covered. No timer exists.
  - A comment in `store.rs` says a merge needs about 4,096 records. That is four parts of 1,024 (DEFAULT). Four small parts sealed by age are also enough (`merge.rs:34-105` at ehdb v0.4.5).

## Check your understanding

{{#quiz ../quizzes/ch16-06.toml}}
