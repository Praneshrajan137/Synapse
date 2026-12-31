"""Use-by gated markdown clearance optimization with elasticity and cannibalization."""

from __future__ import annotations

from typing import Final

MARKDOWN_TIERS: Final[tuple[float, ...]] = (0.0, 0.20, 0.40, 0.60)
DEFAULT_CANNIBAL_SHARE: Final[float] = 0.65


class FoodSafetyError(RuntimeError):
    """Raised when expired inventory (remaining use-by days <= 0) would be sold."""


def check_food_safety(remaining_days: int, qty_to_sell: int) -> None:
    """Block any attempt to sell expired stock (immutable food-safety gate)."""
    if qty_to_sell > 0 and remaining_days <= 0:
        raise FoodSafetyError(f"Refusing to sell {qty_to_sell} unit(s) with days={remaining_days}")


def allowed_markdown_tiers(remaining_days: int) -> tuple[float, ...]:
    """Return discrete markdown tiers permitted by remaining use-by days."""
    if remaining_days <= 0:
        return ()
    if remaining_days == 1:
        return MARKDOWN_TIERS
    if remaining_days == 2:
        return (0.0, 0.20, 0.40)
    return (0.0,)


def markdown_tier_allowed(tier: float, remaining_days: int) -> bool:
    return float(tier) in allowed_markdown_tiers(remaining_days)


def markdown_demand_multiplier(discount: float, elasticity: float) -> float:
    """Isoelastic demand multiplier ``(1 - d)^(-epsilon)`` for ``0 <= d < 1``."""
    d = float(discount)
    if not (0.0 <= d < 1.0):
        raise ValueError(f"discount must be in [0, 1), got {discount}")
    eps = max(0.0, float(elasticity))
    return 1.0 if (d == 0.0 or eps == 0.0) else float((1.0 - d) ** (-eps))


def expected_markdown_revenue(
    *,
    discount: float,
    expiring_qty: int,
    fresh_qty: int,
    expected_demand: float,
    unit_price: float,
    elasticity: float,
    cannibal_share: float = DEFAULT_CANNIBAL_SHARE,
    non_fifo_share: float = 0.0,
) -> float:
    """Expected tick revenue under discrete markdown tier and fresh cannibalization."""
    d, eq, fq = float(discount), max(0, int(expiring_qty)), max(0, int(fresh_qty))
    dem, price = max(0.0, float(expected_demand)), max(0.0, float(unit_price))
    cs, nf = min(max(cannibal_share, 0.0), 1.0), min(max(non_fifo_share, 0.0), 1.0)
    if dem <= 0.0 or price <= 0.0 or eq + fq <= 0:
        return 0.0
    if d == 0.0:
        f1 = min(float(fq), dem * nf)
        e1 = min(float(eq), dem - f1)
        f2 = min(float(fq) - f1, dem - f1 - e1)
        return (f1 + e1 + f2) * price
    cannib = min(float(eq), dem * cs)
    extra = min(float(eq) - cannib, dem * (markdown_demand_multiplier(d, elasticity) - 1.0))
    rem_d, rem_e = max(0.0, dem - cannib), max(0.0, float(eq) - cannib - extra)
    f1 = min(float(fq), rem_d * nf)
    fe = min(rem_e, rem_d - f1)
    f2 = min(float(fq) - f1, rem_d - f1 - fe)
    return (cannib + extra) * price * (1.0 - d) + (f1 + fe + f2) * price


def choose_markdown_tier(
    *,
    remaining_days: int,
    expiring_qty: int,
    fresh_qty: int,
    expected_demand: float,
    unit_price: float,
    elasticity: float,
    cannibal_share: float = DEFAULT_CANNIBAL_SHARE,
    non_fifo_share: float = 0.0,
) -> float:
    """Select the revenue-maximizing allowed markdown tier (refuses ``>0`` when unprofitable)."""
    if remaining_days <= 0 or expiring_qty <= 0 or expected_demand <= 0.0:
        return 0.0
    best_t = 0.0
    def _rev(t: float) -> float:
        return expected_markdown_revenue(
            discount=t, expiring_qty=expiring_qty, fresh_qty=fresh_qty,
            expected_demand=expected_demand, unit_price=unit_price, elasticity=elasticity,
            cannibal_share=cannibal_share, non_fifo_share=non_fifo_share)

    best_r = _rev(0.0)
    for tier in allowed_markdown_tiers(remaining_days):
        if tier == 0.0:
            continue
        rev = _rev(tier)
        if rev > best_r + 1e-6:
            best_r, best_t = rev, tier
    return best_t
