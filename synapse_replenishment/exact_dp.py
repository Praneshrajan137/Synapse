"""Exact finite-state Bellman DP benchmark vs Broekmeulen-van Donselaar (2009) I2.

Measures how much cost headroom exists for *better control alone* (holding the
demand distribution fixed) on short-shelf-life perishable SKUs with lost sales,
FIFO issuing, Poisson or Negative Binomial demand, and integer case packs.

Daily order of events (daily analog of :func:`synapse_replenishment.env.run_tape`):

1. **Expiry.** Units with remaining shelf life ``0`` at start of day are discarded.
2. **Receipt.** Any pipeline order due today arrives with full shelf life ``m`` days.
3. **Decision.** Place order ``q`` (non-negative multiple of ``case_pack``, ``q <= max_stock``).
   - For ``lead_time_days == 0``, ``q`` arrives immediately for today's sales; the
     decision-time state is ``(x_1, ..., x_{m-1})`` and protection interval is 1 day.
   - For ``lead_time_days == 1``, the order placed yesterday has already landed in
     step 2 as ``x_m`` (so the pipeline is empty at step 3), ``q`` arrives tomorrow
     morning with full shelf life ``m``, the decision-time state is ``(x_1, ..., x_m)``,
     and the protection interval is 2 days (matching ``env.py`` with ``lead_time_hours=24``
     and daily delivery/cut-off).
4. **Sales.** Discrete demand ``D`` is served FIFO from on-hand stock. Transitions use
   exact survival probabilities ``P(D >= total)`` and lost sales use exact
   ``E[D] - E[sold]``, avoiding demand-truncation bias.
5. **Costs.** Trapezoidal holding ``0.5 * (start + end) * r * (1 - m) / 365``,
   lost sales ``(m + g) * lost``, and waste ``(1 - m) * expired_next_morning``,
   all scaled by ``price`` (exact match to ``synapse_kernel.release.objective.Weights``).

``max_stock`` bounds each age-bucket coordinate and each order ``q`` (``0 <= x_j <= max_stock``,
``0 <= q <= max_stock``), so FIFO aging never clips carryover stock and both ``DP*`` and
``I2`` share the exact same feasible action set (guaranteeing ``DP* <= I2``).
"""

from __future__ import annotations

import dataclasses
import logging
import math
import statistics
import warnings
from collections import deque
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt
from scipy import sparse
from scipy.sparse.linalg import MatrixRankWarning, spsolve
from scipy.stats import nbinom, poisson

from synapse_kernel.release.objective import PRIMARY, Weights

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "DEFAULT_I2_K_GRID",
    "DPProblemSpec",
    "DPResult",
    "dp_benchmark_summary",
    "run_dp_micro_benchmark",
    "solve_exact_dp",
]

logger = logging.getLogger(__name__)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]

#: Default BvD (2009) I2 multiplier grid: 0.25 to 4.00 inclusive in steps of 0.05.
DEFAULT_I2_K_GRID: Final[tuple[float, ...]] = tuple(round(0.25 + 0.05 * i, 2) for i in range(76))
#: Reference heuristic optimality gap cited in Farrington et al. (2025), in percent.
_FARRINGTON_REF_GAP_PCT: Final[float] = 2.5
#: Demand PMF tail target ensuring truncation_tail_prob < 1e-4 by a wide margin.
_TARGET_DEMAND_TAIL: Final[float] = 1e-6
#: Guard against accidental blow-up of memory/runtime for high-dimensional specs.
_MAX_STATE_COUNT: Final[int] = 10_000
_MAX_POST_PAIRS: Final[int] = 250_000
#: Tolerance on DP* <= I2 dominance assertion.
_DOMINANCE_TOL: Final[float] = 1e-9
#: Damping factor for lazy relative value iteration (guarantees aperiodicity).
_RVI_DAMPING: Final[float] = 0.9


@dataclasses.dataclass(frozen=True)
class DPProblemSpec:
    """Specification of a discrete-time perishable inventory MDP."""

    name: str
    shelf_life_days: int
    lead_time_days: int
    mean_demand_per_day: float
    overdispersion: float = 0.0
    case_pack: int = 1
    max_stock: int = 20
    margin: float = 0.38
    beyond: float = 0.0
    carrying: float = 0.25
    price: float = 1.0
    discount: float = 0.99
    horizon_days: int | None = None
    demand_max: int | None = None

    def __post_init__(self) -> None:
        if self.shelf_life_days not in (1, 2, 3):
            raise ValueError(f"shelf_life_days must be in (1, 2, 3), got {self.shelf_life_days}")
        if self.lead_time_days not in (0, 1):
            raise ValueError(f"lead_time_days must be in (0, 1), got {self.lead_time_days}")
        if not (math.isfinite(self.mean_demand_per_day) and self.mean_demand_per_day >= 0.0):
            raise ValueError(
                f"mean_demand_per_day must be finite and >= 0, got {self.mean_demand_per_day!r}"
            )
        if not (math.isfinite(self.overdispersion) and self.overdispersion >= 0.0):
            raise ValueError(f"overdispersion must be finite and >= 0, got {self.overdispersion!r}")
        if self.case_pack < 1:
            raise ValueError(f"case_pack must be >= 1, got {self.case_pack}")
        if self.max_stock < 0:
            raise ValueError(f"max_stock must be >= 0, got {self.max_stock}")
        if not (math.isfinite(self.price) and self.price >= 0.0):
            raise ValueError(f"price must be finite and >= 0, got {self.price!r}")
        if not (math.isfinite(self.discount) and 0.0 < self.discount <= 1.0):
            raise ValueError(f"discount must be in (0, 1], got {self.discount!r}")
        if self.horizon_days is not None and self.horizon_days < 1:
            raise ValueError(f"horizon_days must be >= 1 when set, got {self.horizon_days}")
        if self.demand_max is not None and self.demand_max < 1:
            raise ValueError(f"demand_max must be >= 1 when set, got {self.demand_max}")

    def to_weights(self) -> Weights:
        """Return economic weights matching :class:`synapse_kernel.release.objective.Weights`."""
        return Weights(margin=self.margin, beyond=self.beyond, carrying=self.carrying)


