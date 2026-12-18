"""The contest's one statistic, computed once after the last day (PREREG-1 section 8).

The sealed sentence: "Its one statistic, computed once after the last day: the mean daily paired
cost difference with a 95% moving-block bootstrap interval, block 7 days, 10,000 resamples (Kunsch
1989, **recalled**), generator seeded as in section 7 from
`"synapse/prereg-1/contest-bootstrap/" || sig` with the launch round's signature."

What the sentence leaves open (PREREG-1 section 9) was fixed in truth session 8, before any contest
day existed (its record: S8-D-01 item 9 and S8-D-05), and is fixed with the contest's commit
(CONTEST-PROTOCOL.md section 2):

1. **The difference.** A day's difference is SYNAPSE's day cost minus the rule's, for days 0 to
   119: section 7's sign (``delta = J_SYNAPSE - J_incumbent``), so a negative mean favours
   SYNAPSE. Each cost is the published day record's ``cost`` (:mod:`synapse_contest.run`), so
   anyone can recompute the statistic from the published days alone.
2. **The estimate.** The differences' sequential mean, by the frozen
   :func:`synapse_kernel.proof.analysis.seq_mean`.
3. **Moving blocks** (Kunsch 1989, recalled). A resample joins ``ceil(120 / 7) = 18`` runs of 7
   consecutive days and keeps its first 120 days. Each run starts on a day drawn uniformly from 0
   to 113, so every run lies inside the contest's days.
4. **The draws.** The frozen :func:`synapse_kernel.proof.analysis.index_stream`, at the seed the
   frozen :func:`synapse_kernel.proof.analysis.bootstrap_seed` gives for :data:`LABEL` and the
   launch round's signature: one matrix of 10,000 rows of 114 draws, each uniform on 0 to 113.
   Row ``r``'s first 18 draws are resample ``r``'s starting days. So the generator is section 7's,
   ``numpy.random.Generator(PCG64(s))``, and no new code calls it.
5. **The resample means.** The frozen :func:`synapse_kernel.proof.analysis.resample_means`: each
   resample's values summed in its order, over 120.
6. **The interval.** The percentile interval: the resample means' quantiles at 0.025 and 0.975, by
   numpy's ``linear`` rule, as the frozen :func:`synapse_kernel.proof.analysis.endpoint` takes
   its quantile. Not section 7's BCa: its acceleration comes from a jackknife that leaves out one
   value at a time, which assumes independent values, and days are not independent. That is why
   the sealed text names a block bootstrap.
7. **Equal differences.** When every difference is equal, both ends are that value (section 7's
   convention).

numpy is pinned by what matters, its stream, as the frozen analysis pins its own:
:func:`assert_pinned` refuses a numpy whose resample days differ from :data:`GOLDEN_DIGEST`'s
(measured on numpy 2.4.4).
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_contest.protocol import SIGNATURE_BYTES
from synapse_contest.world import DAYS
from synapse_kernel.proof import analysis

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

__all__ = [
    "BLOCK",
    "GOLDEN_DIGEST",
    "LABEL",
    "LEVELS",
    "RESAMPLES",
    "assert_pinned",
    "compute",
    "differences",
    "resample_days",
    "stream_digest",
]

I64 = npt.NDArray[np.int64]

#: The label of the contest bootstrap's generator (PREREG-1 section 8).
LABEL: Final[bytes] = b"synapse/prereg-1/contest-bootstrap/"
#: A block's length in days (PREREG-1 section 8).
BLOCK: Final[int] = 7
#: The number of resamples (PREREG-1 section 8).
RESAMPLES: Final[int] = 10_000
#: The two-sided 95% interval's levels.
LEVELS: Final[tuple[float, float]] = (0.025, 0.975)
#: The name under which the frozen index stream draws the starting days: its one "cell".
STREAM: Final[str] = "contest"
#: The resample days at the frozen analysis's golden seed for the contest's 120 days, as
#: :func:`stream_digest` gives them (measured on numpy 2.4.4, truth session 8).
GOLDEN_DIGEST: Final[str] = "c2bdb5488e93f108aca4e99c350330433597d4118bb4c9e159c92a98b1798c50"


def resample_days(seed: int, days: int, resamples: int = RESAMPLES) -> I64:
    """Each resample's days, shape ``(resamples, days)``: runs of :data:`BLOCK` consecutive days,
    joined and cut to ``days``, the runs' first days being row ``r``'s first draws of the frozen
    stream.

    Raises:
        ValueError: ``days`` not above :data:`BLOCK` (the frozen stream needs two starting days).
    """
    if days <= BLOCK:
        raise ValueError(f"{BLOCK}-day blocks need more than {BLOCK} days, not {days}")
    starts = days - BLOCK + 1
    runs = -(-days // BLOCK)
    draws = analysis.index_stream(seed, {STREAM: starts}, cells=(STREAM,), resamples=resamples)
    first = draws[STREAM][:, :runs]
    offsets = np.arange(BLOCK, dtype=np.int64)
    joined = (first[:, :, np.newaxis] + offsets).reshape(resamples, runs * BLOCK)
    return np.ascontiguousarray(joined[:, :days])


def stream_digest(days: I64) -> str:
    """A sha256 of resample days, as little-endian 64-bit integers, row by row."""
    return hashlib.sha256(np.ascontiguousarray(days, dtype="<i8").tobytes()).hexdigest()


def assert_pinned() -> None:
    """Refuse a numpy whose resample days are not those this statistic was fixed with.

    Raises:
        RuntimeError: The golden seed's resample days have another digest.
    """
    digest = stream_digest(resample_days(analysis.GOLDEN_SEED, DAYS))
    if digest != GOLDEN_DIGEST:
        raise RuntimeError(
            f"numpy {np.__version__} draws other resample days ({digest[:16]}...) than the "
            f"contest's statistic was fixed with ({GOLDEN_DIGEST[:16]}...)"
        )


def differences(records: Sequence[Mapping[str, Any]]) -> list[float]:
    """Each day's SYNAPSE cost minus the rule's, in day order, from the day records."""
    return [
        float(record["stores"]["synapse"]["cost"]) - float(record["stores"]["rule"]["cost"])
        for record in records
    ]


def compute(values: npt.ArrayLike, signature: bytes) -> dict[str, Any]:
    """The statistic of the daily differences, with the launch round's ``signature``.

    Raises:
        ValueError: A signature that is not 48 bytes, or ``values`` that are not a finite vector
            of more than :data:`BLOCK` days.
        RuntimeError: A numpy whose stream is not the pinned one (:func:`assert_pinned`).
    """
    if len(signature) != SIGNATURE_BYTES:
        raise ValueError(f"a quicknet signature is {SIGNATURE_BYTES} bytes, not {len(signature)}")
    d = np.asarray(values, dtype=np.float64)
    if d.ndim != 1 or d.size <= BLOCK or not bool(np.all(np.isfinite(d))):
        raise ValueError(f"the differences must be a finite vector of more than {BLOCK} days")
    assert_pinned()
    seed = analysis.bootstrap_seed(signature, LABEL)
    estimate = analysis.seq_mean(d)
    if bool(np.all(d == d[0])):
        low = high = float(d[0])
    else:
        means = analysis.resample_means(d, resample_days(seed, d.size))
        low = float(np.quantile(means, LEVELS[0], method="linear"))
        high = float(np.quantile(means, LEVELS[1], method="linear"))
    return {
        "block_days": BLOCK,
        "days": int(d.size),
        "estimate": estimate,
        "high": high,
        "interval": "percentile",
        "label": LABEL.decode("ascii"),
        "level": 0.95,
        "low": low,
        "resamples": RESAMPLES,
        "seed": seed,
        "sign": "synapse minus rule",
    }
