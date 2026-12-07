"""Check every Bitcoin attestation in an .ots proof against two independent block explorers.

For each attested height, each explorer gives the block hash at that height and the 80-byte
header. The check recomputes the header's double SHA-256 (it must equal the hash), reads the
merkle root out of the header (it must equal the attested message, byte for byte), checks the
proof of work against the header's own target, and requires both explorers to name the same
block. The block time bounds when the stamped file existed. Usage: python -I btc_check.py PROOF
"""

import datetime as dt
import hashlib
import sys
import urllib.request

from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
from opentimestamps.core.serialize import StreamDeserializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile

EXPLORERS = ("https://mempool.space/api", "https://blockstream.info/api")


def get_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ots-check"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read(4096).decode("ascii").strip()


def dsha256(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def target(bits: int) -> int:
    return (bits & 0xFFFFFF) << (8 * ((bits >> 24) - 3))


def check(msg: bytes, height: int) -> tuple[bool, dt.datetime]:
    """Whether both explorers verify the attested block, and the block's header time."""
    names, ok = set(), True
    for base in EXPLORERS:
        block_hash = get_text(f"{base}/block-height/{height}")
        header = bytes.fromhex(get_text(f"{base}/block/{block_hash}/header"))
        tip = int(get_text(f"{base}/blocks/tip/height"))
        own = dsha256(header)
        hash_ok = len(header) == 80 and own[::-1].hex() == block_hash
        root_ok = header[36:68] == msg
        work_ok = int.from_bytes(own, "little") <= target(int.from_bytes(header[72:76], "little"))
        when = dt.datetime.fromtimestamp(int.from_bytes(header[68:72], "little"), dt.UTC)
        print(
            f"  {base}: block {block_hash}; header hashes to it: {hash_ok}; merkle root is the"
            f" attested message: {root_ok}; work meets its target: {work_ok};"
            f" block time {when.isoformat()}; confirmations {tip - height + 1}"
        )
        ok = ok and hash_ok and root_ok and work_ok
        names.add(block_hash)
    print(f"  both explorers name the same block: {len(names) == 1}")
    return ok and len(names) == 1, when


def main(proof: str, before: str | None = None) -> int:
    with open(proof, "rb") as fd:
        detached = DetachedTimestampFile.deserialize(StreamDeserializationContext(fd))
    found = sorted(
        {
            (a.height, msg)
            for msg, a in detached.timestamp.all_attestations()
            if isinstance(a, BitcoinBlockHeaderAttestation)
        }
    )
    if not found:
        print("no Bitcoin attestation in the proof")
        return 1
    results = []
    for height, msg in found:
        print(f"height {height}, attested merkle root {msg[::-1].hex()}")
        results.append(check(msg, height))
    verified = all(ok for ok, _ in results)
    print("ALL VERIFIED" if verified else "NOT VERIFIED")
    if before is None:
        return 0 if verified else 1
    # The earliest block bounds when the file existed. A header's time may run up to two hours
    # ahead of the network's (Bitcoin's consensus rule), so the bound is taken two hours later.
    limit = dt.datetime.fromisoformat(before.replace("Z", "+00:00"))
    height, when = min(
        ((h, w) for (h, _), (ok, w) in zip(found, results, strict=True) if ok),
        key=lambda pair: pair[1],
        default=(None, None),
    )
    early = when is not None and when + dt.timedelta(hours=2) <= limit
    print(
        f"EARLIEST block {height} at {when.isoformat() if when else None};"
        f" before {before} with two hours' tolerance: {early}"
    )
    return 0 if verified and early else 1


if __name__ == "__main__":
    # Usage: python -I btc_check.py PROOF [--before 2026-12-11T00:00:00Z]
    args = sys.argv[1:]
    bound = args[args.index("--before") + 1] if "--before" in args else None
    sys.exit(main(args[0], bound))