@dataclasses.dataclass(frozen=True)
class DPResult:
    """Exact comparison between Bellman-optimal ``DP*`` and tuned BvD ``I2``.

    ``i2_gap_pct`` is ``100 * (i2_cost_per_day - exact_cost_per_day) / i2_cost_per_day``
    (percentage cost reduction achievable over tuned ``I2``). Exact regret relative to
    ``DP*`` is recorded in ``notes``.
    """

    spec_name: str
    shelf_life_days: int
    lead_time_days: int
    mean_demand_per_day: float
    overdispersion: float
    case_pack: int
    state_count: int
    vi_iterations: int
    bellman_residual: float
    exact_cost_per_day: float
    i2_cost_per_day: float
    i2_best_k: float
    i2_gap_abs: float
    i2_gap_pct: float
    exact_fill_rate: float
    i2_fill_rate: float
    exact_waste_share: float
    i2_waste_share: float
    truncation_tail_prob: float
    policy_differs_share: float
    notes: str


@dataclasses.dataclass(frozen=True)
class _MDPModel:
    """Precomputed discrete-state perishable MDP arrays."""

    spec: DPProblemSpec
    states: I64
    actions: I64
    state_count: int
    n_actions: int
    n_base: int
    max_feasible_q: int
    # For lead_time == 0: cost & transitions are indexed by post-order pair (s, a_idx) -> n_states.
    # For lead_time == 1: cost, sold, waste, and P_base are indexed by state s -> n_base.
    cost_vec: F64
    sold_vec: F64
    waste_vec: F64
    p_mat: F64
    demand_tail_prob: float
    demand_max: int


@dataclasses.dataclass(frozen=True)
class _PolicyEval:
    cost_per_day: float
    fill_rate: float
    waste_share: float
    avg_cost_steady: float
    state_weights: F64
    cap_hit_prob: float


def _build_demand_pmf(spec: DPProblemSpec) -> tuple[F64, F64, int, float]:
    """Build exact discrete PMF ``P(D = d)`` and survival ``P(D >= d)`` up to ``d_max``."""
    mu = float(spec.mean_demand_per_day)
    min_d = max(1, spec.shelf_life_days * spec.max_stock + 1)
    if mu == 0.0:
        d_max = max(min_d, spec.demand_max or 1)
        pmf = np.zeros(d_max + 1, dtype=np.float64)
        pmf[0] = 1.0
        surv = np.zeros(d_max + 2, dtype=np.float64)
        surv[0] = 1.0
        return pmf, surv, d_max, 0.0

    phi = float(spec.overdispersion)
    dist: Any
    if phi == 0.0:
        dist = poisson(mu)
    else:
        r = 1.0 / phi
        p = r / (r + mu)
        dist = nbinom(r, p)

    if spec.demand_max is not None:
        d_max = max(min_d, int(spec.demand_max))
    else:
        d_max = max(min_d, int(dist.ppf(1.0 - _TARGET_DEMAND_TAIL)) + 1)

    grid = np.arange(d_max + 1, dtype=np.int64)
    pmf = np.asarray(dist.pmf(grid), dtype=np.float64)
    pmf = np.maximum(pmf, 0.0)
    tail_prob = float(max(0.0, dist.sf(d_max)))

    # Exact survival P(D >= d) derived from cumulative pmf for row-sum stability.
    cdf_prev = np.concatenate([[0.0], np.cumsum(pmf)])
    surv = np.clip(1.0 - cdf_prev, 0.0, 1.0)
    if tail_prob >= 1e-4:
        logger.warning(
            "Spec %s has demand_tail_prob=%.3e >= 1e-4 at d_max=%d",
            spec.name,
            tail_prob,
            d_max,
        )
    return pmf, surv, d_max, tail_prob


def _enumerate_grid(n_dims: int, max_val: int) -> I64:
    """Enumerate all tuples in ``{0, ..., max_val}^n_dims`` in C-order."""
    if n_dims == 0:
        return np.zeros((1, 0), dtype=np.int64)
    axes = [np.arange(max_val + 1, dtype=np.int64)] * n_dims
    mesh = np.meshgrid(*axes, indexing="ij")
    out: I64 = np.stack([m.ravel() for m in mesh], axis=1)
    return out


