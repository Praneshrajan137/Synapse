"""Check every Bitcoin attestation in an .ots proof against two independent block explorers.

For each attested height, each explorer gives the block hash at that height and the 80-byte
header. The check recomputes the header's double SHA-256 (it must equal the hash), reads the
merkle root out of the header (it must equal the attested message, byte for byte), checks the
proof of work against the header's own target, and requires both explorers to name the same
block.

A block's header time does not bound when the block existed. Its miner sets it. Consensus bounds
it from below, by the median time of the previous 11 blocks, and from above only against the clock
of the node that accepts the block: at most two hours ahead. So a block can carry a time well before
it was made (CodeRabbit's review of #142). The block being seen bounds it: each explorer's HTTP
`Date` when it served the header, a clock that is not this machine's. With `--before T` the check
passes only if every explorer served a verified block before T, so it can pass only when it runs
before T.

Usage: python -I btc_check.py PROOF [--before 2026-12-11T00:00:00Z]
"""

import datetime as dt
import email.utils
import hashlib
import sys
import urllib.request

from opentimestamps.core.notary import BitcoinBlockHeaderAttestation
from opentimestamps.core.serialize import StreamDeserializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile

EXPLORERS = ("https://mempool.space/api", "https://blockstream.info/api")


def fetch(url: str) -> tuple[str, dt.datetime | None]:
    """The response's text, and the server's HTTP Date when it sent it (None if it sent none)."""
    req = urllib.request.Request(url, headers={"User-Agent": "ots-check"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        stamp = resp.headers.get("Date")
        text = resp.read(4096).decode("ascii").strip()
    try:
        served = email.utils.parsedate_to_datetime(stamp) if stamp else None
    except (TypeError, ValueError):
        served = None
    if served is not None and served.tzinfo is None:
        served = None  # a Date with no zone cannot be placed against a UTC bound
    return text, served


def get_text(url: str) -> str:
    return fetch(url)[0]


def dsha256(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def target(bits: int) -> int:
    return (bits & 0xFFFFFF) << (8 * ((bits >> 24) - 3))


def check(msg: bytes, height: int) -> tuple[bool, dt.datetime, list[dt.datetime | None]]:
    """Whether both explorers verify the attested block; its header time; when each served it."""
    names, ok, served = set(), True, []
    for base in EXPLORERS:
        block_hash = get_text(f"{base}/block-height/{height}")
        raw, seen = fetch(f"{base}/block/{block_hash}/header")
        header = bytes.fromhex(raw)
        tip = int(get_text(f"{base}/blocks/tip/height"))
        own = dsha256(header)
        hash_ok = len(header) == 80 and own[::-1].hex() == block_hash
        root_ok = header[36:68] == msg
        work_ok = int.from_bytes(own, "little") <= target(int.from_bytes(header[72:76], "little"))
        when = dt.datetime.fromtimestamp(int.from_bytes(header[68:72], "little"), dt.UTC)
        print(
            f"  {base}: block {block_hash}; header hashes to it: {hash_ok}; merkle root is the"
            f" attested message: {root_ok}; work meets its target: {work_ok};"
            f" header time {when.isoformat()} (set by its miner);"
            f" served {seen.isoformat() if seen else 'with no Date'};"
            f" confirmations {tip - height + 1}"
        )
        ok = ok and hash_ok and root_ok and work_ok
        names.add(block_hash)
        served.append(seen)
    print(f"  both explorers name the same block: {len(names) == 1}")
    return ok and len(names) == 1, when, served


def seen_before(
    verified: list[tuple[int, list[dt.datetime | None]]], limit: dt.datetime
) -> tuple[bool, str]:
    """Whether a verified block was served by every explorer before ``limit``, and the line saying
    so. ``verified`` holds each verified block's height and the times the explorers served it."""
    bounds = [(height, max(served)) for height, served in verified if served and None not in served]
    if not bounds:
        return False, "SEEN: no verified block was served with a Date, so nothing here bounds it"
    height, seen = min(bounds, key=lambda bound: bound[1])
    early = seen < limit
    return early, (
        f"SEEN block {height} served by every explorer by {seen.isoformat()} (their HTTP Date);"
        f" before {limit.isoformat()}: {early}"
    )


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
    verified = all(ok for ok, _, _ in results)
    print("ALL VERIFIED" if verified else "NOT VERIFIED")
    good = [
        (height, when, served)
        for (height, _), (ok, when, served) in zip(found, results, strict=True)
        if ok
    ]
    if good:
        height, when, _ = min(good, key=lambda item: item[1])
        print(
            f"EARLIEST verified block {height}, header time {when.isoformat()}: set by its miner,"
            " so it does not bound when the block existed"
        )
    if before is None:
        return 0 if verified else 1
    limit = dt.datetime.fromisoformat(before.replace("Z", "+00:00"))
    early, line = seen_before([(height, served) for height, _, served in good], limit)
    print(line)
    return 0 if verified and early else 1


if __name__ == "__main__":
    # Usage: python -I btc_check.py PROOF [--before 2026-12-11T00:00:00Z]
    args = sys.argv[1:]
    bound = args[args.index("--before") + 1] if "--before" in args else None
    sys.exit(main(args[0], bound))
