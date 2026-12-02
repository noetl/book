# Which Runtimes Can Call Another Instance

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. This section will say which runtime can follow a
> remote reference. The distributed runtime can, with flags off by
> default (server v3.161.0, noetl-tools v4.6.0, worker v6.15.0). The
> local runtime (`noetl run`) and `noetl serve` refuse a
> `noetl://<instance>/…` or `peer/<instance>/…` path **by name** when
> the step runs (`refuse_remote_reference` in `noetl/cli`
> `src/playbook_runner.rs`, cli v6.4.0); before v6.4.0 the same path
> failed as a missing file. They have no instance key, peer registry or
> catalog. Calling another instance from them is TARGET.

The refusal is the one cross-instance behavior that can be exercised
without two running servers. This local example reaches a
`kind: playbook` step whose path names another instance:

```yaml
{{#include ../examples/ch17/remote-reference-refused/playbook.yaml}}
```

With the pinned CLI it fails with the stable reason "names a playbook
on another NoETL instance". It does not try to treat the reference as
a local file.
