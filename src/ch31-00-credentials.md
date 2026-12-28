# Credentials and Secrets

<span class="status status-real">REAL</span>

[Section 4.4](ch04-04-keychain.md) showed how a playbook *refers* to a
credential: an `auth:` alias or a `{{ keychain.<alias>.<field> }}`
template, never the secret itself. This chapter follows the secret
behind the alias: how the server stores it, how it reaches a worker,
what keeps it out of the event log, and which protections are switched
off until you turn them on.

Code facts are server **v3.161.2** and worker **v6.15.0**; manifest
facts are `noetl/ops` at **`6c55cbe`**. No secret, store path or alias
of any deployment appears here.

## Stored: encrypted, and fail-closed

Credentials and keychain entries are stored with **envelope
encryption**: each record has its own data key, wrapped by a key
encryption key (KEK) (server `src/crypto/envelope.rs:117`; one cipher
serves both stores, `src/main.rs:1451`).

- The KEK comes from **`NOETL_ENCRYPTION_KEY`**. Without it, or with an
  empty value, the server **refuses to start**; the old all-zero
  default key is gone (`src/main.rs:1119-1158`).
- `NOETL_ALLOW_INSECURE_DEFAULT_KEY=true` starts it anyway with a
  random key per process, so anything written is unreadable after a
  restart. It exists for throwaway tests.
- `NOETL_KMS_PROVIDER=gcp-kms` (with `NOETL_GCP_KMS_KEY`) moves the KEK
  into Cloud KMS. The default is `local` (`src/crypto/mod.rs:33-61`).
- Every secret variable can be given as a file: `<VAR>_FILE` is read
  into the environment at the top of `main` (`src/main.rs:1180-1184`).

## Delivered: what a worker fetches

When a step names an alias, the worker asks the server for it:
`GET /api/credentials/<alias>?include_data=true&execution_id=…`
(worker `src/client/control_plane.rs:918-946`). Without
`include_data=true` the server returns metadata only
(server `src/handlers/credentials.rs:31-33`). With it, the response is
the **decrypted** secret. If the store has no such alias, the server
can resolve it from a `provider:` keychain entry (GCP, AWS, Azure,
Vault, Kubernetes; `src/secrets/mod.rs:116-131`) and caches the result
for that execution.

Three protections sit around that call. All three are off or
permissive by default:

| Protection | Default | To turn it on |
|---|---|---|
| bearer gate on the credential routes | **shadow**: counts what it would reject, rejects nothing; a typo also means shadow (`src/auth_gate.rs:25-93`) | `NOETL_INTERNAL_AUTH_MODE=enforce`, with `NOETL_INTERNAL_API_TOKEN` on server and every caller |
| sealed delivery: the secret encrypted to the worker's own key (X25519, HKDF-SHA256, ChaCha20-Poly1305) | off; plaintext fetch (worker `src/executor/auth_alias.rs:425-460`) | `NOETL_SEALED_CREDENTIALS=true` and `WORKER_ID` on the worker |
| mTLS between worker and server | off; plain HTTP (server `src/tls.rs`, worker `src/client/tls.rs`) | `NOETL_TLS_CERT`/`NOETL_TLS_KEY`/`NOETL_TLS_CLIENT_CA` on the server, `NOETL_TLS_CLIENT_CERT`/`NOETL_TLS_CLIENT_KEY` on the worker |

```admonish warning title="Shadow means open"
With the gate in its default shadow mode, anything that can reach the
server's credential routes can read decrypted credentials. On any
deployment that holds real secrets, set `NOETL_INTERNAL_AUTH_MODE=enforce`
and make sure every legitimate caller sends the token; the shadow
counters exist to tell you which callers those are before you switch.
```

Sealed delivery covers only the `auth:` path. A `{{ keychain.* }}`
template is resolved through the plaintext fetch even when sealing is
on (worker `src/executor/keychain_namespace.rs:183`).

## Kept out of the event log

