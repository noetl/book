# What Is Still TARGET

<span class="status status-target">TARGET</span> <span class="status status-stub">STUB</span>

> Not yet written. This section will list what cross-instance execution
> does not do, each checked against `noetl/server` v3.165.5:
> B pushing completion to A (a held long-poll, not a push, exists behind
> `NOETL_CATALOG_REMOTE_PUSH` since server v3.163.0 and is PARTIAL, not
> set on prod); cancelling A's parent does not cancel B's run; B's pin
> uses B's watermark at the first delegated call, with no clock
> alignment across instances; no ehgraph edge from A's call to B's
> execution; `remote: delegate` is not batchable (422) and takes no
> `dedup`; a delegated await never parks its worker slot; no idempotent
> delegation (B does not dedupe by origin call id, so a retried call can
> run twice, 17.2).
>
> Server v4.8.0's push delivery does not close the first gap. It pushes
> a *new task* from the instance task board to a `reach: push`
> instance ([17.1](ch17-01-instance-registry.md#push-delivery-v480-server569));
> it does not push a delegated execution's completion from B to A.
> Checked at server v4.9.0.
