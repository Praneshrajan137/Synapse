// Command beaconverify checks PREREG-1's confirmatory drand round with drand's own crypto libraries,
// github.com/drand/kyber and github.com/drand/kyber-bls12381, assembled exactly as drand v2.1.8's
// crypto.NewPedersenBLSUnchainedG1 assembles the scheme bls-unchained-g1-rfc9380 its nodes verify
// quicknet with: the BLS12-381 suite with RFC 9380's G1 and G2 tags, tbls on G1, and the digest
// sha256(round as 8 bytes, big-endian). drand/v2/crypto itself is not imported: it also builds a BN254
// scheme, whose kyber package links go.dedis.ch/fixbuf, which is GPL-3.0 (truth session 7, F-62).
// It runs independently of the runner's py_ecc and of the JavaScript verifier (gate A5). It verifies a
// quicknet round's BLS signature against PREREG-1's sealed public key, then re-derives every
// replicate's seed and the bootstrap seed from that signature, as PREREG-1 sections 5 and 7 state
// them, and compares each with a confirmatory run's results. It reads files only; it asks no relay.
//
// Usage (from this folder):
//
//	go run . -round <r> -signature <hex>          verify one round
//	go run . -seeds <hex> -n <n>                  print n replicate seeds and the bootstrap seed
//	go run . -results <file> [-results <file>]    verify a confirmatory run's results
//
// Exit 0 only when everything verifies and agrees.
package main

import (
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"sort"
	"strconv"
	"strings"

	bls "github.com/drand/kyber-bls12381"
	"github.com/drand/kyber/sign/tbls"
)

// PREREG-1 section 5, as sealed (docs/truth/sealed/prereg-1.json, seeds.confirm).
const (
	ChainHash      = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
	PublicKeyHex   = "83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c8c4b450b6a0a6c3ac6a5776a2d1064510d1fec758c921cc22b0e17e63aaf4bcb5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e76eae8991ef5ece45a"
	Scheme         = "bls-unchained-g1-rfc9380"
	Genesis        = 1692803367
	Period         = 3
	RoundC         = 34714612
	ConfirmLabel   = "synapse/prereg-1/confirm/"
	BootstrapLabel = "synapse/prereg-1/bootstrap/"
	Implementation = "github.com/drand/kyber v1.3.3 sign/tbls + github.com/drand/kyber-bls12381 v0.3.5, " +
		"assembled as drand v2.1.8 builds " + Scheme
	// G1DST and G2DST are RFC 9380's suites under drand's tags (drand v2.1.8, crypto/schemes.go).
	G1DST = "BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_"
	G2DST = "BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_NUL_"
)

// VerifyRound returns nil when signature is the beacon's signature of round under the hex public
// key, the signature hashed to G1 with g1DST. drand v2.1.8 verifies a bls-unchained-g1-rfc9380
// beacon exactly so: VerifyBeacon calls ThresholdScheme.VerifyRecovered(key, DigestBeacon(b), sig),
// with tbls.NewThresholdSchemeOnG1 over bls.NewBLS12381SuiteWithDST(G1DST, G2DST) and DigestBeacon
// the sha256 of the round as 8 bytes, big-endian. Its deprecated bls-unchained-on-g1 differs only in
// hashing to G1 with G2DST, which the tests use as "another DST". Malformed input is an error.
func VerifyRound(g1DST string, round uint64, signature []byte, publicKeyHex string) error {
	pairing := bls.NewBLS12381SuiteWithDST([]byte(g1DST), []byte(G2DST))
	keyBytes, err := hex.DecodeString(publicKeyHex)
	if err != nil {
		return fmt.Errorf("public key: %w", err)
	}
	key := pairing.G2().Point()
	if err := key.UnmarshalBinary(keyBytes); err != nil {
		return fmt.Errorf("public key: %w", err)
	}
	var roundBytes [8]byte
	binary.BigEndian.PutUint64(roundBytes[:], round)
	digest := sha256.Sum256(roundBytes[:])
	return tbls.NewThresholdSchemeOnG1(pairing).VerifyRecovered(key, digest[:], signature)
}

func firstEightShifted(digest [32]byte) uint64 {
	return binary.BigEndian.Uint64(digest[:8]) >> 1
}

// ConfirmSeed is replicate j's seed: the first 8 bytes, big-endian, of
// SHA-256("synapse/prereg-1/confirm/" || signature || j), j as 8 bytes big-endian, shifted right by one.
func ConfirmSeed(signature []byte, j uint64) uint64 {
	var jb [8]byte
	binary.BigEndian.PutUint64(jb[:], j)
	message := append(append([]byte(ConfirmLabel), signature...), jb[:]...)
	return firstEightShifted(sha256.Sum256(message))
}

// BootstrapSeed is the analysis generator's seed: SHA-256("synapse/prereg-1/bootstrap/" || signature).
func BootstrapSeed(signature []byte) uint64 {
	return firstEightShifted(sha256.Sum256(append([]byte(BootstrapLabel), signature...)))
}

// Row is one replicate of a cell in a results document.
type Row struct {
	J    uint64 `json:"j"`
	Seed uint64 `json:"seed"`
}

// Results is the part of a confirmatory results document this checks.
type Results struct {
	World     string           `json:"world"`
	Round     *uint64          `json:"round"`
	Signature *string          `json:"signature"`
	Rows      map[string][]Row `json:"rows"`
	Analysis  struct {
		Seed uint64 `json:"seed"`
	} `json:"analysis"`
}

