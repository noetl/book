# Instance Identity and the Peer Registry

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. This section will cover the instance key (ML-DSA-87,
> FIPS 204 context `noetl-instance/v1`), the id `ni-` + hex of the first
> 16 bytes of SHA-256 of the public key, the signed envelope and the
> admission order (signature, freshness, audience, purpose, replay,
> trust), and the registry routes `/api/instances/register`,
> `/api/instances/discover` and `GET /api/runtime/instances`. All of it
> is in `noetl/server` `src/instances/` since **v3.156.0**. On prod the
> registry is on (`NOETL_INSTANCE_REGISTRY=true`) and admits nobody:
> trust defaults to an allowlist and `NOETL_INSTANCE_TRUSTED_IDS` is not
> set in the as-built manifest. Facts stay on server v3.165.5 and the
> `noetl/ops` as-built record; see the chapter
> [opener](ch17-00-cross-instance.md).