def _compute_batch_stats_and_transitions(
    batches: I64,
    *,
    max_stock: int,
    spec: DPProblemSpec,
    pmf: F64,
    surv: F64,
) -> tuple[F64, F64, F64, F64]:
    """Compute exact expected cost, sold, waste, and next carryover-state matrix.

    ``batches`` has shape ``(N, m)`` ordered oldest-to-freshest (remaining life ``1..m``).
    Returns ``(cost, sold, waste, p_base)`` where ``p_base`` has shape ``(N, (S+1)^(m-1))``.
    """
    n_rows, m = batches.shape
    base_size = max_stock + 1
    n_base = base_size ** (m - 1)
    totals = batches.sum(axis=1)
    max_total = int(totals.max()) if n_rows > 0 else 0
    mu = float(spec.mean_demand_per_day)

    cum_end = np.cumsum(batches, axis=1)
    exp_sold = np.zeros(n_rows, dtype=np.float64)
    exp_waste = np.zeros(n_rows, dtype=np.float64)
    p_base = np.zeros((n_rows, n_base), dtype=np.float64)
    strides = np.array([base_size ** (m - 2 - j) for j in range(m - 1)], dtype=np.int64)
    row_idx = np.arange(n_rows, dtype=np.int64)

    # Demand realizations d = 0 .. max_total - 1 (exact FIFO remainder aging).
    for d in range(max_total):
        prob = float(pmf[d])
        if prob == 0.0:
            continue
        active = totals > d
        if not bool(active.any()):
            continue
        idx = row_idx[active]
        exp_sold[idx] += d * prob
        if m == 1:
            exp_waste[idx] += np.maximum(0, batches[idx, 0] - d) * prob
            p_base[idx, 0] += prob
        else:
            rem = np.clip(cum_end[idx] - d, 0, batches[idx])
            exp_waste[idx] += rem[:, 0] * prob
            next_base = rem[:, 1:] @ strides
            np.add.at(p_base, (idx, next_base), prob)

    # Exact tail d >= totals maps deterministically to empty carryover state 0.
    tail_by_row = surv[totals]
    exp_sold += totals.astype(np.float64) * tail_by_row
    p_base[:, 0] += tail_by_row

    # Exact expected lost sales from true E[D] = mu avoids truncation bias.
    exp_lost = np.maximum(0.0, mu - exp_sold)
    exp_end = np.maximum(0.0, totals.astype(np.float64) - exp_sold)
    exp_holding = 0.5 * (totals.astype(np.float64) + exp_end)

    weights = spec.to_weights()
    hold_per_unit_day = weights.carrying * (1.0 - weights.margin) / 365.0
    cost = spec.price * (
        weights.lost_sale * exp_lost + weights.waste * exp_waste + hold_per_unit_day * exp_holding
    )
    return cost, exp_sold, exp_waste, p_base


