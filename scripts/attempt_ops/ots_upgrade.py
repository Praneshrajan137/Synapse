"""Upgrade an .ots proof through the opentimestamps library, as `ots upgrade` does (E-TP-09).

`ots` 0.7.2 does not start on Windows (python-bitcoinlib's key module), and upgrading never needs
it. This follows otsclient's upgrade: walk the proof's tree; for every pending attestation whose
calendar is one of the four whitelisted ones, ask that calendar for the timestamp of the commitment
it holds, and merge the answer into that node. Pending attestations are kept, as the client keeps
them. The proof is rewritten only if something changed, and only after checking it still commits to
the file.

Usage: python -I ots_upgrade.py FILE FILE.ots   (FILE as git stores it: LF line endings)
"""

import hashlib
import sys
from collections.abc import Iterator

from opentimestamps.calendar import RemoteCalendar
from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
from opentimestamps.core.op import OpSHA256
from opentimestamps.core.serialize import (
    BytesSerializationContext,
    StreamDeserializationContext,
)
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp

#: The calendars the stamp was submitted to (session 6's ots_stamp.py), and the only ones asked.
WHITELIST = (
    "https://alice.btc.calendar.opentimestamps.org",
    "https://bob.btc.calendar.opentimestamps.org",
    "https://finney.calendar.eternitywall.com",
    "https://btc.calendar.catallaxy.com",
)


def walk(stamp: Timestamp) -> Iterator[Timestamp]:
    yield stamp
    for child in stamp.ops.values():
        yield from walk(child)


def blocks(detached: DetachedTimestampFile) -> list[int]:
    return sorted(
        {
            a.height
            for _, a in detached.timestamp.all_attestations()
            if isinstance(a, BitcoinBlockHeaderAttestation)
        }
    )


def main(target: str, proof: str) -> int:
    with open(target, "rb") as fd:
        digest = hashlib.sha256(fd.read()).digest()
    with open(proof, "rb") as fd:
        detached = DetachedTimestampFile.deserialize(StreamDeserializationContext(fd))
    if not (isinstance(detached.file_hash_op, OpSHA256) and detached.file_digest == digest):
        print("the proof does not commit to", target)
        return 1
    before = blocks(detached)
    print("bitcoin blocks before:", before)
    changed = False
    for stamp in list(walk(detached.timestamp)):
        for attestation in list(stamp.attestations):
            if not isinstance(attestation, PendingAttestation):
                continue
            uri = attestation.uri.rstrip("/")
            if uri not in WHITELIST:
                print("skipped, not whitelisted:", uri)
                continue
            try:
                upgraded = RemoteCalendar(uri).get_timestamp(stamp.msg, timeout=30)
            except Exception as error:  # noqa: BLE001 - a calendar's answer, reported per calendar
                print(f"{uri}: no upgrade yet ({type(error).__name__}: {error})")
                continue
            got = sorted(
                a.height
                for _, a in upgraded.all_attestations()
                if isinstance(a, BitcoinBlockHeaderAttestation)
            )
            print(f"{uri}: answered, bitcoin blocks {got}")
            if got:
                stamp.merge(upgraded)
                changed = True
    after = blocks(detached)
    print("bitcoin blocks after:", after)
    if not changed:
        print("unchanged; nothing written")
        return 2
    if detached.file_digest != digest:
        print("refusing to write: the proof no longer commits to", target)
        return 1
    ctx = BytesSerializationContext()
    detached.serialize(ctx)
    data = ctx.getbytes()
    with open(proof, "wb") as fd:
        fd.write(data)
    print("written", proof, len(data), "bytes, sha256", hashlib.sha256(data).hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
