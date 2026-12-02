# Verifying PREREG-1's confirmatory round, three times

PREREG-1 section 5 derives the confirmatory run's every replicate seed from one public random
number: the BLS signature of drand quicknet round **R_C = 34714612**, emitted 2026-12-11T00:00:00Z.
Three implementations verify that signature against the public key sealed in PREREG-1. Two of them
re-derive every seed from it as well. They share no code and no cryptographic library, and each
is written in its own language.

| Implementation | Where | Library | Why it is here |
|---|---|---|---|
| The runner (Python) | `synapse_beacon/`, used by `scripts/confirm/run.py` | `py_ecc` 8.0.0 | It is frozen in freeze C: the attempt verifies with it before it derives a seed |
| JavaScript | `confirm_core.mjs`, `verify_confirm.mjs` | `@noble/curves` 2.3.0, `@noble/hashes` 2.3.0 | Audited by Trail of Bits at 2.3.0 (August 2026, scope everything) and Cure53 at 1.6.0 (2024, scope including bls12-381 and hash-to-curve), as noble-curves' README on GitHub lists them (checked 2026-12-01); it is the library drand's own JavaScript client verifies on. `confirm_core.mjs` imports nothing else, so it also runs in a visitor's browser |
| Go | `go/` | `github.com/drand/kyber` v1.3.3, `github.com/drand/kyber-bls12381` v0.3.5 | drand's own crypto libraries, assembled exactly as drand v2.1.8 builds the scheme its nodes verify quicknet with (`bls-unchained-g1-rfc9380`) |

What each check means:
- **A round verifies** when its 48-byte signature, a point on G1, satisfies the pairing equation with
  the sealed 96-byte public key on G2. The message is `sha256(round as 8 bytes, big-endian)`, hashed
  to G1 by RFC 9380's suite under drand's tag `BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_`.
- **Replicate `j`'s seed** is the first 8 bytes, big-endian, of
  `SHA-256("synapse/prereg-1/confirm/" || sig || j)`, shifted right by one (`j` as 8 bytes,
  big-endian).
- **The bootstrap seed** is the same, from `SHA-256("synapse/prereg-1/bootstrap/" || sig)`
  (PREREG-1 section 7).

The tools read files only. They never ask a relay for a round, so they cannot read R_C before the
run's results are public, and they still work after every relay stops serving quicknet, as relays
once stopped serving drand's fastnet. The signature is committed with the results, and the key
with PREREG-1.

## Run them

The JavaScript verifier, from this folder, with Node 24:

```
npm ci --ignore-scripts
node --test
node verify_confirm.mjs --results ../../docs/truth/confirm/results/<nonce>-W.json ../../docs/truth/confirm/results/<nonce>-W-d1.json
```

The Go verifier, from `go/`, with Go 1.27.4 and `GOTOOLCHAIN=local`:

```
go mod verify
go test ./...
go run . -results ../../../docs/truth/confirm/results/<nonce>-W.json -results ../../../docs/truth/confirm/results/<nonce>-W-d1.json
```

Each prints a JSON report and exits 0 only when every check holds:
- the signature verifies;
- every row's seed is the one the signature gives its replicate;
- each analysis's bootstrap seed is the signature's.

`--round <r> --signature <hex>` (Go: `-round`, `-signature`) verifies one round. `--seeds <hex> <n>`
(Go: `-seeds`, `-n`) prints the first n seeds.

## What the tests show

Each verifier's tests (`node --test`, `go test`) show seven things:
- the constants are PREREG-1 section 5's, read from `docs/truth/sealed/prereg-1.json`;
- past rounds 34052212 and 34,000,000 verify (`tests/beacon/fixtures/`);
- these are rejected: a flipped bit, the next round, a changed public key, and G2's tag in place of
  G1's (drand's deprecated, non-conforming scheme);
- replicate seeds 0 to 199 and the bootstrap seed of round 34052212's signature equal
  `tests/beacon/fixtures/confirm-seeds-34052212.json`, digit for digit;
- a results document whose round, signature and seeds agree passes;
- a results document with a planted wrong seed, a wrong bootstrap seed, a corrupted signature,
  another round or two signatures fails.

`tests/confirm_seeds/` shows that the fixture is the frozen runner's own:
`scripts.confirm.run.confirm_seed` and `synapse_kernel.proof.analysis.bootstrap_seed` give it, and
so do PREREG-1's words implemented again from scratch. So the three implementations agree through
one file.

JavaScript reads seeds with a reviver that keeps every integer exact as a `BigInt`. A 63-bit seed
does not fit a float, and plain `JSON.parse` would round it.

## Licences

The JavaScript packages are both MIT. The Go binary compiles five modules, which CI checks on every
change (`beacon.yml`):

| Module | Licence |
|---|---|
| `github.com/drand/kyber` | MPL-2.0 |
| `github.com/drand/kyber-bls12381` | MIT |
| `github.com/kilic/bls12-381` | Apache-2.0 |
| `golang.org/x/crypto` | BSD-3-Clause |
| `golang.org/x/sys` | BSD-3-Clause |

drand's reference package `github.com/drand/drand/v2/crypto` is deliberately not imported. It also
builds a BN254 scheme, whose kyber package links `go.dedis.ch/fixbuf`, under GPL-3.0, which this
repository forbids (truth session 7, F-62). The scheme is built here from the same two libraries
instead, in the same way.
- `go.sum` still names `fixbuf`, because kyber's own tests import its `bn256` package.
- The verifier never compiles it: `go version -m` of the binary lists only the five modules above.
- CI fails if the compiled set changes, or if any compiled module's licence is GNU's.

## What was installed to build and check this (documented permanently, truth session 7, S7-D-04)

| What | Version | Source | Size | Digest |
|---|---|---|---|---|
| Go toolchain (Windows x64), unpacked outside the repository | 1.27.4 | `https://go.dev/dl/go1.27.4.windows-amd64.zip` | 79,077,744 bytes | sha256 `178ab98950ac69ab25069307dc6ade79f3816e414cce95b4da166a115cde1e7e`, equal to go.dev's published checksum |
| `@noble/curves` | 2.3.0 | npm registry | | sha512 `v7cY+4oWYPQszRj6ZFGzTVL7uP2TaLo1xMhWHzYC5wj0ZhOXQ5x+sBre8rF3hi8cAoi0bh1qXoovoOkdFtvqEg==` (`package-lock.json`) |
| `@noble/hashes` | 2.3.0 | npm registry | | sha512 `oN+QwyX7VSHotibwubG3kpzbwKrfnyR6OOO+3Nk/53ADL7FmgHHz4TgrbaYKvvOw09u6QTx0oiH1cNCIOuN0CQ==` (`package-lock.json`) |
| Go modules | as in `go/go.mod` | `proxy.golang.org` | | each in `go/go.sum`, verified against `sum.golang.org`, Go's public checksum transparency log (`go mod verify`) |

Node 24.11.0 and npm 11.6.1 were already on the machine. In CI, `actions/setup-node` and
`actions/setup-go` install the same versions, each pinned by commit.
