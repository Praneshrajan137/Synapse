package main

// Tests of the confirmatory round's Go verifier (truth session 7, gate A5): `go test ./...`. Every
// rejection is a planted fault that must fail; the seeds must equal the frozen Python runner's,
// digit for digit, through the fixture the JavaScript verifier reads too.

import (
	"encoding/hex"
	"encoding/json"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

type roundFixture struct {
	Round      uint64 `json:"round"`
	Randomness string `json:"randomness"`
	Signature  string `json:"signature"`
}

type seedsFixture struct {
	Round         uint64   `json:"round"`
	Signature     string   `json:"signature"`
	Seeds         []string `json:"seeds"`
	BootstrapSeed string   `json:"bootstrap_seed"`
}

func readJSON(t *testing.T, rel string, into any) {
	t.Helper()
	data, err := os.ReadFile(filepath.Join("..", "..", "..", filepath.FromSlash(rel)))
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(data, into); err != nil {
		t.Fatal(err)
	}
}

func rounds(t *testing.T) []roundFixture {
	var a, b roundFixture
	readJSON(t, "tests/beacon/fixtures/quicknet-round-34052212.json", &a)
	readJSON(t, "tests/beacon/fixtures/quicknet-round-34000000.json", &b)
	return []roundFixture{a, b}
}

func mustHex(t *testing.T, s string) []byte {
	t.Helper()
	b, err := hex.DecodeString(s)
	if err != nil {
		t.Fatal(err)
	}
	return b
}

func flip(b []byte, i int) []byte {
	out := append([]byte(nil), b...)
	out[i] ^= 1
	return out
}

func TestConstantsArePrereg1AsSealed(t *testing.T) {
	var sealed struct {
		Seeds struct {
			Confirm struct {
				Beacon struct {
					ChainHash   string `json:"chain_hash"`
					PublicKey   string `json:"public_key"`
					Scheme      string `json:"scheme"`
					GenesisTime int64  `json:"genesis_time"`
					PeriodS     int64  `json:"period_s"`
				} `json:"beacon"`
				Round uint64 `json:"round"`
				Label string `json:"label"`
			} `json:"confirm"`
		} `json:"seeds"`
	}
	readJSON(t, "docs/truth/sealed/prereg-1.json", &sealed)
	c := sealed.Seeds.Confirm
	if c.Beacon.ChainHash != ChainHash || c.Beacon.PublicKey != PublicKeyHex || c.Beacon.Scheme != Scheme ||
		c.Beacon.GenesisTime != Genesis || c.Beacon.PeriodS != Period || c.Round != RoundC || c.Label != ConfirmLabel {
		t.Fatalf("constants differ from prereg-1.json: %+v", c)
	}
	emitted := time.Unix(Genesis+(RoundC-1)*Period, 0).UTC()
	if emitted != time.Date(2026, 12, 11, 0, 0, 0, 0, time.UTC) {
		t.Fatalf("R_C is emitted at %s", emitted)
	}
}

func TestPastRoundsVerify(t *testing.T) {
	for _, r := range rounds(t) {
		if err := VerifyRound(G1DST, r.Round, mustHex(t, r.Signature), PublicKeyHex); err != nil {
			t.Fatalf("round %d: %v", r.Round, err)
		}
	}
}

func TestEachCorruptionIsRejected(t *testing.T) {
	for _, r := range rounds(t) {
		sig := mustHex(t, r.Signature)
		key := mustHex(t, PublicKeyHex)
		if VerifyRound(G1DST, r.Round, flip(sig, 47), PublicKeyHex) == nil {
			t.Fatalf("round %d: a flipped bit verified", r.Round)
		}
		if VerifyRound(G1DST, r.Round+1, sig, PublicKeyHex) == nil {
			t.Fatalf("round %d: another round verified", r.Round)
		}
		if VerifyRound(G1DST, r.Round, sig, hex.EncodeToString(flip(key, 95))) == nil {
			t.Fatalf("round %d: another key verified", r.Round)
		}
		// drand's deprecated bls-unchained-on-g1 hashes to G1 with G2's DST: another DST must fail.
		if VerifyRound(G2DST, r.Round, sig, PublicKeyHex) == nil {
			t.Fatalf("round %d: another DST verified", r.Round)
		}
	}
}

func TestSeedsEqualTheFrozenPythonRunner(t *testing.T) {
	var fx seedsFixture
	readJSON(t, "tests/beacon/fixtures/confirm-seeds-34052212.json", &fx)
	sig := mustHex(t, fx.Signature)
	if len(fx.Seeds) != 200 {
		t.Fatalf("%d seeds in the fixture", len(fx.Seeds))
	}
	for j, want := range fx.Seeds {
		if got := strconv.FormatUint(ConfirmSeed(sig, uint64(j)), 10); got != want {
			t.Fatalf("seed %d: %s, the runner's %s", j, got, want)
		}
	}
	if got := strconv.FormatUint(BootstrapSeed(sig), 10); got != fx.BootstrapSeed {
		t.Fatalf("bootstrap seed %s, the runner's %s", got, fx.BootstrapSeed)
	}
}

func resultsFor(round uint64, sigHex string, wrongJ int, wrongBoot bool) Results {
	sig, _ := hex.DecodeString(sigHex)
	r := round
	s := sigHex
	d := Results{World: "W", Round: &r, Signature: &s, Rows: map[string][]Row{}}
	for _, cell := range []string{"N", "L", "S1", "S2", "S3"} {
		for j := 0; j < 200; j++ {
			seed := ConfirmSeed(sig, uint64(j))
			if j == wrongJ {
				seed++
			}
			d.Rows[cell] = append(d.Rows[cell], Row{J: uint64(j), Seed: seed})
		}
	}
	d.Analysis.Seed = BootstrapSeed(sig)
	if wrongBoot {
		d.Analysis.Seed++
	}
	return d
}

func TestResultsThatAgreePass(t *testing.T) {
	r := rounds(t)[0]
	report := CheckResults([]Results{resultsFor(r.Round, r.Signature, -1, false)}, r.Round)
	if !report.OK || report.RowsChecked != 1000 {
		t.Fatalf("%+v", report)
	}
}

func TestEachPlantedFaultInResultsFails(t *testing.T) {
	r := rounds(t)[0]
	other := rounds(t)[1]
	if rep := CheckResults([]Results{resultsFor(r.Round, r.Signature, 137, false)}, r.Round); rep.OK || len(rep.SeedMismatches) != 5 {
		t.Fatalf("a wrong seed passed: %+v", rep)
	}
	if rep := CheckResults([]Results{resultsFor(r.Round, r.Signature, -1, true)}, r.Round); rep.OK || rep.BootstrapOK {
		t.Fatalf("a wrong bootstrap seed passed: %+v", rep)
	}
	flipped := hex.EncodeToString(flip(mustHex(t, r.Signature), 47))
	if rep := CheckResults([]Results{resultsFor(r.Round, flipped, -1, false)}, r.Round); rep.OK || rep.Verified {
		t.Fatalf("a corrupted signature passed: %+v", rep)
	}
	if rep := CheckResults([]Results{resultsFor(r.Round, r.Signature, -1, false)}, RoundC); rep.OK {
		t.Fatalf("another round than R_C passed: %+v", rep)
	}
	two := []Results{resultsFor(r.Round, r.Signature, -1, false), resultsFor(other.Round, other.Signature, -1, false)}
	if rep := CheckResults(two, r.Round); rep.OK {
		t.Fatalf("two signatures passed: %+v", rep)
	}
	if rep := CheckResults(nil, r.Round); rep.OK {
		t.Fatalf("no documents passed: %+v", rep)
	}
}