def _build_mdp(spec: DPProblemSpec) -> _MDPModel:
    m = spec.shelf_life_days
    lead = spec.lead_time_days
    base_size = spec.max_stock + 1
    k_age = (m - 1) if lead == 0 else m
    state_count = base_size**k_age
    max_feasible_q = (spec.max_stock // spec.case_pack) * spec.case_pack
    actions = np.arange(0, max_feasible_q + 1, spec.case_pack, dtype=np.int64)
    n_actions = int(actions.shape[0])

    if state_count > _MAX_STATE_COUNT:
        raise ValueError(
            f"spec {spec.name!r} state_count={state_count} exceeds cap {_MAX_STATE_COUNT}; "
            "reduce max_stock or shelf_life_days"
        )
    if lead == 0 and state_count * n_actions > _MAX_POST_PAIRS:
        raise ValueError(
            f"spec {spec.name!r} post-order pairs={state_count * n_actions} exceeds cap "
            f"{_MAX_POST_PAIRS}"
        )

    pmf, surv, d_max, tail_prob = _build_demand_pmf(spec)
    states = _enumerate_grid(k_age, spec.max_stock)
    n_base = base_size ** (m - 1)

    if lead == 0:
        # Post-order shelf vector for every (state, action) pair in state-major order.
        s_rep = np.repeat(states, n_actions, axis=0)
        q_tile = np.tile(actions, state_count)[:, None]
        batches = np.concatenate([s_rep, q_tile], axis=1)
        cost_vec, sold_vec, waste_vec, p_mat = _compute_batch_stats_and_transitions(
            batches,
            max_stock=spec.max_stock,
            spec=spec,
            pmf=pmf,
            surv=surv,
        )
    else:
        # Decision-time state IS the post-receipt shelf vector; action q becomes x'_m tomorrow.
        cost_vec, sold_vec, waste_vec, p_mat = _compute_batch_stats_and_transitions(
            states,
            max_stock=spec.max_stock,
            spec=spec,
            pmf=pmf,
            surv=surv,
        )

    return _MDPModel(
        spec=spec,
        states=states,
        actions=actions,
        state_count=state_count,
        n_actions=n_actions,
        n_base=n_base,
        max_feasible_q=max_feasible_q,
        cost_vec=cost_vec,
        sold_vec=sold_vec,
        waste_vec=waste_vec,
        p_mat=p_mat,
        demand_tail_prob=tail_prob,
        demand_max=d_max,
    )


def _bellman_backup(model: _MDPModel, v: F64, gamma: float) -> tuple[F64, I64]:
    """Return ``(q_values.min(axis=1), argmin_action_idx)`` for one Bellman step."""
    if model.spec.lead_time_days == 0:
        ev = (model.p_mat @ v).reshape(model.state_count, model.n_actions)
        c_mat = model.cost_vec.reshape(model.state_count, model.n_actions)
        q_vals = c_mat + gamma * ev
    else:
        v_act = v.reshape(model.n_base, model.spec.max_stock + 1)[:, model.actions]
        ev = model.p_mat @ v_act
        q_vals = model.cost_vec[:, None] + gamma * ev
    best_idx = np.argmin(q_vals, axis=1).astype(np.int64)
    best_val: F64 = q_vals[np.arange(model.state_count), best_idx]
    return best_val, best_idx


def _policy_transition_and_costs(
    model: _MDPModel,
    policy_idx: I64,
) -> tuple[sparse.csr_matrix, F64, F64, F64]:
    """Extract sparse transition matrix ``P_pi`` and stage ``(cost, sold, waste)`` vectors."""
    n = model.state_count
    if model.spec.lead_time_days == 0:
        pair_idx = np.arange(n, dtype=np.int64) * model.n_actions + policy_idx
        p_csr = sparse.csr_matrix(model.p_mat[pair_idx])
        return p_csr, model.cost_vec[pair_idx], model.sold_vec[pair_idx], model.waste_vec[pair_idx]

    q_vals = model.actions[policy_idx]
    stride = model.spec.max_stock + 1
    p_base = model.p_mat
    rows_nz, base_cols = np.nonzero(p_base)
    vals = p_base[rows_nz, base_cols]
    dest_cols = base_cols * stride + q_vals[rows_nz]
    p_csr = sparse.csr_matrix((vals, (rows_nz, dest_cols)), shape=(n, n))
    return p_csr, model.cost_vec, model.sold_vec, model.waste_vec


def _reachable_states(p_csr: sparse.csr_matrix, start: int = 0) -> I64:
    """Return sorted indices of states reachable from ``start`` under ``p_csr``."""
    indptr = p_csr.indptr
    indices = p_csr.indices
    seen = np.zeros(p_csr.shape[0], dtype=np.bool_)
    seen[start] = True
    queue: deque[int] = deque([start])
    while queue:
        u = queue.popleft()
        for v in indices[indptr[u] : indptr[u + 1]]:
            vi = int(v)
            if not seen[vi]:
                seen[vi] = True
                queue.append(vi)
    out: I64 = np.nonzero(seen)[0].astype(np.int64)
    return out


def _stationary_distribution(p_csr: sparse.csr_matrix, *, mu: float) -> F64:
    """Compute exact stationary distribution supported on the class reachable from state 0."""
    n = int(p_csr.shape[0])
    if mu == 0.0:
        rho = np.zeros(n, dtype=np.float64)
        rho[0] = 1.0
        return rho

    reach = _reachable_states(p_csr, start=0)
    k = int(reach.shape[0])
    p_sub = p_csr[reach][:, reach]
    if k == 1:
        rho = np.zeros(n, dtype=np.float64)
        rho[reach[0]] = 1.0
        return rho

    # Fix rho[0] = 1 (state 0 is recurrent when mu > 0 because P(D >= total) > 0)
    # to avoid SuperLU fill-in from a dense normalization row.
    rho_sub: F64 | None = None
    try:
        m_csc = (p_sub.T - sparse.eye(k, format="csc")).tocsc()
        rhs = -m_csc[1:, 0].toarray().ravel()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", MatrixRankWarning)
            tail_sol = np.asarray(spsolve(m_csc[1:, 1:], rhs), dtype=np.float64)
        sol = np.concatenate([[1.0], tail_sol])
        if bool(np.isfinite(sol).all()) and float(sol.min()) >= -1e-9:
            sol = np.maximum(sol, 0.0)
            total = float(sol.sum())
            if total > 0.0:
                sol /= total
                resid = float(np.max(np.abs(sol @ p_sub - sol)))
                if resid < 1e-8:
                    rho_sub = sol
    except Exception:  # noqa: BLE001 - fall back to Cesaro power iteration on singular edge case
        rho_sub = None

    if rho_sub is None:
        # Lazy Cesaro power iteration guarantees convergence for periodic/reducible chains.
        cur = np.zeros(k, dtype=np.float64)
        cur[0] = 1.0
        for _ in range(50_000):
            nxt = 0.5 * cur + 0.5 * (cur @ p_sub)
            if float(np.max(np.abs(nxt - cur))) < 1e-12:
                cur = nxt
                break
            cur = nxt
        cur = np.maximum(cur, 0.0)
        cur /= float(cur.sum())
        rho_sub = cur

    rho = np.zeros(n, dtype=np.float64)
    rho[reach] = rho_sub
    return rho


def _evaluate_policy(
    model: _MDPModel,
    policy_idx: I64,
    *,
    discount: float,
    horizon_days: int | None,
) -> _PolicyEval:
    """Evaluate a stationary policy exactly (zero sampling noise)."""
    p_csr, c_vec, sold_vec, waste_vec = _policy_transition_and_costs(model, policy_idx)
    mu = float(model.spec.mean_demand_per_day)
    cap_mask = (model.actions[policy_idx] == model.max_feasible_q).astype(np.float64)

    if horizon_days is not None:
        # Forward state-distribution propagation from empty state s0 = 0.
        dist = np.zeros(model.state_count, dtype=np.float64)
        dist[0] = 1.0
        occ = np.zeros(model.state_count, dtype=np.float64)
        tot_cost = 0.0
        tot_sold = 0.0
        tot_waste = 0.0
        for _ in range(horizon_days):
            occ += dist
            tot_cost += float(dist @ c_vec)
            tot_sold += float(dist @ sold_vec)
            tot_waste += float(dist @ waste_vec)
            dist = dist @ p_csr
        weights = occ / float(horizon_days)
        tot_dem = mu * float(horizon_days)
        return _PolicyEval(
            cost_per_day=tot_cost / float(horizon_days),
            fill_rate=(tot_sold / tot_dem) if tot_dem > 0.0 else 1.0,
            waste_share=(tot_waste / tot_sold) if tot_sold > 0.0 else 0.0,
            avg_cost_steady=float(weights @ c_vec),
            state_weights=weights,
            cap_hit_prob=float(weights @ cap_mask),
        )

    rho = _stationary_distribution(p_csr, mu=mu)
    avg_cost = float(rho @ c_vec)
    avg_sold = float(rho @ sold_vec)
    avg_waste = float(rho @ waste_vec)
    fill = (avg_sold / mu) if mu > 0.0 else 1.0
    waste_sh = (avg_waste / avg_sold) if avg_sold > 0.0 else 0.0

    if discount < 1.0:
        n = model.state_count
        eye = sparse.eye(n, format="csc")
        v_pi = np.asarray(spsolve((eye - discount * p_csr).tocsc(), c_vec), dtype=np.float64)
        cost_metric = (1.0 - discount) * float(v_pi[0])
    else:
        cost_metric = avg_cost

    return _PolicyEval(
        cost_per_day=cost_metric,
        fill_rate=fill,
        waste_share=waste_sh,
        avg_cost_steady=avg_cost,
        state_weights=rho,
        cap_hit_prob=float(rho @ cap_mask),
    )


def _solve_optimal_policy(
    model: _MDPModel,
    *,
    tol: float,
    max_iter: int,
) -> tuple[I64, int, float, _PolicyEval]:
    """Solve for optimal policy via backward induction, discounted VI, or damped RVI."""
    spec = model.spec
    if spec.horizon_days is not None:
        v = np.zeros(model.state_count, dtype=np.float64)
        # Stationary policy extraction is exact when T=1; for finite T >= 1 we solve
        # non-stationary DP backwards and evaluate exact per-day cost from s0 = 0.
        pol_t: list[I64] = []
        for _ in range(spec.horizon_days):
            v, pi = _bellman_backup(model, v, 1.0)
            pol_t.append(pi)
        # Reverse to chronological order t = 0 .. T - 1.
        pol_t.reverse()
        dist = np.zeros(model.state_count, dtype=np.float64)
        dist[0] = 1.0
        occ = np.zeros(model.state_count, dtype=np.float64)
        tot_sold = 0.0
        tot_waste = 0.0
        tot_cap = 0.0
        for pi_t in pol_t:
            p_csr, _, sold_vec, waste_vec = _policy_transition_and_costs(model, pi_t)
            occ += dist
            tot_sold += float(dist @ sold_vec)
            tot_waste += float(dist @ waste_vec)
            cap_mask = (model.actions[pi_t] == model.max_feasible_q).astype(np.float64)
            tot_cap += float(dist @ cap_mask)
            dist = dist @ p_csr
        t_float = float(spec.horizon_days)
        tot_dem = float(spec.mean_demand_per_day) * t_float
        ev = _PolicyEval(
            cost_per_day=float(v[0]) / t_float,
            fill_rate=(tot_sold / tot_dem) if tot_dem > 0.0 else 1.0,
            waste_share=(tot_waste / tot_sold) if tot_sold > 0.0 else 0.0,
            avg_cost_steady=float(v[0]) / t_float,
            state_weights=occ / t_float,
            cap_hit_prob=tot_cap / t_float,
        )
        return pol_t[0], spec.horizon_days, 0.0, ev

    v = np.zeros(model.state_count, dtype=np.float64)
    gamma = float(spec.discount)
    pi = np.zeros(model.state_count, dtype=np.int64)
    resid = math.inf
    iters = 0

    if gamma < 1.0:
        for it in range(1, max_iter + 1):
            tv, pi = _bellman_backup(model, v, gamma)
            resid = float(np.max(np.abs(tv - v)))
            v = tv
            iters = it
            if resid < tol:
                break
        ev = _evaluate_policy(model, pi, discount=gamma, horizon_days=None)
        return pi, iters, resid, ev

    # Damped Relative Value Iteration (unichain exact average cost, span convergence).
    for it in range(1, max_iter + 1):
        tv, pi = _bellman_backup(model, v, 1.0)
        diff = tv - v
        resid = float(diff.max() - diff.min())
        iters = it
        if resid < tol:
            break
        v = (1.0 - _RVI_DAMPING) * v + _RVI_DAMPING * (tv - tv[0])

    # Confirm exact policy optimality with Howard policy improvement if RVI stopped early.
    if resid >= tol:
        for _ in range(50):
            p_csr, c_vec, _, _ = _policy_transition_and_costs(model, pi)
            rho = _stationary_distribution(p_csr, mu=float(spec.mean_demand_per_day))
            g = float(rho @ c_vec)
            # Solve relative value (I - P_pi) h = c_pi - g with h[0] = 0.
            n = model.state_count
            a = (sparse.eye(n, format="csc") - p_csr).tolil()
            a[0, :] = 0.0
            a[0, 0] = 1.0
            rhs = c_vec - g
            rhs[0] = 0.0
            h = np.asarray(spsolve(a.tocsc(), rhs), dtype=np.float64)
            tv, pi_new = _bellman_backup(model, h, 1.0)
            diff = tv - h
            resid = float(diff.max() - diff.min())
            iters += 1
            if bool(np.array_equal(pi_new, pi)):
                break
            pi = pi_new

    ev = _evaluate_policy(model, pi, discount=1.0, horizon_days=None)
    return pi, iters, resid, ev


def _project_nearest_pack(raw: I64, case_pack: int) -> I64:
    """Nearest non-negative case-pack rounding (ties round up; matches ``policies.py``)."""
    clamped = np.maximum(raw, 0)
    if case_pack == 1:
        return clamped
    quot = clamped // case_pack
    rem = clamped % case_pack
    out: I64 = np.where(2 * rem >= case_pack, (quot + 1) * case_pack, quot * case_pack).astype(
        np.int64
    )
    return out


def _i2_policy_indices(model: _MDPModel, k: float) -> I64:
    """Vectorized Broekmeulen-van Donselaar (2009) I2 action index for every MDP state."""
    spec = model.spec
    mu = float(spec.mean_demand_per_day)
    prot_days = float(1 + spec.lead_time_days)
    target = math.ceil(k * prot_days * mu)

    states = model.states.astype(np.float64)
    if states.shape[1] == 0:
        ip = np.zeros(model.state_count, dtype=np.float64)
        outdating = np.zeros(model.state_count, dtype=np.float64)
    else:
        ip = states.sum(axis=1)
        consumed = np.zeros(model.state_count, dtype=np.float64)
        outdating = np.zeros(model.state_count, dtype=np.float64)
        for age_idx in range(states.shape[1]):
            dem = float(age_idx + 1) * mu
            used = np.minimum(states[:, age_idx], np.maximum(0.0, dem - consumed))
            consumed = consumed + used
            outdating = outdating + (states[:, age_idx] - used)

    raw_float = np.ceil(target - ip + outdating)
    raw = np.maximum(0, raw_float).astype(np.int64)
    projected = _project_nearest_pack(raw, spec.case_pack)
    clipped = np.minimum(projected, model.max_feasible_q)
    out: I64 = (clipped // spec.case_pack).astype(np.int64)
    return out


def solve_exact_dp(
    spec: DPProblemSpec,
    *,
    k_grid: Sequence[float] = DEFAULT_I2_K_GRID,
    tol: float = 1e-9,
    max_iter: int = 20_000,
) -> DPResult:
    """Solve exact perishable MDP and compare against grid-tuned BvD (2009) ``I2``.

    Raises:
        ValueError: Invalid spec, empty ``k_grid``, or state-space cap exceeded.
        RuntimeError: If ``exact_cost_per_day > i2_cost_per_day + 1e-9`` (dominance bug).
    """
    if not k_grid:
        raise ValueError("k_grid must be non-empty")
    model = _build_mdp(spec)
    opt_pi, vi_iters, resid, opt_eval = _solve_optimal_policy(model, tol=tol, max_iter=max_iter)

    # Exact policy evaluation across k_grid on the SAME Markov chain (cached by policy vector).
    cache: dict[bytes, _PolicyEval] = {}
    best_k = float(k_grid[0])
    best_i2_pi: I64 | None = None
    best_i2_eval: _PolicyEval | None = None
    for k_raw in k_grid:
        k = float(k_raw)
        pi_k = _i2_policy_indices(model, k)
        key = pi_k.tobytes()
        ev_k = cache.get(key)
        if ev_k is None:
            ev_k = _evaluate_policy(
                model,
                pi_k,
                discount=float(spec.discount),
                horizon_days=spec.horizon_days,
            )
            cache[key] = ev_k
        if best_i2_eval is None or ev_k.cost_per_day < best_i2_eval.cost_per_day:
            best_i2_eval = ev_k
            best_i2_pi = pi_k
            best_k = k

    assert best_i2_eval is not None and best_i2_pi is not None

    if opt_eval.cost_per_day > best_i2_eval.cost_per_day + _DOMINANCE_TOL:
        raise RuntimeError(
            f"DP* dominance violated on {spec.name!r}: "
            f"exact={opt_eval.cost_per_day:.12f} > i2={best_i2_eval.cost_per_day:.12f} "
            f"(resid={resid:.3e}, iters={vi_iters})"
        )

    gap_abs = best_i2_eval.cost_per_day - opt_eval.cost_per_day
    gap_pct = (
        (gap_abs / best_i2_eval.cost_per_day * 100.0) if best_i2_eval.cost_per_day > 0 else 0.0
    )
    regret_pct = (gap_abs / opt_eval.cost_per_day * 100.0) if opt_eval.cost_per_day > 0 else 0.0

    diff_mask = (opt_pi != best_i2_pi).astype(np.float64)
    policy_differs_weighted = float(opt_eval.state_weights @ diff_mask)
    policy_differs_unweighted = float(diff_mask.mean())

    mode_label = (
        f"finite_T={spec.horizon_days}"
        if spec.horizon_days is not None
        else ("avg_cost_rvi" if spec.discount >= 1.0 else f"discounted_g={spec.discount:.3f}")
    )
    notes = (
        f"mode={mode_label}; pack_mode=nearest; d_max={model.demand_max}; "
        f"max_stock={spec.max_stock}; regret_over_dp_pct={regret_pct:.3f}%; "
        f"unweighted_diff={policy_differs_unweighted:.3f}; "
        f"dp_cap_prob={opt_eval.cap_hit_prob:.2e}; i2_cap_prob={best_i2_eval.cap_hit_prob:.2e}; "
        f"dp_steady_cost={opt_eval.avg_cost_steady:.6f}; "
        f"i2_steady_cost={best_i2_eval.avg_cost_steady:.6f}; "
        f"distinct_i2_policies={len(cache)}"
    )

    return DPResult(
        spec_name=spec.name,
        shelf_life_days=spec.shelf_life_days,
        lead_time_days=spec.lead_time_days,
        mean_demand_per_day=float(spec.mean_demand_per_day),
        overdispersion=float(spec.overdispersion),
        case_pack=spec.case_pack,
        state_count=model.state_count,
        vi_iterations=vi_iters,
        bellman_residual=resid,
        exact_cost_per_day=opt_eval.cost_per_day,
        i2_cost_per_day=best_i2_eval.cost_per_day,
        i2_best_k=best_k,
        i2_gap_abs=gap_abs,
        i2_gap_pct=gap_pct,
        exact_fill_rate=opt_eval.fill_rate,
        i2_fill_rate=best_i2_eval.fill_rate,
        exact_waste_share=opt_eval.waste_share,
        i2_waste_share=best_i2_eval.waste_share,
        truncation_tail_prob=model.demand_tail_prob,
        policy_differs_share=policy_differs_weighted,
        notes=notes,
    )


def _auto_max_stock(
    mean_demand: float,
    overdispersion: float,
    shelf_life_days: int,
    lead_time_days: int,
) -> int:
    """Choose a tractable per-age/order cap comfortably above optimal stock."""
    sd_day = math.sqrt(mean_demand + overdispersion * mean_demand * mean_demand)
    raw = math.ceil(1.8 * mean_demand + 3.0 * sd_day + 4.0)
    # Round up to a multiple of 6 so case_pack=6 aligns cleanly with the cap.
    aligned = int(math.ceil(raw / 6.0) * 6)
    if shelf_life_days == 2 and lead_time_days == 1:
        return min(max(aligned, 12), 42)
    return min(max(aligned, 12), 60)


def run_dp_micro_benchmark(
    cohort_rates: Sequence[float] | None = None,
    *,
    weights: Weights = PRIMARY,
    discount: float = 1.0,
) -> list[DPResult]:
    """Run the tractable perishable-control micro-benchmark across FRN-like SKUs.

    Covers ``mean_demand in (2, 5, 10, 15)`` (or ``cohort_rates`` if provided),
    ``(m, L) in ((1, 0), (2, 0), (1, 1), (2, 1))`` (bounding ``max_stock`` dynamically
    for fast CPU execution), ``overdispersion in (0.0, 0.15)``, and ``case_pack in (1, 6)``.
    Defaults to ``discount=1.0`` (exact undiscounted average cost matching PREREG-1).
    """
    rates = (
        tuple(float(r) for r in cohort_rates)
        if cohort_rates is not None
        else (2.0, 5.0, 10.0, 15.0)
    )
    structures: tuple[tuple[int, int], ...] = ((1, 0), (2, 0), (1, 1), (2, 1))
    overdispersions: tuple[float, ...] = (0.0, 0.15)
    case_packs: tuple[int, ...] = (1, 6)

    results: list[DPResult] = []
    for mu in rates:
        for m, lead in structures:
            for phi in overdispersions:
                max_stock = _auto_max_stock(mu, phi, m, lead)
                for pack in case_packs:
                    tag = f"m{m}_L{lead}_mu{mu:g}_phi{phi:g}_p{pack}"
                    spec = DPProblemSpec(
                        name=tag,
                        shelf_life_days=m,
                        lead_time_days=lead,
                        mean_demand_per_day=mu,
                        overdispersion=phi,
                        case_pack=pack,
                        max_stock=max_stock,
                        margin=weights.margin,
                        beyond=weights.beyond,
                        carrying=weights.carrying,
                        price=1.0,
                        discount=discount,
                    )
                    results.append(solve_exact_dp(spec))
    return results


def _slice_stats(results: Sequence[DPResult]) -> dict[str, Any]:
    gaps = [r.i2_gap_pct for r in results]
    return {
        "count": len(gaps),
        "median_gap_pct": float(statistics.median(gaps)),
        "mean_gap_pct": math.fsum(gaps) / len(gaps),
        "max_gap_pct": max(gaps),
    }


def dp_benchmark_summary(results: Sequence[DPResult]) -> dict[str, Any]:
    """Summarize exact-DP vs tuned-I2 headroom and compare to Farrington et al. (~2.5%)."""
    if not results:
        raise ValueError("results must be non-empty")

    gaps = sorted(r.i2_gap_pct for r in results)
    regrets = sorted(
        (r.i2_gap_abs / r.exact_cost_per_day * 100.0) if r.exact_cost_per_day > 0.0 else 0.0
        for r in results
    )
    p90_idx = min(len(gaps) - 1, math.ceil(0.9 * len(gaps)) - 1)
    worst = max(results, key=lambda r: r.i2_gap_pct)
    dominance_violations = sum(
        1 for r in results if r.exact_cost_per_day > r.i2_cost_per_day + _DOMINANCE_TOL
    )

    by_case_pack = {
        str(pack): _slice_stats([r for r in results if r.case_pack == pack])
        for pack in sorted({r.case_pack for r in results})
    }
    by_overdispersion = {
        f"{phi:g}": _slice_stats([r for r in results if r.overdispersion == phi])
        for phi in sorted({r.overdispersion for r in results})
    }
    by_structure = {
        f"m{m}_L{lead}": _slice_stats(
            [r for r in results if r.shelf_life_days == m and r.lead_time_days == lead]
        )
        for m, lead in sorted({(r.shelf_life_days, r.lead_time_days) for r in results})
    }

    regimes: dict[str, list[DPResult]] = {}
    for r in results:
        key = f"m{r.shelf_life_days}_L{r.lead_time_days}_phi{r.overdispersion:g}_p{r.case_pack}"
        regimes.setdefault(key, []).append(r)
    worst_regime_key, worst_regime_rows = max(
        regimes.items(),
        key=lambda item: float(statistics.median(r.i2_gap_pct for r in item[1])),
    )
    worst_regime_stats = _slice_stats(worst_regime_rows)

    med_gap = float(statistics.median(gaps))
    max_gap = gaps[-1]
    exceeds_share = sum(1 for g in gaps if g > _FARRINGTON_REF_GAP_PCT) / len(gaps)
    comparison = (
        f"Median I2 gap is {med_gap:.2f}% (max {max_gap:.2f}% in {worst.spec_name}) vs "
        f"Farrington et al. (2025) ~{_FARRINGTON_REF_GAP_PCT:.1f}% reference; "
        f"{exceeds_share:.1%} of specs exceed {_FARRINGTON_REF_GAP_PCT:.1f}%."
    )

    return {
        "count": len(results),
        "median_i2_gap_pct": med_gap,
        "mean_i2_gap_pct": math.fsum(gaps) / len(gaps),
        "min_i2_gap_pct": gaps[0],
        "p90_i2_gap_pct": gaps[p90_idx],
        "max_i2_gap_pct": max_gap,
        "median_regret_pct_over_dp": float(statistics.median(regrets)),
        "max_regret_pct_over_dp": regrets[-1],
        "max_truncation_tail_prob": max(r.truncation_tail_prob for r in results),
        "dominance_violations": dominance_violations,
        "worst_case": {
            "spec_name": worst.spec_name,
            "shelf_life_days": worst.shelf_life_days,
            "lead_time_days": worst.lead_time_days,
            "mean_demand_per_day": worst.mean_demand_per_day,
            "overdispersion": worst.overdispersion,
            "case_pack": worst.case_pack,
            "i2_gap_pct": worst.i2_gap_pct,
            "i2_gap_abs": worst.i2_gap_abs,
            "i2_best_k": worst.i2_best_k,
        },
        "worst_regime": {"regime": worst_regime_key, **worst_regime_stats},
        "by_case_pack": by_case_pack,
        "by_overdispersion": by_overdispersion,
        "by_structure": by_structure,
        "farrington_ref_gap_pct": _FARRINGTON_REF_GAP_PCT,
        "exceeds_farrington_share": exceeds_share,
        "comparison_to_farrington": comparison,
    }
