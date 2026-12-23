# Ingest and a New Type

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> **Not yet written.** This section will explain how the catalog
> learns about objects without anyone declaring each one by hand:
> ingest walks a directory or a git ref, reads each document, and
> extracts the references it makes according to the document's kind.
> An unknown kind is not an error; it yields an empty reference list.
> The section will also show what it takes to add a new type: a
> `ResourceType` row, not a new dataset
> ([16.3](ch16-03-datasets.md)).

## Sources

- To be written from the `catalog-extract` and `catalog-ingest` crates at git `473b2d5`.
