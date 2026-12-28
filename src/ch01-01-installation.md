# Installation

<span class="status status-real">REAL</span>

The CLI is a single Rust binary called `noetl`, with a short alias
`ntl`. You can install it from APT, PyPI or Homebrew. All three give
you the same program, but they do **not** all give you the same
version, so check what you got before you follow an example.

The book's examples are tested against the CLI version pinned in
`examples/NOETL_CLI_VERSION`, currently **v9.27.0** (see
[Appendix E](appendix-05-status-ledger.md)). The latest CLI release is
**v9.28.0**, which adds the local-only `kind: object_store`
([8.2](ch08-02-local-kinds.md)). The package
channels can lag behind that. Installed on a clean machine on
**2026-11-14**, they gave these versions:

| Channel | Command | Version installed | Example ran |
|---|---|---|---|
| APT (Ubuntu 24.04) | see below | **6.4.0** (package `6.4.0-1`) | yes |
| PyPI | `pip install noetl` | **5.3.2** | yes |
| Homebrew (macOS) | `brew tap noetl/tap`, `brew trust noetl/tap`, `brew install noetl` | **6.4.0** (built from source) | yes |

If your version is older than the pinned one, an example may use a
feature your CLI does not have. The chapters say which release
introduced a feature when it matters.

```admonish note title="Running a server too? Pin its image tag"
This page installs the CLI only. If you also run the server image,
use an explicit version such as `ghcr.io/noetl/server:4.9.0`: version
tags from 4.4.1 on are multi-arch (`linux/amd64` and `linux/arm64`).
Do not rely on `:latest`. It is not updated by every release, and it
has lagged well behind the newest server before
([Chapter 28](ch28-00-releases.md#pin-the-server-image-tag-not-latest)).
```

## APT (Debian / Ubuntu)

```console
$ echo 'deb [trusted=yes] https://noetl.github.io/apt noble main' | sudo tee /etc/apt/sources.list.d/noetl.list
$ sudo apt-get update
$ sudo apt-get install noetl
$ noetl --version
noetl 6.4.0
```

Use `jammy` instead of `noble` on Ubuntu 22.04. The source is marked
`trusted=yes`: the repository is not signed, so APT does not verify
its packages' origin.

## PyPI

```console
$ python -m venv .venv
$ .venv/bin/pip install noetl
$ .venv/bin/noetl --version
noetl 5.3.2
```

The PyPI package is **not** a Python implementation. It is the same
Rust CLI compiled as a Python extension, so it has no runtime
dependencies, and both `noetl` and `ntl` land on your path
(noetl/noetl README, "What is in this repository"). It is useful when
you want NoETL inside a Python environment, for example to call
`noetl.run(...)` from Python.

```admonish warning title="PyPI is behind"
As of 2026-11-14, PyPI is the channel furthest behind. Its newest release, **5.3.2**,
is several major versions older than the CLI the book's examples are
tested against (**v9.27.0**). APT and Homebrew lag too: both gave
6.4.0 on that date. Whatever channel you use, compare
`noetl --version` with the version pinned for the examples, and if
your package manager is behind, install a matching release from
[noetl/cli releases](https://github.com/noetl/cli/releases) or build
that tag with Cargo.
```

## Homebrew (macOS)

```console
$ brew tap noetl/tap
$ brew trust noetl/tap
$ brew install noetl
$ noetl --version
noetl 6.4.0
```

```admonish warning title="brew trust is needed with current Homebrew"
Homebrew 7.0.11, tested on 2026-11-14, refused to load a formula from
a tap you have not trusted: "Refusing to load formula noetl/tap/noetl
from untrusted tap noetl/tap." Run `brew trust noetl/tap` after
`brew tap` and before `brew install`, as shown above.
```

The formula (`noetl/homebrew-tap`, `Formula/noetl.rb`) builds the CLI
from the **v6.4.0** source tarball, so the first install compiles Rust
code. Expect it to take a while: on a `macos-latest` GitHub runner it
took **16 minutes** (MEASURED: 2026-11-14, n = 1, including installing
the Rust toolchain).

## Check it works

```console
$ noetl --version
$ noetl run --help
```

The first command tells you which release you have; compare it with
the pinned version above. The second confirms that the binary runs and
lists the options of the `run` command the next chapters use.

## Sources

- The channel table comes from the book's `install-paths` workflow
  (`.github/workflows/install-paths.yml`), which installs each channel
  on a clean CI runner, runs `noetl --version`, and runs the Chapter 1
  example. The results above are from its run of 2026-11-14, when the
  newest release was v6.4.0. The only change in v6.4.1 is the local
  `sink` fix ([8.2](ch08-02-local-kinds.md)).
- The latest CLI release is v9.28.0 (2026-12-28, noetl/cli#196), which
  adds the local-only `kind: object_store`. The version pinned in
  `examples/NOETL_CLI_VERSION` is v9.27.0 (2026-12-20).
- PyPI: as of 2026-11-14 the newest release there was 5.3.2, uploaded
  2026-10-17.
- Homebrew: until 2026-11-15 the tap's own instructions said only
  `brew tap noetl/tap` and `brew install noetl`; the `brew trust` step
  was added in noetl/homebrew-tap#2. Without it, install failed on
  Homebrew 7.0.11, the CI runner's version on 2026-11-14.
- Server image: `:latest` stayed on 3.165.5 until 2026-12-06 11:32 AM
  PT, when it was moved to 4.9.0.

## Check your understanding

{{#quiz ../quizzes/ch01-01.toml}}