The event log is append-only and never purged, so a secret written
there stays for the life of the deployment. Three mechanisms keep it
out:

1. **The server does not render `keychain.*` templates.** It renders
   everything else in a step and leaves those for the worker
   (`orchestrate-core/src/template.rs:299-345`, used by
   `commands.rs:370-378`). The dispatched command carries the template,
   not the value.
2. **The drive command never resolves secrets.** A drive pass runs as a
   command too ([10.2](ch10-02-server.md)). The worker skips keychain
   resolution for it (`src/executor/command.rs:480-492`, marked as a
   leak fix): before the guard, a step two or more hops into a playbook
   could carry a resolved bearer token into `command.issued`. The guard
   shipped on 2026-07-08 in worker v5.70.3 (commit `2031a8b4`).
3. **Results are scrubbed** before they are stored or cached: values
   under sensitive key names, and strings that look like secrets
   (bearer tokens, JWTs, `sk-…`, `ghp_…`), become `[REDACTED]`
   (worker `src/scrub.rs:25-51`, applied at `command.rs:2068`).

```admonish warning title="The scrubber matches shapes, not your secrets"
It does not know the values in your keychain. A tool that echoes a
secret in an unrecognised shape under an innocent key name gets it
stored. Do not print credentials from a step, even to debug.
```

