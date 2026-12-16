"""Deterministic single-soup Semantic Chemistry reaction chamber (Pass 1).

Implements a synchronous tick lifecycle mirroring Appendix R of the companion
MeTTa+MORK document:
  activate -> match -> score -> select -> apply (cycle-safe PLN STV) -> log

Strict determinism guarantees:
  1. Canonical sorting on all molecule keys, rules, and candidates before RNG draws.
  2. Explicit isolated `random.Random(config.random_seed)` instance.
  3. Sorted per-derivation summation when recomputing PLN STV evidence counts.
  4. Purely logical `(tick, seq)` records in `events.jsonl` (no wall-clock timestamps),
     so identical inputs + config produce byte-for-byte identical event logs.
"""

from __future__ import annotations

import hashlib
import heapq
import json
import math
import random
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .pln import (
    STV,
    candidate_logit_score,
    deduce_stv,
    softmax_select_without_replacement,
    stv_to_counts,
)
from .space import EdgeKey, MoleculeState, ShapeARule, ShapeCRule, SpaceIndex


@dataclass(frozen=True)
class ChamberConfig:
    """Explicit, self-documenting configuration for a single-soup chamber run."""

    chamber_id: str = "CH_pilot"
    ticks: int = 15
    budget_per_tick: int = 200
    select_mode: str = "softmax"  # "softmax" | "uniform" | "topk" | "all"
    all_mode_safety_cap: int = 50000  # 0 = uncapped (only used in select_mode == "all")

    # §E.5 softmax temperature and §3.5 Gate_C linear logit weights
    temperature: float = 2.0
    a_rule: float = 0.5
    b_rule: float = 1.0
    a_prem: float = 0.5
    b_prem: float = 1.0
    logit_eps: float = 1e-3

    # PLN truth-value dynamics
    rule_tv_source: str = "intensional"  # "intensional" | "extensional"
    allow_zero_strength_rules: bool = False
    hop_damp: float = 0.9
    cycle_damp: float = 0.25
    k_lookahead: float = 10.0
    c_max: float = 0.99
    revise_food: bool = True
    min_stv_delta: float = 1e-4

    # Seeding and food replenishment
    seed_mode: str = "all"  # "all" | "disease:<name_or_id>" | "entity:<name_or_id>" | "food-sample:<N>"
    seed_hops: int = 1
    food_feed_per_tick: int = 50  # 0 = none after tick 1; N > 0 = draw N/tick; -1 = all seed food every tick

    # Optional diversity cap & RQ3 acyclic control
    max_firings_per_rule_per_tick: int = 0
    disable_cycles: bool = False

    # Determinism & output options
    random_seed: int = 42
    emit_metta_events: bool = False
    export_derived_metta: bool = True


@dataclass(slots=True)
class _Candidate:
    rule_id: str
    rule_shape: str  # "shape-a" | "shape-c"
    premise_keys: tuple[EdgeKey, ...]
    product_key: EdgeKey
    rule_tv: STV
    rule_tv_ext: STV
    premise_stvs: tuple[STV, ...]
    score: float = 0.0


@dataclass
class ChamberRunResult:
    summary: dict[str, Any]
    events_path: Path
    summary_path: Path
    derived_metta_path: Path | None
    events_metta_path: Path | None


def _round_stv(stv: STV, digits: int = 6) -> tuple[float, float]:
    return (round(stv[0], digits), round(stv[1], digits))


