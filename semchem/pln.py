"""Stateless PLN Simple Truth Value (STV) propagation, revision, and §E.5/§3.5 scoring."""

from __future__ import annotations

import heapq
import math
import random
from typing import Sequence

STV = tuple[float, float]


def stv_to_counts(
    s: float,
    c: float,
    k: float = 10.0,
    c_max: float = 0.99,
) -> tuple[float, float]:
    """Convert STV (strength, confidence) to PLN positive/negative evidence counts (w+, w-)."""
    sc = max(0.0, min(1.0, float(s)))
    cc = max(0.0, min(c_max, float(c)))
    if cc <= 0.0:
        return (0.0, 0.0)
    n = k * cc / (1.0 - cc)
    return (sc * n, (1.0 - sc) * n)


def counts_to_stv(
    w_plus: float,
    w_minus: float,
    k: float = 10.0,
    c_max: float = 0.99,
) -> STV:
    """Convert PLN evidence counts (w+, w-) back to STV (strength, confidence)."""
    wp = max(0.0, float(w_plus))
    wm = max(0.0, float(w_minus))
    n = wp + wm
    if n <= 0.0:
        return (0.0, 0.0)
    s = max(0.0, min(1.0, wp / n))
    c = min(c_max, n / (n + k))
    return (s, c)


def conjunct_stvs(stvs: Sequence[STV]) -> STV:
    """Combine 1 or more premise STVs via conservative conjunction."""
    if not stvs:
        raise ValueError("conjunct_stvs requires at least one STV")
    if len(stvs) == 1:
        return stvs[0]
    s = 1.0
    c = 1.0
    for si, ci in stvs:
        s *= max(0.0, min(1.0, si))
        if ci < c:
            c = ci
    return (s, max(0.0, c))


def deduce_stv(
    premise_stvs: Sequence[STV],
    rule_stv: STV,
    hop_damp: float = 0.9,
    c_max: float = 0.99,
) -> STV:
    """Propagate premise STV(s) through an implication rule STV to obtain a candidate RHS STV."""
    s_p, c_p = conjunct_stvs(premise_stvs)
    s_r, c_r = rule_stv
    s_out = max(0.0, min(1.0, s_p * s_r))
    c_out = max(0.0, min(c_max, c_p * c_r * hop_damp))
    return (s_out, c_out)


def safe_logit(s: float, eps: float = 1e-3) -> float:
    """Clamped logit ln(s / (1 - s)) safe against s = 0.0 or s = 1.0."""
    sc = max(eps, min(1.0 - eps, float(s)))
    return math.log(sc / (1.0 - sc))


def candidate_logit_score(
    rule_stv: STV,
    premise_stvs: Sequence[STV],
    a_rule: float = 0.5,
    b_rule: float = 1.0,
    a_prem: float = 0.5,
    b_prem: float = 1.0,
    logit_eps: float = 1e-3,
) -> float:
    """Compute §3.5 Gate_C linear logit score from currently available rule & premise STV terms."""
    s_r, c_r = rule_stv
    s_p, c_p = conjunct_stvs(premise_stvs)
    return (
        a_rule * safe_logit(s_r, logit_eps)
        + b_rule * c_r
        + a_prem * safe_logit(s_p, logit_eps)
        + b_prem * c_p
    )


def softmax_select_without_replacement(
    scores: Sequence[float],
    budget: int,
    temperature: float,
    rng: random.Random,
) -> list[int]:
    """Sample up to `budget` indices without replacement under §E.5 softmax weights.

    Uses the Gumbel-Top-K trick (Yellott / Plackett-Luce / Efraimidis-Spirakis
    equivalence): maximizing `score_k / tau - ln(-ln(u_k))` for `u_k ~ U(0, 1)`
    produces the exact distribution of sequential categorical softmax sampling
    without replacement in O(N log B) time with zero exp() overflow/underflow.

    Indices are consumed in canonical order `0..len(scores)-1` from `rng`, so
    selection is strictly deterministic for a given seed and candidate order.
    """
    n = len(scores)
    if budget <= 0 or n == 0:
        return []
    if n <= budget:
        return list(range(n))
    if temperature <= 0.0:
        # Deterministic top-K fallback when temperature == 0
        top = heapq.nlargest(budget, range(n), key=lambda i: (scores[i], -i))
        return top

    inv_tau = 1.0 / temperature
    # Maintain a min-heap of size `budget` holding (gumbel_key, -idx, idx)
    # so larger gumbel_key wins and smaller idx breaks exact ties deterministically.
    heap: list[tuple[float, int, int]] = []
    for idx, sc in enumerate(scores):
        u = rng.random()
        if u < 1e-12:
            u = 1e-12
        elif u > 1.0 - 1e-12:
            u = 1.0 - 1e-12
        g_key = sc * inv_tau - math.log(-math.log(u))
        item = (g_key, -idx, idx)
        if len(heap) < budget:
            heapq.heappush(heap, item)
        elif item > heap[0]:
            heapq.heapreplace(heap, item)

    heap.sort(reverse=True)
    return [idx for _, _, idx in heap]