The server also refuses to register a playbook that contains obvious
secret material ([4.4](ch04-04-keychain.md#why-not-inline)).

## Not in the worker's environment, by convention

Business credentials belong in the keychain, not in a worker's
environment. That is a deployment rule, not something the code
enforces: `NOETL_KEYCHAIN_ENV_VARS` is an allow-list of environment
variables the worker copies into every command's secrets (empty by
default, worker `src/executor/command.rs:55-63`). Anything listed there
is visible to every step on that pool. The production manifests use it
for one platform token on the system pools only.

```admonish note title="Since tools v6.3.0 (2026-12-11): partly enforced"
Code now narrows one path. A `shell`, `python` or `agent` child
process no longer inherits the names listed in
`NOETL_KEYCHAIN_ENV_VARS`, nor that variable itself, in any mode
(tools v6.3.0 `src/subprocess_env.rs:104-112`, `:263-267`). The worker
runs that code from worker v7.0.7, which pins `noetl-tools = "=6.4.0"`
(worker v7.0.10 pins `=6.4.2`). The values still reach every step's
secrets as described above. The rest of this section is still worker
v6.15.0 and was not re-checked.
See the next section.
```

## Since tools v6.3.0 and worker v7.0.7: what a step process can see

Four changes shipped on 2026-12-11. Code facts are noetl/tools
**v6.3.0** and **v6.4.1**, and worker **v7.0.6** and **v7.0.7**. Two
later worker releases change what you see: **v7.0.8** (2026-12-12)
fixes the keychain allow-list for the internal token, and **v7.0.10**
(2026-12-13) is the first worker release that redacts response headers.
Each is noted where it applies.

### Tool subprocesses get a filtered environment

The `shell`, `python` and `agent` (`framework: claude-code`) tools used
to pass the worker's whole environment to the child process. From tools
v6.3.0, each spawn starts empty (`env_clear()`), adds the filtered
worker environment, and applies the step's own `env:` entries **last**
(`src/tools/shell.rs:196-202`, `src/tools/python.rs:677-683`,
`src/tools/agent.rs:929-931`). A step `env:` entry may set any name.
The filter governs only what is inherited.

These names are never inherited, in any mode (`src/subprocess_env.rs:104-112`).
The check ignores case.

| Removed | Rule |
|---|---|
| `NOETL_INTERNAL_API_TOKEN` and every name that starts with it | prefix |
| every name that starts with `NATS_` | prefix |
| every name that starts with the worker's mTLS client prefix (`NOETL_TLS_CLIENT_CERT`, `NOETL_TLS_CLIENT_KEY`, …) | prefix |
| the worker's server-URL variable | exact |
| `NOETL_KEYCHAIN_ENV_VARS`, and every name listed in its value | exact |
| the filter's own two control variables | exact |

A tools environment setting selects the mode (`src/subprocess_env.rs:199-237`):

| Mode | What the child inherits |
|---|---|
| **inherit-minus-deny** (DEFAULT: setting unset or empty) | the worker environment minus the table above |
| **allowlist** | a baseline of system variables (`PATH`, `HOME`, `USER`, `LANG`, `LC_*`, `TZ`, `TMPDIR`, `XDG_*`, CA-bundle and proxy variables, Windows basics and a few more; `src/subprocess_env.rs:115-158`), plus the names in a second passthrough setting, minus the table above |
| any other value | a warning, once per process, and **allowlist** |

The passthrough list works only in allowlist mode, and it can never
re-admit a denied name. The claude-code agent also drops
`ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN`, as before
(`src/tools/agent.rs:1062`).

```admonish warning title="The default still passes most secrets through"
The deny list covers worker credentials only. `NOETL_ENCRYPTION_KEY`,
`POSTGRES_PASSWORD`, `GOOGLE_APPLICATION_CREDENTIALS` and `AWS_*` are
inherited in the default mode, in a process that has them. Only
allowlist mode drops them. The filter is not an isolation boundary
either: a child with the worker's UID can still read the parent's
`/proc/<pid>/environ` and secret files (tools v6.3.0
`src/subprocess_env.rs:11-17`).
```

A step that read a keychain-listed name straight from its environment
now sees it unset. Pass the value through the step's `env:` from a
keychain template instead.

### The internal token leaves the worker's environment at start-up

Worker v7.0.7 reads `NOETL_INTERNAL_API_TOKEN` once, in `main`, after
the `_FILE` hydration and before the multi-thread runtime starts
(`src/main.rs:31-43`). It copies the value, overwrites the value's
bytes in the process environment with zeros on Unix, and then removes
the variable (`src/secrets/internal_token.rs:213-226`). The zeroing
keeps the value out of `/proc/<pid>/environ` on Linux; removal alone
would not. The copy goes to the control-plane client, the materializer
and the projector. A step subprocess started later cannot inherit the
token, whatever the tools filter does.

An empty or whitespace-only value counts as no token. A value that is
not a legal HTTP header, such as one with an embedded newline, stops
start-up with an error instead of a panic (`internal_token.rs:28-38`,
`:166`).

The token's `Debug` output is `"[REDACTED]"`
(`internal_token.rs:112-116`). `MaterializerConfig` and
`ProjectorConfig` have hand-written `Debug` impls that print the token
that way, redact the server URL, and, for the materializer, the NATS
password (`src/materializer.rs:192-206`, `src/projector.rs:143-148`).

#### Naming the token in the keychain allow-list (worker v7.0.8)

A system pool can name the token in `NOETL_KEYCHAIN_ENV_VARS` so that
its steps can use it as a credential. Worker v7.0.7 did not honour that
entry. Start-up had already removed the variable, and the allow-list
read the process environment (`src/executor/command.rs:90`), so the name
resolved to nothing and no value reached the steps' secrets. The same
held for a token mounted from a file (the `_FILE` form).

From worker v7.0.8 (`src/executor/command.rs:109`, `:147`), when the
allow-list names exactly `NOETL_INTERNAL_API_TOKEN`, the worker copies the
trimmed token it kept at start-up into the step secrets. It does not put
the variable back into the process environment. Any other spelling, such
as the name of the `_FILE` variable or a different case, is an ordinary
environment lookup and does not unlock the token. The token is then in
the secrets of every step on that pool, like any other allow-listed
value, and, at 8 bytes or more, the error-text scrubber below removes it
from error text (`:2320`, `:2330`). A pool that does not name it in the
list never receives it.

The same release changes how the list is read. An entry that is not an
environment-variable name (ASCII letters, digits and `_`, not starting
with a digit) is skipped before any lookup, and the start-up warning
reports only how many were skipped, so a secret pasted into the list
does not reach the log (`:192`, `:214`). A name that is unset or empty is
left out, and one warning lists such names without values (`:202`).

### Error text is scrubbed, not only results

The result scrubber above replaces a string only when the whole value
looks like a secret. Worker v7.0.6 adds `scrub_secrets_in_text`
(`src/scrub.rs:631`), which redacts inside free text and keeps the
words around it. It rewrites URLs so their userinfo is not echoed,
and it removes the step's own secret values of 8 bytes or more, `password=`/`token=`-style
assignments, `Bearer`/`Basic` credentials, credential headers, JWTs,
known vendor token prefixes and PEM private-key blocks.

It runs on the error text written to `call.error` and `command.failed`
(`src/executor/command.rs:1840`, `:1856`), on a `case` `fail` message
(`:1351`), on a provider-error summary (`:1065`), on container-job poll
reasons (`:1713`, `:1732`), and on hosted-agent tool results
(`src/executor/agent_host.rs`). The step's secret values come from its
secrets and its credential-named keychain fields
(`command.rs:2200-2211`). The same caveat applies: it matches shapes
and the values it was given, not every secret.

### HTTP response headers are redacted (tools v6.4.1)

The `http` tool copied every response header into the step result. From
tools v6.4.1 a sensitive header keeps its key, and its value becomes
`"REDACTED"` (`src/redact.rs:32`, `:272-299`). Names are compared in
lower case, with `_` read as `-`:

- the exact names `set-cookie`, `set-cookie2`, `cookie`,
  `authorization`, `proxy-authorization`, `www-authenticate`,
  `proxy-authenticate`, `authentication-info`,
  `proxy-authentication-info`, `x-auth-token`, `x-access-token`,
  `x-refresh-token`, `x-session-token`, `x-csrf-token`, `x-xsrf-token`,
  `x-api-key`, `apikey`, `x-apikey`, `x-amz-security-token`,
  `x-goog-upload-url`, `mcp-session-id`, `session-id`, `sessionid`,
  `x-session-id` and `x-sessionid` (`src/redact.rs:186-212`);
- any longer name ending in `-token`, `-secret`, `-password`,
  `-api-key`, `-session-id` or `-authorization` (`:219-226`), so a
  pagination header such as `x-next-page-token` is redacted too.

A step that needs one of those values opts in with
`expose_response_headers`: a list of header names, or one
comma-separated string (`src/tools/http.rs:104`, `:247-273`). An
exposed header sent several times keeps every value, joined with a
newline. Exposed values are stored unredacted in the event log.

```admonish warning title="Worker v7.0.10 is the first release that redacts, and URLs pass through"
Header redaction is tools **v6.4.1**. Worker v7.0.7, v7.0.8 and v7.0.9
pin `noetl-tools = "=6.4.0"` (`Cargo.toml:299`), so on those workers the
`http` tool still copies every response header into the step result.
Worker **v7.0.10** (2026-12-13) is the first release that pins a tools
release with the redaction: `noetl-tools = "=6.4.2"` (`Cargo.toml:313`).
Upgrading a worker to v7.0.10 changes playbook-visible output. A step
that reads a cookie, a CSRF token, a session id or a pagination header
such as `x-next-page-token` from the `http` result now gets
`"REDACTED"` unless it lists that name in `expose_response_headers`.
Through CLI v9.27.0 (2026-12-20), no CLI release linked tools
v6.4.1 or later: `Cargo.toml` still had `noetl-tools = "6.4.0"`
and `Cargo.lock` resolved `noetl-tools` 6.4.0. So a CLI built from the lock
file (the release binaries, or `cargo install --locked`) does not take
the tools redaction. Its local runtime redacts response headers in its
own code instead (`executor/src/tools_bridge.rs`): from v9.23.0
(cli#188) for the headers returned with `expose_response_headers: true`,
and since v9.24.0 (cli#189) for every `http` result. From v9.23.0
through v9.26.2, that list covered `set-cookie`, `cookie`,
`authorization`, `proxy-authorization`, `www-authenticate`,
`proxy-authenticate`, `x-api-key` and any name containing `token` or
`secret` (shown as `[REDACTED]`). From **v9.26.3** (cli#194, commit
`c1b5018`, audit F17), the local policy is at least as strict as
`noetl-tools` 6.4.1+: names are compared ASCII-lowercased with `_` read
as `-`, covering all 25 exact names in the tools policy, any name ending
in `-token`, `-secret`, `-password`, `-api-key`, `-session-id` or
`-authorization` (after a non-empty prefix), and the earlier
contains-`token`/`secret` rule. Values still show as `[REDACTED]`, and
since v9.24.0 `expose_response_headers` is ignored locally (at v9.26.3+
it remains a deprecated local bool no-op with no opt-in to reveal
sensitive headers, and a list or string value is a playbook load error). `6.4.0` is a caret requirement, so a
`cargo install` without `--locked` ignores `Cargo.lock` and may resolve
a later 6.x release, and 6.4.1 or later has the redaction. (That
caret remark describes CLIs through v9.27.0.) CLI **v9.28.0**
(cli#196) is the first CLI release that links a later tools release:
`noetl-tools` 6.7.0, in both `Cargo.toml` and `Cargo.lock`. The
CLI still applies its own local header redaction to `http` results,
unchanged from v9.27.0 (`redact_response_headers` in
`executor/src/tools_bridge.rs` is identical at both tags), so the
v9.26.3+ behavior above, with values shown as `[REDACTED]`, still
applies at v9.28.0.

URL-bearing headers (`Location`, `Content-Location`, `Link`,
`Refresh`, `Operation-Location`, `Azure-AsyncOperation`) are never
redacted, and they can carry signed URLs or tokens
(`src/tools/http.rs:275-282`).
```

## Bootstrap secrets: files, not the wallet

Three secrets cannot live in the credential store, because the store
needs them:

| Secret | Why it cannot be in the wallet |
|---|---|
| `NOETL_ENCRYPTION_KEY` | it decrypts the wallet |
| `POSTGRES_PASSWORD` | the wallet is a Postgres table |
| `NOETL_INTERNAL_API_TOKEN` | it authenticates calls to the wallet |

In the production manifests they arrive as **files** projected from
Google Secret Manager through the Secrets Store CSI driver
(`*_FILE` variables), not as Kubernetes Secret references
(`ci/manifests/noetl/*-prod.yaml`). The user pool and the writer mount
no secrets. Per the dated record, the move to files finished on
2026-08-28; a file is present or absent at start-up, with nothing to
hang on.

## Built but not doing anything yet

```admonish partial title="Three features that ship inert or opt-in"
- **Secret audit.** The `noetl.secret_audit` table is created at every
  start and has a read endpoint, but at v4.10.1 nothing writes to it:
  the audit service has no caller outside its own module. Expect it to
  be empty. `NOETL_SECRET_AUDIT_REQUIRED` is parsed and has no effect.
- **Residency** is opt-in per entry. Region tags, a residency policy and
  a cross-region broker exist, but with `NOETL_SERVER_REGION` unset the
  server runs in "legacy mode": an entry that names no region of its own
  is never checked. A provider-backed keychain entry that names its own
  `region` and sets `residency: advisory` or `strict` is still checked
  (`advisory` logs and proceeds; `strict` denies), whether or not the
  server region is set (`src/secrets/mod.rs:98-110`,
  `src/secrets/residency.rs:58-106`).
- **KEK rotation** is an internal endpoint
  (`POST /api/internal/wallet/rotate-kek`); it runs only when someone
  calls it.
```

So "the wallet supports X" and "your deployment does X" are different
claims. Check each setting on your deployment.

## Check your understanding

{{#quiz ../quizzes/ch31-00.toml}}
