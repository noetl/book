# What the EHDB Pin Requires

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> **Not yet written.** This section will explain what running the
> catalog asks of the EHDB underneath it. The catalog's own documents
> state the requirements: a
> seal-age setting together with a timer, a flush policy suited to
> rare writes, manifest retention left at its default, a single
> writer, and the same ehdb version for every process that shares a
> store directory. The catalog builds against an older ehdb (v0.4.5)
> than the v0.15.1 that [Chapter 13](ch13-00-ehdb.md) describes; the
> pin gap is in [16.3](ch16-03-datasets.md). No requirement will be
> called REAL until it has been checked against ehdb v0.4.5.

## Sources

- Requirements as stated in the catalog's `docs/wiki` staging pages and `design/catalog-model.md` §6 at git `473b2d5`. The shared store directory is ehdb's `local_root`.
