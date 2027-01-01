# Appendix G: Glossary

<span class="status status-real">REAL</span>

Each term links to the section that defines it. The glossary grows with
the book: every chapter that introduces a term adds it here in the same
pull request ([#50](https://github.com/noetl/book/issues/50)). Chapters
not written yet have not added their terms.

| Term | Meaning | Defined in |
|---|---|---|
| active part | The EHDB file being appended to; its records are the unsealed tail until it seals | [13.2](ch13-02-append-log.md) |
| agent card | The JSON description of a playbook exposed as an agent (`metadata.expose.agent`), served at `/api/agents/cards/{path}`; A2A's fields, not A2A conformance | [18.4](ch18-04-playbook-as-agent.md) |
| arc | One outgoing transition in `next`, optionally guarded by `when` | [6.1](ch06-01-next-and-routers.md) |
| await park | An awaiting `kind: playbook` step giving up its worker slot; the server resumes it with the child's result (`NOETL_PLAYBOOK_AWAIT_PARK`, off by default, on in prod) | [22.3](ch22-03-ranked-fixes.md) |
| back-edge | An arc to a step that has already run; forms a loop bounded only by its `when` | [6.4](ch06-04-back-edges.md) |
| bloom filter | A per-part summary that can say a key is definitely absent (no false negatives) or maybe present | [13.3](ch13-03-bloom-and-floor.md) |
| blueprint | What a playbook is: control flow and policy, with no resident state between invocations | [3.3](ch03-03-blueprints-and-workers.md) |
| business catalog | Domain data read by a playbook step from an external store. The `noetl/catalog` repository says it does not hold that data | [16.1](ch16-01-two-catalogs.md) |
| business data | Domain data in your own stores, touched only by playbook steps | [3.4](ch03-04-two-catalogs.md) |
| callback origin | A `scheme://host[:port]` an agent task's `callback_url` may target; unlisted (or none set) means the callback is refused and the caller polls | [18.4](ch18-04-playbook-as-agent.md) |
| caller pin | The row in `noetl.execution_remote_pin` on A that records what a remote reference first resolved to in a root's tree, so every later call in that tree gets the same digest, in both modes | [17.3](ch17-03-pins-across-instances.md) |
| catalog dataset | One of `c1`–`c4`, the four EHDB logs `noetl/catalog` appends to, beside ehdb's `d7_catalog` | [16.3](ch16-03-datasets.md) |
| catalog entity | One object in the internal catalog at one version, named by `(resource_type, path, version)` | [16.2](ch16-02-model.md) |
| catalog relation | A directed edge between two objects in the internal catalog, with a kind (such as `invokes`) and a provenance: `Declared`, `Extracted` or `Observed` | [16.2](ch16-02-model.md) |
| catalog repository | `noetl/catalog` at git `473b2d5`: internal-object model and API over EHDB, workspace 0.1.0, pinned to ehdb v0.4.5, no release tag at that commit (the repository later tagged v1.0.0 through v1.7.0) | [16](ch16-00-distributed-catalog.md) |
| chain store | Each execution's events linked by `prev_event_id`, read by following links | [13.7](ch13-07-chain-store.md) |
| change-log compaction | Folding shipped, sealed ehgraph parts into a snapshot after a backup. Off by default. A compacted manifest is on-disk format 2 | [15.6](ch15-06-operations.md) |
| child execution | The separate execution a `kind: playbook` step starts, linked by `parent_execution_id` | [7.1](ch07-01-child-executions.md) |
| claim | A worker taking a command: the bus hands it out, and the server's claim endpoint (`command.claimed`) makes it exclusive | [10.3](ch10-03-bus-and-pools.md) |
| `cmdbus-writer` | The worker binary in host mode, run as a StatefulSet: it hosts the EHDB command bus (and usually the event bus) | [10.3](ch10-03-bus-and-pools.md) |
| command bus | The durable log of commands per pool and shard, with a claim coordinator; EHDB, not NATS | [10.3](ch10-03-bus-and-pools.md) |
| context | A named CLI configuration (`noetl context`) that can pin a runtime and server | [Ch. 8](ch08-00-local-runtime.md) |
| CSR index (`graph.csr`) | ehgraph's compressed sparse row adjacency index: the neighbours of each node sit together in one array. A format-3 snapshot stores the finished index as the immutable file `graph.csr`, which a reader maps read-only | [15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3) |
| drive pass | One run of the orchestrator: playbook + folded state in, next commands out; by default a `__orchestrate__` command on the system pool | [10.2](ch10-02-server.md) |
| durable inbox | The instance task board written through to `noetl.instance_tasks` so it survives a restart (`NOETL_INSTANCE_STORE=postgres`, off by default; server v4.5.0) | [17.1](ch17-01-instance-registry.md) |
| EHDB | NoETL's append-only storage engine; the command and event buses and the server's event-log tier | [Ch. 13](ch13-00-ehdb.md) |
| ehgraph | The ecosystem's labeled-property graph database for topology. One primary per domain. It stores nothing in EHDB | [Ch. 15](ch15-00-ehgraph.md) |
| enrollment token | A one-time (or few-use) token an operator mints so a new instance can make its key trusted without editing the allowlist (`NOETL_INSTANCE_TRUST=enroll`, off by default; server v4.7.0) | [17.1](ch17-01-instance-registry.md) |
| epoch fence | Refuses durable writes from a writer whose election epoch is stale (`off`, `shadow`, `enforce`) | [13.5](ch13-05-election-and-fencing.md) |
| event buffer | A local run's recorded events, `$NOETL_LOCAL_DIR/<id>/events.feather`; shipped with `noetl push` | [8.4](ch08-04-event-buffer.md) |
| event log | An execution's append-only record of everything that happened; state is folded from it | [3.2](ch03-02-event-sourcing.md) |
| exclusive / inclusive | Routing modes: first matching arc vs every matching arc (default exclusive) | [6.1](ch06-01-next-and-routers.md) |
| `expect` | An ehgraph conditional commit: the write applies only while the named element versions, and the graph version if given, still hold | [15.4](ch15-04-transactions.md) |
| execution pin | The promise that everything one run calls stays as it was when the run started. The NoETL server's work ([17.3](ch17-03-pins-across-instances.md)), not the `noetl/catalog` repository's; a version named on a catalog relation is not one | [16.7](ch16-07-not-in-these-sources.md) |
| exposed playbook | A playbook that opts in with `metadata.expose.mcp` or `expose.agent` and a hand-written input schema; nothing is exposed by default | [18.3](ch18-03-playbook-as-mcp.md) |
| extraction (catalog) | Reading one document for the edges and attributes it declares. Runs as part of registration: always during ingest, and through the API only when the request sets `extract` to true. Never decides whether the document is accepted | [16.5](ch16-05-ingest.md) |
| format-3 snapshot | An ehgraph snapshot folder (`STORE_FORMAT` 3) that adds `graph.csr` to `meta.json`, `nodes.arrow` and `edges.arrow`, so a reader maps the index read-only instead of rebuilding the graph from Arrow. Merged in standalone ehgraph; not in the `f200516` build the server embeds | [15.2](ch15-02-model.md#read-only-mmap-csr-snapshots-store_format-3) |
| gated kind | A kind refused unless a server flag turns it on (`agent`, `mcp`) | [5.1](ch05-01-tool-kinds.md) |
| gateway | The client-facing gatekeeper: authenticates, authorizes, proxies to the server and streams results back | [10.1](ch10-01-gateway.md) |
| graph version | The monotonic per-namespace head of an ehgraph change log. One committing batch is one version | [15.2](ch15-02-model.md) |
| hand-off | One dispatch-and-claim round trip between steps; the default path pays two per step (the drive, then the next command) | [22.1](ch22-01-where-time-goes.md) |
| held wait | A long poll held open until the awaited execution finishes or a time limit passes. For a delegated call, the flag-gated wait in which A sends one signed request that B holds until the run is terminal or 10 s pass, instead of A polling every 2 s; still a request A starts, not B pushing completion | [17.2](ch17-02-import-vs-delegate.md) |
| hop | One `kind: playbook` call; costs a whole child execution | [Ch. 7](ch07-02-what-a-hop-costs.md) |
| hosted agent loop | The worker driving a `kind: agent` loop itself so playbook-bound tools run as child executions; behind `NOETL_WORKER_AGENT_PLAYBOOK_TOOLS`, off by default | [18.2](ch18-02-kind-agent.md) |
| house parse | The server's shared reading of a default-off operational `NOETL_*` flag: `1/true/yes/on` true, `0/false/no/off` false, trimmed and case-insensitive (`OffFlag`, server v4.9.0). Gates keep their own parse | [10.2](ch10-02-server.md#how-a-default-off-flag-is-read-v490) |
| ingest (catalog) | Walking a directory or a git ref and registering each YAML document that has a `kind` and a `metadata.path`, with extraction | [16.5](ch16-05-ingest.md) |
| internal catalog | NoETL's own objects (playbooks, …) behind `/api/catalog/*` | [3.4](ch03-04-two-catalogs.md) |
| keychain alias | The name a playbook uses for a credential; resolved by the worker at run time | [4.4](ch04-04-keychain.md) |
| label | A sub-task's name in a tool list; later items read its result as `{{ <label>.field }}` | [5.2](ch05-02-ordered-tool-list.md) |
| labeled property graph | ehgraph's model: nodes and directed edges, each with one type and a property map, plus the history of changes | [15.2](ch15-02-model.md) |
| local runtime | The CLI's in-process interpreter (`noetl run -r local`); a separate implementation from the server | [Ch. 8](ch08-00-local-runtime.md) |
| manifest | The versioned list of an EHDB store's sealed parts and its retention point | [13.2](ch13-02-append-log.md) |
| MCP | Model Context Protocol: JSON-RPC 2.0 over HTTP for listing and calling tools. NoETL calls it (`kind: mcp`) and serves it (`/api/mcp`, `noetl serve`) | [Ch. 18](ch18-00-mcp-and-agents.md) |
| node label | In ehgraph, a node's single type. A different term from a playbook tool-list label | [15.2](ch15-02-model.md) |
| orchestration pass | The server's evaluation of arcs, triggered by a completion event | [Ch. 6](ch06-00-control-flow.md) |
| orchestration per step | A step's wall time minus its tool time: the overhead figure the latency work measures | [22.1](ch22-01-where-time-goes.md) |
| orchestrator | `orchestrate-core`'s engine: playbook + events in, next commands out; runs as WASM on a worker by default | [3.1](ch03-01-declarative-orchestration.md) |
| owner pin | The row in `noetl.catalog_remote_origin` on B that gives every delegated run from one calling root on A one watermark on B, taken at A's first delegated call from that root | [17.3](ch17-03-pins-across-instances.md) |
| playbook | A YAML document (`kind: Playbook`, `apiVersion: noetl.io/v2`) describing a workflow of steps | [Ch. 4](ch04-00-anatomy-of-a-playbook.md) |
| policy rules | `spec.policy.rules` on a tool-list sub-task: continue, retry, jump, break, fail | [6.5](ch06-05-errors-timeouts-retries.md) |
| pool | A set of workers claiming one subject family, `commands.<pool>.>`; chosen per execution (`shared`, `system`, `subscription`) | [10.3](ch10-03-bus-and-pools.md) |
| prune floor | The lowest sequence retention must keep, set by the oldest execution not safe to prune | [13.3](ch13-03-bloom-and-floor.md) |
| push delivery | The control plane POSTing a new task to a `reach: push` instance's endpoint; the pull inbox stays the fallback (`NOETL_INSTANCE_PUSH`, off by default; server v4.8.0) | [17.1](ch17-01-instance-registry.md) |
| read model | A picture projected from a record kept elsewhere. The designs call ehgraph never authoritative | [15.7](ch15-07-where-next.md) |
| read replica | An ehgraph follower that would tail the change log and serve reads. Stage 1, and refused at open today | [15.7](ch15-07-where-next.md) |
| remote reference | A `kind: playbook` path that names a playbook another NoETL instance holds, written `noetl://<instance>/<path>` or `peer/<instance>/<path>` | [17.0](ch17-00-cross-instance.md) |
| resolver (reference) | Code that takes an address such as `noetl://` or `gs://`, works out where the content is and fetches it. `noetl/catalog` has none | [16.7](ch16-07-not-in-these-sources.md) |
| resource model | `noetl.ai/dsl/resource-model.json`: NoETL's labelled, dated figures for time, slots, limits and fuel | [Ch. 21](ch21-00-resource-model.md) |
| resource-model label | MEASURED, DEPLOYED, DEFAULT, GUIDANCE, TARGET or NOT_YET_MEASURED: what kind of number a figure is | [21.1](ch21-01-labels.md) |
| resource type | What kind of object a catalog entity is (`playbook`, `credential`, …), declared as a row rather than a schema. Not a tool kind, which is what a step runs | [16.2](ch16-02-model.md) |
| result store | Where a step result above 100 KiB is spilled; the event then carries a reference | [5.3](ch05-03-results-and-references.md) |
| reverse index | A second row kind inside a catalog dataset, keyed by a U+0001 sentinel, so a reverse query adds no dataset | [16.3](ch16-03-datasets.md) |
| seal | Closing the active part into an immutable part (8 MiB, 1024 records, or an optional age) | [13.2](ch13-02-append-log.md) |
| serve allowlist | The comma-separated path globs in `NOETL_CATALOG_REMOTE_SERVE_ALLOW`: an owner runs a delegated playbook for a peer only when the serve flag is on and a glob matches the path. Empty means nothing is served | [17.4](ch17-04-flags-and-allowlist.md) |
| session graph | An ehgraph scope loaded once into memory and pinned at a graph version until refresh, close, or expiry | [15.2](ch15-02-model.md) |
| `set:` | Server-side step mutations, persisted as a `ctx.updated` event | [4.2](ch04-02-workload-and-templating.md) |
| slot | A worker's unit of concurrency; a command holds one from claim until its tool returns | [Ch. 5](ch05-00-tools.md) |
| snapshot puller | The planned part of ehgraph's multi-tenant design that pulls immutable tenant snapshot folders from object storage and checks their SHA-256 digests. Not merged (ehgraph PR #49, open on 2026-12-21) | [15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload) |
| soft deactivation | What ehgraph `DELETE` and `graph.deactivate` do: the element stays, inactive, with its history and versions | [15.2](ch15-02-model.md) |
| spool | Store-and-forward buffer (local_disk in the daemon) that keeps messages while the downstream is down | [9.2](ch09-02-spool-and-trail.md) |
| `start` | The step every server execution begins with; the validator requires it | [4.3](ch04-03-steps.md) |
| step | One named entry of `workflow`: runs one tool, then routes with `next` | [4.3](ch04-03-steps.md) |
| step run | One execution of a step; a step re-run by a back-edge counts once per run when estimating | [21.5](ch21-05-estimating.md) |
| `step.skipped` | The event recorded for a target not taken, or a step whose guard was false | [6.2](ch06-02-when-guards.md) |
| subscription | A `kind: Subscription` document: a message source plus the playbook to run per message | [9.1](ch09-01-subscriptions.md) |
| substrate | EHDB's name for the storage that holds the second, durable copy of each sealed part. For `noetl/catalog` it is a directory on the same volume as the log | [16.6](ch16-06-ehdb-pin.md) |
| `task_sequence` | The single command a `tool:` list becomes; runs its sub-tasks in order on one worker | [5.2](ch05-02-ordered-tool-list.md) |
| template | A `{{ … }}` expression in a string; minijinja on the server and (from CLI v9.27.0) locally; token substitution on CLI v9.26.x and earlier | [4.2](ch04-02-workload-and-templating.md) |
| tick (catalog) | One pass of the catalog store's upkeep: seal parts past the age limit, merge small parts, delete files the manifest does not list. Runs only when asked; nothing calls it on a timer | [16.6](ch16-06-ehdb-pin.md) |
| tool / kind | What a step runs; `kind` names the tool (`http`, `python`, …) | [Ch. 5](ch05-00-tools.md) |
| tool source | Where a `kind: agent` model's tools come from: `mcp_servers:`, `agents:`, or `tools:` bound to playbooks | [18.2](ch18-02-kind-agent.md) |
| unsealed tail | Records in the active part, on the local disk only until it seals | [13.6](ch13-06-durability.md) |
| warm-pool router | The planned router in ehgraph's multi-tenant design that sends each tenant's sessions to a container in a warm pool of stateless readers, using a tenant-scoped claim token. Not merged (ehgraph PR #50, open on 2026-12-21) | [15.7](ch15-07-where-next.md#multi-tenant-cloud-setup-mixed-tenant-sizes-warm-pool-atomic-reload) |
| workbook | Named, reusable tool definitions a step references with `kind: workbook` | [4.5](ch04-05-workbook.md) |
| worker-local drive | The worker that completes a step runs the drive pass itself and claims the next same-pool command; off by default, on in prod since 2026-11-15 | [22.1](ch22-01-where-time-goes.md) |
| workload | A playbook's inputs, read as `{{ workload.<key> }}`, overridable per run | [4.2](ch04-02-workload-and-templating.md) |

## Check your understanding

{{#quiz ../quizzes/appendix-g.toml}}
