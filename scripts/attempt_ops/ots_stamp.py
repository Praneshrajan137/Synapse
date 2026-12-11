"""Stamp one file with OpenTimestamps through the reference library, as `ots stamp` does.

`ots` 0.7.2 cannot start on Windows: python-bitcoinlib 0.12.2's key module loads OpenSSL with
ctypes.util.find_library, which returns None there. Stamping never needs that module, so this
follows otsclient.cmds.stamp_command and create_timestamp step for step: sha256 of the file, a
16-byte random nonce appended, sha256 again, one merkle tip, submitted to the client's four
default aggregators, kept only if at least m = 2 reply. Usage: python -I ots_stamp.py FILE
"""

import os
import sys
import threading
import time
from queue import Empty, Queue

from opentimestamps.calendar import RemoteCalendar
from opentimestamps.core.op import OpAppend, OpSHA256
from opentimestamps.core.serialize import StreamSerializationContext
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp, make_merkle_tree

AGGREGATORS = (
    "https://a.pool.opentimestamps.org",
    "https://b.pool.opentimestamps.org",
    "https://a.pool.eternitywall.com",
    "https://ots.btc.catallaxy.com",
)
M = 2
TIMEOUT_S = 10


def main(path: str) -> int:
    with open(path, "rb") as fd:
        file_timestamp = DetachedTimestampFile.from_fd(OpSHA256(), fd)
    nonce_appended = file_timestamp.timestamp.ops.add(OpAppend(os.urandom(16)))
    tip = make_merkle_tree([nonce_appended.ops.add(OpSHA256())])
    replies: Queue = Queue()

    def submit(url: str) -> None:
        try:
            replies.put((url, RemoteCalendar(url).submit(tip.msg, timeout=TIMEOUT_S)))
        except Exception as exc:  # every calendar's failure is reported, none is fatal alone
            replies.put((url, exc))

    for url in AGGREGATORS:
        threading.Thread(target=submit, args=(url,)).start()
    start = time.time()
    merged = 0
    for _ in AGGREGATORS:
        try:
            url, result = replies.get(timeout=max(0.0, TIMEOUT_S + 5 - (time.time() - start)))
        except Empty:
            continue
        if isinstance(result, Timestamp):
            tip.merge(result)
            merged += 1
            print("accepted by", url)
        else:
            print("failed at", url, "-", type(result).__name__, result)
    if merged < M:
        print(f"only {merged} calendar(s) replied; {M} needed; nothing written")
        return 1
    out = path + ".ots"
    with open(out, "xb") as fd:
        file_timestamp.serialize(StreamSerializationContext(fd))
    print("wrote", out, "at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
