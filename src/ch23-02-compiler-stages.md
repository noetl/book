# From Playbook to Module: The Compiler Stages

<span class="status status-partial">PARTIAL</span> <span class="status status-stub">STUB</span>

> Not yet written. Goals, sources and the quiz plan for this section are in
> [`docs/BOOK-PLAN.md`](https://github.com/noetl/book/blob/main/docs/BOOK-PLAN.md).

```admonish partial title="What has shipped so far (CLI v9.17.0–v9.21.0)"
Checked at `noetl/cli` v9.21.0 (`c661fa4`), `src/bundle/` and `src/lib.rs`.
This note records facts for the section; it is not the section.

- `noetl compile flow.yaml` (or `noetl compile playbooks/ --entry
  main.yaml -o app.noetl`) writes a `.noetl` **bundle** (v9.17.0,
  cli#167), and `noetl run app.noetl` runs it from memory (v9.18.0,
  cli#169).
- A bundle is a deterministic, uncompressed tar: `manifest.json` first,
  then `signature.json` if the bundle is signed, then every playbook in the closure as YAML under `src/`, byte for
  byte. **It holds no WebAssembly**: the playbooks are still interpreted
  when the bundle runs. The bundle id is the sha256 of the manifest,
  which pins every `src/` file by sha256 (`signature.json` is not
  pinned, so the id is the same signed or unsigned).
- `noetl compile` refuses a `kind: wasm` step ("a bundle does not carry
  module files"), and the runner refuses one in a hand-built bundle.
- **Signing** (v9.21.0, cli#181). `noetl key new --publisher -o
  release.key` writes an ML-DSA-87 (FIPS 204) publisher key.
  `noetl compile … --sign release.key`, or `noetl bundle sign`, adds
  `signature.json`: a signature over the manifest bytes, with the context
  `noetl-bundle/v1`. The publisher id is `np-` plus the first 16 bytes of
  the public key's sha256, in hex. A signature that is present must
  verify, or the bundle is refused under every policy.
- **Trust policy.** `noetl run`, `noetl serve` and `noetl subscribe`
  take `--trusted-keys FILE` (one publisher id per line) and
  `--require-signed`. With a trusted-keys file, only bundles signed by a
  listed publisher run, and an unsigned bundle is refused, so deleting
  `signature.json` does not get round the list. `--require-signed`
  without trusted keys is an error, and so is a file that lists no
  publisher. With neither, any bundle runs. Both settings can also come
  from the environment: `--trusted-keys` overrides the environment's
  file, while `--require-signed` is added to the environment's setting
  (either one turns it on). Under `run`, `serve` and `subscribe` an
  invalid environment setting (one the flags do not override) is a
  startup error; where no command has
  set the policy, an invalid environment setting refuses every bundle (`src/bundle/sign.rs`,
  `src/lib.rs`).
- **Capabilities** (recording of tool kinds and `http` hosts predates
  v9.21.0; enforcement and `mcp` hosts: v9.21.0). The manifest records every tool kind and
  every literal host of a `kind: http` `url` or a `kind: mcp` `endpoint`
  (`*` for a templated URL). When a playbook runs from a bundle, each
  step's kind, and for `http` and `mcp` its host after rendering, is
  checked against that list. `noetl run` **warns** (each problem once,
  at most 1,024 per process); `noetl serve` and `noetl subscribe`
  **enforce** (`capability denied: …`). `--capabilities off|warn|enforce`,
  `--allow-tool KIND` and `--allow-host HOST` override it. Loose YAML is
  never checked, and the host check is not a network sandbox: redirects
  and the endpoints of other kinds are not checked (`src/bundle/caps.rs`).
- **Bundles built by 9.20 or older** recorded no `mcp` hosts, so under
  enforcement an `mcp` step with a literal endpoint is refused, unless
  the bundle declares the `*` host (any templated `http` URL records it). The error
  names the noetl that built the bundle and says to recompile it;
  `noetl compile` records `mcp` hosts from 9.21.0.
```
