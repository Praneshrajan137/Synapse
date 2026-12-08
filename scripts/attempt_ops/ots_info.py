"""Print an .ots proof as `ots info` does and check it commits to the file beside it.

Usage: python -I ots_info.py FILE FILE.ots. Exit 0 when the proof's file digest is the file's
sha256 and the proof carries at least one attestation, pending or complete.
"""

import hashlib
import sys

from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation
from opentimestamps.core.op import OpSHA256
from opentimestamps.core.serialize import StreamDeserializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile


def main(target: str, proof: str) -> int:
    with open(proof, "rb") as fd:
        detached = DetachedTimestampFile.deserialize(StreamDeserializationContext(fd))
    with open(target, "rb") as fd:
        digest = hashlib.sha256(fd.read()).digest()
    with open(proof, "rb") as fd:
        proof_hash = hashlib.sha256(fd.read()).hexdigest()
    matches = isinstance(detached.file_hash_op, OpSHA256) and detached.file_digest == digest
    attestations = list(detached.timestamp.all_attestations())
    pending = sorted(a.uri for _, a in attestations if isinstance(a, PendingAttestation))
    blocks = sorted(
        a.height for _, a in attestations if isinstance(a, BitcoinBlockHeaderAttestation)
    )
    print("File sha256 hash:", detached.file_digest.hex())
    print("matches", target, ":", matches)
    print("Timestamp:")
    print(detached.timestamp.str_tree(verbosity=0), end="")
    print("pending calendars:", pending)
    print("bitcoin block heights:", blocks)
    print("proof sha256:", proof_hash)
    return 0 if matches and (pending or blocks) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