// Report is what CheckResults found.
type Report struct {
	Implementation string   `json:"implementation"`
	Round          string   `json:"round"`
	Documents      int      `json:"documents"`
	Verified       bool     `json:"verified"`
	RowsChecked    int      `json:"rows_checked"`
	SeedMismatches []string `json:"seed_mismatches"`
	BootstrapOK    bool     `json:"bootstrap_ok"`
	Problems       []string `json:"problems"`
	OK             bool     `json:"ok"`
}

// CheckResults checks documents of one attempt: each names round, all name one signature, it
// verifies against the sealed key, every row's seed is the one the signature gives its replicate,
// and each analysis's bootstrap seed is the signature's.
func CheckResults(documents []Results, round uint64) Report {
	report := Report{Implementation: Implementation, Round: strconv.FormatUint(round, 10), Documents: len(documents),
		SeedMismatches: []string{}, Problems: []string{}}
	signatures := map[string]bool{}
	for _, d := range documents {
		if d.Signature == nil {
			signatures[""] = true
		} else {
			signatures[*d.Signature] = true
		}
		if d.Round == nil || *d.Round != round {
			report.Problems = append(report.Problems, fmt.Sprintf("a document names another round than %d", round))
		}
	}
	if len(documents) == 0 || len(signatures) != 1 || signatures[""] {
		report.Problems = append(report.Problems, "the documents do not name one signature")
		return report
	}
	signature, err := hex.DecodeString(*documents[0].Signature)
	if err != nil {
		report.Problems = append(report.Problems, "the signature is not hex")
		return report
	}
	report.Verified = VerifyRound(G1DST, round, signature, PublicKeyHex) == nil
	if !report.Verified {
		report.Problems = append(report.Problems, "the signature does not verify against the sealed key")
	}
	bootstrap := BootstrapSeed(signature)
	report.BootstrapOK = true
	for _, d := range documents {
		if d.Analysis.Seed != bootstrap {
			report.BootstrapOK = false
		}
		cells := make([]string, 0, len(d.Rows))
		for cell := range d.Rows {
			cells = append(cells, cell)
		}
		sort.Strings(cells)
		for _, cell := range cells {
			for _, row := range d.Rows[cell] {
				report.RowsChecked++
				if row.Seed != ConfirmSeed(signature, row.J) {
					report.SeedMismatches = append(report.SeedMismatches, fmt.Sprintf("%s %s j=%d", d.World, cell, row.J))
				}
			}
		}
	}
	if !report.BootstrapOK {
		report.Problems = append(report.Problems, "an analysis seed is not the signature's bootstrap seed")
	}
	if report.RowsChecked == 0 {
		report.Problems = append(report.Problems, "no replicate rows to check")
	}
	if len(report.SeedMismatches) > 0 {
		report.Problems = append(report.Problems, "replicate seeds differ")
	}
	report.OK = len(report.Problems) == 0
	return report
}

type files []string

func (f *files) String() string     { return strings.Join(*f, ",") }
func (f *files) Set(v string) error { *f = append(*f, v); return nil }

func run(args []string) (int, error) {
	flags := flag.NewFlagSet("beaconverify", flag.ContinueOnError)
	round := flags.Uint64("round", 0, "a round to verify")
	signatureHex := flags.String("signature", "", "its signature, hex")
	seedsHex := flags.String("seeds", "", "print replicate seeds of this signature, hex")
	n := flags.Int("n", 0, "how many replicate seeds")
	var results files
	flags.Var(&results, "results", "a confirmatory results file (repeatable)")
	if err := flags.Parse(args); err != nil {
		return 2, err
	}
	out := json.NewEncoder(os.Stdout)
	switch {
	case len(results) > 0:
		documents := make([]Results, 0, len(results))
		for _, path := range results {
			data, err := os.ReadFile(path)
			if err != nil {
				return 2, err
			}
			var d Results
			if err := json.Unmarshal(data, &d); err != nil {
				return 2, fmt.Errorf("%s: %w", path, err)
			}
			documents = append(documents, d)
		}
		report := CheckResults(documents, RoundC)
		if err := out.Encode(report); err != nil {
			return 2, err
		}
		if !report.OK {
			return 1, nil
		}
		return 0, nil
	case *seedsHex != "":
		signature, err := hex.DecodeString(*seedsHex)
		if err != nil {
			return 2, err
		}
		seeds := make([]string, *n)
		for j := range seeds {
			seeds[j] = strconv.FormatUint(ConfirmSeed(signature, uint64(j)), 10)
		}
		return 0, out.Encode(map[string]any{"implementation": Implementation, "seeds": seeds,
			"bootstrap_seed": strconv.FormatUint(BootstrapSeed(signature), 10)})
	case *round > 0 && *signatureHex != "":
		signature, err := hex.DecodeString(*signatureHex)
		if err != nil {
			return 2, err
		}
		verified := VerifyRound(G1DST, *round, signature, PublicKeyHex) == nil
		if err := out.Encode(map[string]any{"implementation": Implementation, "round": *round, "verified": verified}); err != nil {
			return 2, err
		}
		if !verified {
			return 1, nil
		}
		return 0, nil
	}
	return 2, errors.New("usage: -round <r> -signature <hex> | -seeds <hex> -n <n> | -results <file>")
}

func main() {
	code, err := run(os.Args[1:])
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
	}
	os.Exit(code)
}
