"""The public contest (PREREG-1 section 8; CONTEST-PROTOCOL.md), written in truth session 8.

Two identical simulated stores, the contest's incumbent (freeze W's ``contest_incumbent``, I2-P)
and SYNAPSE (freeze C's composition with W's parameters), run cell N's frozen world for 120
simulated days, with shocks of all three types arriving as Poisson processes, from one seed the
protocol derives from a drand round and the commit that runs the contest. Each day's results are
revealed as canonical JSON with a chained digest that anyone can recompute.

* :mod:`synapse_contest.protocol`: the seed (protocol section 3) and the digest chain (section 4);
* :mod:`synapse_contest.world`: the contest's scenario, drawn entirely before any store acts;
* :mod:`synapse_contest.engine`: the frozen engine's hourly physics, with day-by-day accounting and
  any number of shocks, proven equal to ``synapse_kernel.release.engine.run`` on the release
  world's scenarios (``tests/contest/test_engine.py``);
* :mod:`synapse_contest.run`: both stores, day by day, and the reveal;
* :mod:`synapse_contest.statistic`: the one statistic, computed once after the last day;
* :mod:`synapse_contest.launch`: the command, started isolated after the round is verified.

The implementation is not sealed (PREREG-1 section 9). Each choice the sealed texts leave open is
stated where it is made, and those statements are the record of it: the scenario in
:mod:`synapse_contest.world`'s docstring, a day's record in :mod:`synapse_contest.run`'s, and the
statistic in :mod:`synapse_contest.statistic`'s. All are fixed when the contest's commit is
published, at least 72 hours before launch (protocol section 2, truth session 12); truth session
8's record dates each (S8-D-01). Nothing here changes the frozen kernel, and
``tests/kernel/test_exactness_closure.py`` holds this package, with no allowlist, to the kernel's
exactness rules. ``tests/contest/test_sealed_outputs.py`` holds it to every output the sealed
texts name.
"""