class ReactionChamber:
    """Single-soup deterministic reaction chamber operating over a `SpaceIndex`."""

    def __init__(self, space: SpaceIndex, config: ChamberConfig) -> None:
        self.space = space
        self.config = config
        self.rng = random.Random(config.random_seed)
        # Tracks last premise STV snapshot at which `(rule_id, premise_keys)` fired
        # so unchanged derivations do not stutter, while boosted premises re-enable cleanly.
        self._last_fired_sig: dict[tuple[str, tuple[EdgeKey, ...]], tuple[tuple[float, float], ...]] = {}
        self._deriv_first_cyclic: dict[tuple[str, tuple[EdgeKey, ...]], bool] = {}
        self._direct_parents: dict[EdgeKey, set[EdgeKey]] = defaultdict(set)
        self._cyclic_pruned_in_match: int = 0
        self._seq: int = 0

    def _would_create_cycle(self, prod_key: EdgeKey, premise_keys: tuple[EdgeKey, ...]) -> bool:
        """Return True iff deriving `prod_key` from `premise_keys` closes a directed cycle in G_mol."""
        for pk in premise_keys:
            if pk == prod_key:
                return True
        if self.space.get_molecule(prod_key) is None:
            return False
        stack: list[EdgeKey] = []
        for pk in premise_keys:
            if prod_key in self.space.molecules[pk].ancestors:
                return True
            if pk in self._direct_parents:
                stack.append(pk)
        if not stack:
            return False
        visited: set[EdgeKey] = set(stack)
        while stack:
            cur = stack.pop()
            for par in self._direct_parents.get(cur, ()):
                if par == prod_key:
                    return True
                if par not in visited and par in self._direct_parents:
                    visited.add(par)
                    stack.append(par)
        return False

    def _init_seed_pool(self) -> tuple[list[EdgeKey], list[EdgeKey], str | None]:
        """Return (tick1_frontier, recurring_food_pool, resolved_seed_entity)."""
        mode = self.config.seed_mode.strip()
        if mode == "all":
            all_food = list(self.space.food_keys)
            return all_food, all_food, None
        if mode.startswith("food-sample:"):
            n = int(mode.split(":", 1)[1])
            all_food = list(self.space.food_keys)
            if n <= 0 or n >= len(all_food):
                return all_food, all_food, None
            sample_idx = self._uniform_indices(len(all_food), n)
            sampled = sorted(all_food[i] for i in sample_idx)
            return sampled, all_food, None
        if mode.startswith("disease:"):
            target = mode.split(":", 1)[1]
            nid = self.space.resolve_entity_id(target, kind_filter="Disease")
            edges = self.space.neighborhood_food_edges(nid, hops=self.config.seed_hops)
            return edges, edges, nid
        if mode.startswith("entity:"):
            target = mode.split(":", 1)[1]
            nid = self.space.resolve_entity_id(target, kind_filter=None)
            edges = self.space.neighborhood_food_edges(nid, hops=self.config.seed_hops)
            return edges, edges, nid
        raise ValueError(
            f"Unsupported seed_mode {mode!r}; expected 'all', 'disease:<name>', "
            "'entity:<name>', or 'food-sample:<N>'."
        )

    def _uniform_indices(self, n: int, k: int) -> list[int]:
        """O(N log k) strictly deterministic uniform sample without replacement."""
        if k <= 0 or n <= 0:
            return []
        if k >= n:
            return list(range(n))
        heap: list[tuple[float, int, int]] = []
        for idx in range(n):
            u = self.rng.random()
            item = (u, -idx, idx)
            if len(heap) < k:
                heapq.heappush(heap, item)
            elif item > heap[0]:
                heapq.heapreplace(heap, item)
        heap.sort(reverse=True)
        return [idx for _, _, idx in heap]

    def _build_tick_frontier(
        self,
        tick: int,
        tick1_frontier: list[EdgeKey],
        food_pool: list[EdgeKey],
        prev_changed: list[EdgeKey],
    ) -> list[EdgeKey]:
        if tick == 1:
            return sorted(tick1_frontier)

        frontier_set: set[EdgeKey] = set(prev_changed)
        ff = self.config.food_feed_per_tick
        if ff < 0:
            frontier_set.update(food_pool)
        elif ff > 0 and food_pool:
            candidates = [ek for ek in food_pool if ek not in frontier_set]
            if candidates:
                if len(candidates) <= ff:
                    frontier_set.update(candidates)
                else:
                    idxs = self._uniform_indices(len(candidates), ff)
                    for i in idxs:
                        frontier_set.add(candidates[i])
        return sorted(frontier_set)

    def _match_candidates(self, frontier: list[EdgeKey]) -> list[_Candidate]:
        """Generate canonically ordered, stutter-filtered Shape-A and Shape-C candidates."""
        tv_src = self.config.rule_tv_source
        no_cycles = self.config.disable_cycles
        self._cyclic_pruned_in_match = 0
        candidates: list[_Candidate] = []

        # 1. Shape A lookup per active frontier edge
        for ek in frontier:
            mol = self.space.molecules[ek]
            prem_stvs = (mol.stv,)
            sig = (_round_stv(mol.stv),)
            for rule, prod in self.space.lookup_shape_a(ek):
                deriv_key = (rule.rule_id, (ek,))
                if self._last_fired_sig.get(deriv_key) == sig:
                    continue
                if no_cycles and self._would_create_cycle(prod, (ek,)):
                    self._cyclic_pruned_in_match += 1
                    continue
                candidates.append(
                    _Candidate(
                        rule_id=rule.rule_id,
                        rule_shape="shape-a",
                        premise_keys=(ek,),
                        product_key=prod,
                        rule_tv=rule.tv(tv_src),
                        rule_tv_ext=(rule.s_ext, rule.c_ext),
                        premise_stvs=prem_stvs,
                    )
                )

        # 2. Shape C semi-naive N-premise join
        for rule_c, prem_keys, prod in self.space.match_shape_c_semi_naive(frontier):
            prem_stvs = tuple(self.space.molecules[pk].stv for pk in prem_keys)
            sig = tuple(_round_stv(st) for st in prem_stvs)
            deriv_key = (rule_c.rule_id, prem_keys)
            if self._last_fired_sig.get(deriv_key) == sig:
                continue
            if no_cycles and self._would_create_cycle(prod, prem_keys):
                self._cyclic_pruned_in_match += 1
                continue
            candidates.append(
                _Candidate(
                    rule_id=rule_c.rule_id,
                    rule_shape="shape-c",
                    premise_keys=prem_keys,
                    product_key=prod,
                    rule_tv=rule_c.tv(tv_src),
                    rule_tv_ext=(rule_c.s_ext, rule_c.c_ext),
                    premise_stvs=prem_stvs,
                )
            )

        # Canonical sort BEFORE any scoring/RNG draws for cross-backend determinism
        candidates.sort(key=lambda c: (c.rule_id, c.premise_keys, c.product_key))
        return candidates

    def _score_and_select(self, candidates: list[_Candidate]) -> tuple[list[_Candidate], bool]:
        """Score candidates and select a batch according to `config.select_mode`."""
        cfg = self.config
        n = len(candidates)
        if n == 0:
            return [], False

        # Compute §3.5 Gate_C linear logit scores (also logged for analysis even in uniform/all modes)
        scores: list[float] = []
        for cand in candidates:
            sc = candidate_logit_score(
                rule_stv=cand.rule_tv,
                premise_stvs=cand.premise_stvs,
                a_rule=cfg.a_rule,
                b_rule=cfg.b_rule,
                a_prem=cfg.a_prem,
                b_prem=cfg.b_prem,
                logit_eps=cfg.logit_eps,
            )
            cand.score = sc
            scores.append(sc)

        mode = cfg.select_mode
        cap_per_rule = cfg.max_firings_per_rule_per_tick

        if mode == "all":
            truncated = False
            picked = candidates
            if cap_per_rule > 0:
                picked = self._apply_per_rule_cap(picked, len(picked), cap_per_rule)
            if cfg.all_mode_safety_cap > 0 and len(picked) > cfg.all_mode_safety_cap:
                picked = picked[: cfg.all_mode_safety_cap]
                truncated = True
            return picked, truncated

        budget = cfg.budget_per_tick
        if budget <= 0:
            return [], False

        if mode == "topk":
            if cap_per_rule <= 0:
                if n <= budget:
                    idxs = sorted(range(n), key=lambda i: (-scores[i], i))
                else:
                    idxs = heapq.nlargest(budget, range(n), key=lambda i: (scores[i], -i))
                return [candidates[i] for i in idxs], False
            order = sorted(range(n), key=lambda i: (-scores[i], i))
            return self._apply_per_rule_cap([candidates[i] for i in order], budget, cap_per_rule), False

        if mode == "uniform":
            if cap_per_rule <= 0:
                idxs = self._uniform_indices(n, budget)
                return [candidates[i] for i in idxs], False
            keys = [(self.rng.random(), -i, i) for i in range(n)]
            keys.sort(reverse=True)
            return self._apply_per_rule_cap([candidates[i] for _, _, i in keys], budget, cap_per_rule), False

        if mode == "softmax":
            if cap_per_rule <= 0:
                idxs = softmax_select_without_replacement(scores, budget, cfg.temperature, self.rng)
                return [candidates[i] for i in idxs], False
            # Gumbel-Top-K with per-rule cap
            if cfg.temperature <= 0.0:
                order = sorted(range(n), key=lambda i: (-scores[i], i))
                return self._apply_per_rule_cap([candidates[i] for i in order], budget, cap_per_rule), False
            inv_tau = 1.0 / cfg.temperature
            keys = []
            for idx, sc in enumerate(scores):
                u = self.rng.random()
                if u < 1e-12:
                    u = 1e-12
                elif u > 1.0 - 1e-12:
                    u = 1.0 - 1e-12
                g_key = sc * inv_tau - math.log(-math.log(u))
                keys.append((g_key, -idx, idx))
            keys.sort(reverse=True)
            return self._apply_per_rule_cap([candidates[i] for _, _, i in keys], budget, cap_per_rule), False

        raise ValueError(f"Unsupported select_mode: {mode!r}")

    @staticmethod
    def _apply_per_rule_cap(ordered: list[_Candidate], budget: int, cap: int) -> list[_Candidate]:
        counts: Counter[str] = Counter()
        out: list[_Candidate] = []
        for cand in ordered:
            if counts[cand.rule_id] >= cap:
                continue
            counts[cand.rule_id] += 1
            out.append(cand)
            if len(out) >= budget:
                break
        return out

    def run(
        self,
        out_dir: Path,
        kb_path: Path | None = None,
        rules_path: Path | None = None,
    ) -> ChamberRunResult:
        """Execute `config.ticks` ticks and write event log, summary, and optional derived .metta."""
        t0 = time.time()
        out_dir.mkdir(parents=True, exist_ok=True)
        events_path = out_dir / "events.jsonl"
        summary_path = out_dir / "summary.json"
        events_metta_path = (out_dir / "events.metta") if self.config.emit_metta_events else None
        derived_metta_path = (out_dir / "derived_semchem.metta") if self.config.export_derived_metta else None

        # Fail fast if output dir is read-only
        summary_path.touch()

        tick1_frontier, food_pool, resolved_seed_entity = self._init_seed_pool()
        prev_changed: list[EdgeKey] = []

        per_tick_stats: list[dict[str, Any]] = []
        totals = Counter[str]()
        firings_by_rule: Counter[str] = Counter()
        hasher = hashlib.sha256()

        cfg = self.config
        metta_fh = events_metta_path.open("w", encoding="utf-8") if events_metta_path else None
        try:
            if metta_fh is not None:
                metta_fh.write(f";; §P.1 append-only chamber event log ({cfg.chamber_id})\n")
                metta_fh.write(f"(log-chamber LOG_{cfg.chamber_id} {cfg.chamber_id})\n")
                metta_fh.write(f"(log-backend LOG_{cfg.chamber_id} python-semchem)\n")

            with events_path.open("w", encoding="utf-8") as ev_fh:
                for tick in range(1, cfg.ticks + 1):
                    frontier = self._build_tick_frontier(tick, tick1_frontier, food_pool, prev_changed)
                    if not frontier:
                        per_tick_stats.append({
                            "tick": tick,
                            "frontier_size": 0,
                            "candidates_matched": 0,
                            "cyclic_pruned": 0,
                            "firings": 0,
                            "shape_a_firings": 0,
                            "shape_c_firings": 0,
                            "new_molecules": 0,
                            "revised_molecules": 0,
                            "food_revised": 0,
                            "cyclic_feedback": 0,
                            "refires": 0,
                            "truncated_by_safety_cap": False,
                        })
                        prev_changed = []
                        continue

                    candidates = self._match_candidates(frontier)
                    selected, truncated = self._score_and_select(candidates)

                    # Apply selected candidates in canonical order using start-of-tick premise snapshots
                    selected.sort(key=lambda c: (c.rule_id, c.premise_keys, c.product_key))
                    premise_snaps: list[tuple[list[dict[str, Any]], set[EdgeKey]]] = []
                    for cand in selected:
                        reactant_records: list[dict[str, Any]] = []
                        combined_anc: set[EdgeKey] = set()
                        for pk, pst in zip(cand.premise_keys, cand.premise_stvs):
                            pmol = self.space.molecules[pk]
                            reactant_records.append({
                                "edge_id": pmol.edge_id,
                                "rel": pk[0],
                                "u": pk[1],
                                "v": pk[2],
                                "is_food": pmol.is_food,
                                "stv": [round(pst[0], 6), round(pst[1], 6)],
                            })
                            combined_anc.add(pk)
                            combined_anc.update(pmol.ancestors)
                        premise_snaps.append((reactant_records, combined_anc))

                    changed_this_tick: set[EdgeKey] = set()
                    t_firings = 0
                    t_shape_a = 0
                    t_shape_c = 0
                    t_new = 0
                    t_revised = 0
                    t_food_rev = 0
                    t_cyclic = 0
                    t_cyclic_pruned = self._cyclic_pruned_in_match
                    t_refire = 0

                    for cand, (reactant_records, combined_anc) in zip(selected, premise_snaps):
                        if cfg.disable_cycles and self._would_create_cycle(cand.product_key, cand.premise_keys):
                            t_cyclic_pruned += 1
                            continue
                        t_firings += 1
                        self._seq += 1
                        if cand.rule_shape == "shape-a":
                            t_shape_a += 1
                        else:
                            t_shape_c += 1
                        firings_by_rule[cand.rule_id] += 1

                        deriv_key = (cand.rule_id, cand.premise_keys)
                        is_refire = deriv_key in self._last_fired_sig
                        if is_refire:
                            t_refire += 1
                        self._last_fired_sig[deriv_key] = tuple(_round_stv(st) for st in cand.premise_stvs)

                        cand_stv = deduce_stv(
                            cand.premise_stvs,
                            cand.rule_tv,
                            hop_damp=cfg.hop_damp,
                            c_max=cfg.c_max,
                        )
                        cand_wp, cand_wm = stv_to_counts(
                            cand_stv[0], cand_stv[1], k=cfg.k_lookahead, c_max=cfg.c_max
                        )

                        prod_key = cand.product_key
                        is_cyclic = prod_key in combined_anc
                        if deriv_key not in self._deriv_first_cyclic:
                            self._deriv_first_cyclic[deriv_key] = is_cyclic
                        damp_as_cyclic = self._deriv_first_cyclic[deriv_key]
                        if is_cyclic:
                            t_cyclic += 1
                        if damp_as_cyclic:
                            cand_wp *= cfg.cycle_damp
                            cand_wm *= cfg.cycle_damp

                        existing = self.space.get_molecule(prod_key)
                        is_new = existing is None
                        if existing is None:
                            stv_before = None
                            mol = self.space.create_derived_molecule(prod_key, cand_stv, tick)
                            mol.derivations[deriv_key] = (cand_wp, cand_wm)
                            mol.ancestors.update(combined_anc)
                            self._direct_parents[prod_key].update(cand.premise_keys)
                            mol.recompute_stv(k=cfg.k_lookahead, c_max=cfg.c_max)
                            stv_after = mol.stv
                            delta_s = stv_after[0]
                            delta_c = stv_after[1]
                            t_new += 1
                            changed_this_tick.add(prod_key)
                        else:
                            mol = existing
                            stv_before = mol.stv
                            if mol.is_food and not cfg.revise_food:
                                stv_after = mol.stv
                                delta_s = 0.0
                                delta_c = 0.0
                            else:
                                # Replace (not add to) this derivation's entry -> zero double-counting
                                mol.derivations[deriv_key] = (cand_wp, cand_wm)
                                mol.ancestors.update(combined_anc)
                                self._direct_parents[prod_key].update(cand.premise_keys)
                                stv_after = mol.recompute_stv(k=cfg.k_lookahead, c_max=cfg.c_max)
                                delta_s = stv_after[0] - stv_before[0]
                                delta_c = stv_after[1] - stv_before[1]
                                if abs(delta_s) + abs(delta_c) >= cfg.min_stv_delta:
                                    mol.last_updated_tick = tick
                                    changed_this_tick.add(prod_key)
                                    t_revised += 1
                                    if mol.is_food:
                                        t_food_rev += 1

                        event_obj = {
                            "tick": tick,
                            "seq": self._seq,
                            "chamber": cfg.chamber_id,
                            "rule_id": cand.rule_id,
                            "rule_shape": cand.rule_shape,
                            "rule_tv": [round(cand.rule_tv[0], 6), round(cand.rule_tv[1], 6)],
                            "rule_tv_ext": [round(cand.rule_tv_ext[0], 6), round(cand.rule_tv_ext[1], 6)],
                            "score": round(cand.score, 6),
                            "reactants": reactant_records,
                            "product": {
                                "edge_id": mol.edge_id,
                                "rel": prod_key[0],
                                "u": prod_key[1],
                                "v": prod_key[2],
                                "is_food": mol.is_food,
                                "is_new": is_new,
                                "stv_before": None if stv_before is None else [round(stv_before[0], 6), round(stv_before[1], 6)],
                                "stv_after": [round(stv_after[0], 6), round(stv_after[1], 6)],
                                "delta_stv": [round(delta_s, 6), round(delta_c, 6)],
                            },
                            "is_cyclic_feedback": is_cyclic,
                            "is_refire": is_refire,
                            "catalysts": [],
                        }
                        line = json.dumps(event_obj, separators=(",", ":")) + "\n"
                        ev_fh.write(line)
                        hasher.update(line.encode("utf-8"))

                        if metta_fh is not None:
                            prems_m = " ".join(r["edge_id"] for r in reactant_records)
                            metta_fh.write(
                                f"(log-event LOG_{cfg.chamber_id} T{tick} seq {self._seq} fire "
                                f"{cand.rule_id} ({prems_m}) {mol.edge_id} "
                                f"{round(stv_after[0], 6)} {round(stv_after[1], 6)} "
                                f"{'cyclic' if is_cyclic else 'acyclic'})\n"
                            )

                    prev_changed = sorted(changed_this_tick)
                    totals["candidates_matched"] += len(candidates)
                    totals["cyclic_pruned"] += t_cyclic_pruned
                    totals["firings"] += t_firings
                    totals["shape_a_firings"] += t_shape_a
                    totals["shape_c_firings"] += t_shape_c
                    totals["new_molecules"] += t_new
                    totals["revised_molecules"] += t_revised
                    totals["food_revised"] += t_food_rev
                    totals["cyclic_feedback"] += t_cyclic
                    totals["refires"] += t_refire

                    per_tick_stats.append({
                        "tick": tick,
                        "frontier_size": len(frontier),
                        "candidates_matched": len(candidates),
                        "cyclic_pruned": t_cyclic_pruned,
                        "firings": t_firings,
                        "shape_a_firings": t_shape_a,
                        "shape_c_firings": t_shape_c,
                        "new_molecules": t_new,
                        "revised_molecules": t_revised,
                        "food_revised": t_food_rev,
                        "cyclic_feedback": t_cyclic,
                        "refires": t_refire,
                        "truncated_by_safety_cap": truncated,
                    })
        finally:
            if metta_fh is not None:
                metta_fh.close()

        derived_exported = 0
        if derived_metta_path is not None:
            derived_exported = self.space.export_derived_metta(
                derived_metta_path, include_revised_food=cfg.revise_food
            )

        derived_by_rel: Counter[str] = Counter()
        novel_treats: list[MoleculeState] = []
        for ek, mol in self.space.molecules.items():
            if not mol.is_food:
                derived_by_rel[ek[0]] += 1
                if ek[0] == "Treats":
                    novel_treats.append(mol)

        novel_treats.sort(
            key=lambda m: (-(m.stv[0] * m.stv[1]), -m.stv[0], -m.stv[1], m.key)
        )
        top_novel_treats = [
            {
                "edge_id": m.edge_id,
                "readable": self.space.format_edge_readable(m.key),
                "u": m.key[1],
                "v": m.key[2],
                "s": round(m.stv[0], 6),
                "c": round(m.stv[1], 6),
                "sc": round(m.stv[0] * m.stv[1], 6),
                "born_tick": m.born_tick,
                "num_derivations": len(m.derivations),
                "sample_rules": sorted({rid for rid, _ in m.derivations.keys()})[:5],
            }
            for m in novel_treats[:25]
        ]

        top_rules = [
            {"rule_id": rid, "firings": cnt}
            for rid, cnt in sorted(firings_by_rule.items(), key=lambda item: (-item[1], item[0]))[:15]
        ]

        summary: dict[str, Any] = {
            "kb": str(kb_path) if kb_path else None,
            "rules": str(rules_path) if rules_path else None,
            "resolved_seed_entity": (
                None
                if resolved_seed_entity is None
                else f"{resolved_seed_entity} ({self.space.node_label.get(resolved_seed_entity, '')})"
            ),
            "elapsed_sec": round(time.time() - t0, 3),
            "events_sha256": hasher.hexdigest(),
            "config": asdict(cfg),
            "load_stats": dict(self.space.load_stats),
            "totals": {
                "candidates_matched": totals["candidates_matched"],
                "cyclic_candidates_pruned": totals["cyclic_pruned"],
                "firings": totals["firings"],
                "shape_a_firings": totals["shape_a_firings"],
                "shape_c_firings": totals["shape_c_firings"],
                "new_molecules_created": totals["new_molecules"],
                "existing_molecules_revised": totals["revised_molecules"],
                "food_molecules_revised": totals["food_revised"],
                "cyclic_feedback_firings": totals["cyclic_feedback"],
                "refire_events": totals["refires"],
                "unique_rules_fired": len(firings_by_rule),
                "derived_molecules_total": sum(derived_by_rel.values()),
                "derived_by_rel": dict(sorted(derived_by_rel.items(), key=lambda item: (-item[1], item[0]))),
                "novel_treats_count": len(novel_treats),
                "derived_metta_exported": derived_exported,
            },
            "top_fired_rules": top_rules,
            "top_novel_treats": top_novel_treats,
            "per_tick": per_tick_stats,
            "outputs": {
                "events_jsonl": str(events_path),
                "summary_json": str(summary_path),
                "derived_metta": str(derived_metta_path) if derived_metta_path else None,
                "events_metta": str(events_metta_path) if events_metta_path else None,
            },
        }
        summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

        return ChamberRunResult(
            summary=summary,
            events_path=events_path,
            summary_path=summary_path,
            derived_metta_path=derived_metta_path,
            events_metta_path=events_metta_path,
        )
