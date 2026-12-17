"""Objective holdout evaluation, derivation tracing, RQ3 ablation, and PeTTaChainer runner.

Implements the leak-free 80/20 `Treats` benchmark metrics and `PeTTaChainer` parity
protocol documented in `docs/pilot_design_notes.md`:
  - 3-tier objective creativity stratification (`tier1_obvious`, `tier2_direct_2hop`,
    `tier3_distant_creative`).
  - Global and per-disease ranking metrics (`Recall`, `MRR`, `Hits@K`, `Precision@K`).
  - Event-log derivation tracing (`first_min_rule_s`, `max_bottleneck_rule_s`,
    `first_hops`, `first_seq`, and Active ACS support attribution).
  - Non-confounded RQ3 upstream feedback ablation vs. activity-matched non-ACS rule
    selection (strictly protecting all `==> Treats` conclusion rules).
  - Portable `PeTTaChainer` MeTTa benchmark generator, runner, and stdout parser for
    multi-root backward (`query-many-refs`) and open-ended forward (`forward-chain`).
"""

from __future__ import annotations

import json
import math
import os
import re
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .acs import LoggedEvent
from .pln import STV
from .space import EdgeKey, SpaceIndex

TIER_ORDER: tuple[str, ...] = (
    "tier1_obvious",
    "tier2_direct_2hop",
    "tier3_distant_creative",
)


@dataclass(frozen=True, slots=True)
class HoldoutTarget:
    """Single held-out ground-truth edge (e.g., `Treats(src_sym, dst_sym)`)."""

    relation: str
    src_sym: str
    src_label: str
    dst_sym: str
    dst_label: str
    difficulty: str
    tier: str

    @property
    def pair(self) -> tuple[str, str]:
        return (self.src_sym, self.dst_sym)

    @property
    def edge_key(self) -> EdgeKey:
        return (self.relation, self.src_sym, self.dst_sym)


def load_holdout_targets(holdout_json_path: Path) -> list[HoldoutTarget]:
    """Load stratified held-out `Treats` targets from `<slice>_holdout.json`."""
    raw = json.loads(holdout_json_path.read_text(encoding="utf-8"))
    targets: list[HoldoutTarget] = []
    for item in raw:
        diff = str(item.get("difficulty", "non-obvious"))
        default_tier = "tier1_obvious" if diff == "obvious" else "tier3_distant_creative"
        tier = str(item.get("tier", default_tier))
        targets.append(
            HoldoutTarget(
                relation=str(item.get("relation", "Treats")),
                src_sym=str(item["src_sym"]),
                src_label=str(item.get("src_label", item["src_sym"])),
                dst_sym=str(item["dst_sym"]),
                dst_label=str(item.get("dst_label", item["dst_sym"])),
                difficulty=diff,
                tier=tier,
            )
        )
    return targets


def extract_train_treats_pairs(space: SpaceIndex) -> set[tuple[str, str]]:
    """Return all `(compound_sym, disease_sym)` `Treats` pairs present in training food."""
    return {(ek[1], ek[2]) for ek in space.food_keys if ek[0] == "Treats"}


def extract_chamber_novel_treats(space: SpaceIndex) -> dict[tuple[str, str], STV]:
    """Extract all derived (non-food) `Treats(c, d) -> (s, conf)` predictions from a chamber."""
    out: dict[tuple[str, str], STV] = {}
    for ek, mol in space.molecules.items():
        if not mol.is_food and ek[0] == "Treats":
            s, c = mol.stv
            if s > 0.0 and c > 0.0:
                out[(ek[1], ek[2])] = (float(s), float(c))
    return out


def merge_novel_treats_predictions(
    pred_dicts: Iterable[Mapping[tuple[str, str], STV]],
) -> dict[tuple[str, str], STV]:
    """Merge predictions across per-disease chamber runs keeping max `(s*c, s, c)` per pair."""
    merged: dict[tuple[str, str], STV] = {}
    for pd in pred_dicts:
        for pair, stv in pd.items():
            s, c = float(stv[0]), float(stv[1])
            if s <= 0.0 or c <= 0.0:
                continue
            prev = merged.get(pair)
            if prev is None or (s * c, s, c) > (prev[0] * prev[1], prev[0], prev[1]):
                merged[pair] = (s, c)
    return merged


def evaluate_treats_predictions(
    predictions: Mapping[tuple[str, str], STV],
    holdout_targets: Sequence[HoldoutTarget],
    train_treats_pairs: set[tuple[str, str]],
    global_ks: Sequence[int] = (10, 25, 50, 100),
    per_disease_ks: Sequence[int] = (5, 10, 20),
) -> dict[str, Any]:
    """Compute overall and 3-tier recall, MRR, Hits@K, and Precision@K on novel `Treats`."""
    novel: list[tuple[tuple[str, str], float, float, float]] = []
    for (comp, dis), (raw_s, raw_c) in predictions.items():
        if (comp, dis) in train_treats_pairs:
            continue
        s = float(raw_s)
        c = float(raw_c)
        if not (math.isfinite(s) and math.isfinite(c)) or s <= 0.0 or c <= 0.0:
            continue
        novel.append(((comp, dis), s, c, s * c))

    # Deterministic canonical rank order: highest s*c, then s, then c, then lexical IDs
    novel.sort(key=lambda item: (-item[3], -item[1], -item[2], item[0][0], item[0][1]))

    global_rank_map: dict[tuple[str, str], int] = {}
    stv_map: dict[tuple[str, str], tuple[float, float, float]] = {}
    by_dis_ranked: dict[str, list[tuple[str, float, float, float]]] = defaultdict(list)

    for rank_idx, (pair, s, c, sc) in enumerate(novel, start=1):
        global_rank_map[pair] = rank_idx
        stv_map[pair] = (s, c, sc)
        by_dis_ranked[pair[1]].append((pair[0], s, c, sc))

    disease_rank_map: dict[tuple[str, str], int] = {}
    for dis, entries in by_dis_ranked.items():
        for d_rank, (comp, _s, _c, _sc) in enumerate(entries, start=1):
            disease_rank_map[(comp, dis)] = d_rank

    tiers_present = list(TIER_ORDER)
    for t in holdout_targets:
        if t.tier not in tiers_present:
            tiers_present.append(t.tier)

    tier_acc: dict[str, dict[str, Any]] = {
        tier: {
            "total": 0,
            "recovered": 0,
            "rr_sum": 0.0,
            "per_disease_hits": {k: 0 for k in per_disease_ks},
            "global_hits": {k: 0 for k in global_ks},
        }
        for tier in tiers_present
    }

    total_holdout = len(holdout_targets)
    recovered_total = 0
    rr_sum_all = 0.0
    per_dis_hits_all = {k: 0 for k in per_disease_ks}
    global_hits_all = {k: 0 for k in global_ks}
    targets_detail: list[dict[str, Any]] = []

    for t in holdout_targets:
        pair = t.pair
        tb = tier_acc[t.tier]
        tb["total"] += 1
        g_rank = global_rank_map.get(pair)
        d_rank = disease_rank_map.get(pair)
        rec = g_rank is not None and d_rank is not None
        if rec:
            assert g_rank is not None and d_rank is not None
            s, c, sc = stv_map[pair]
            recovered_total += 1
            tb["recovered"] += 1
            rr = 1.0 / d_rank
            rr_sum_all += rr
            tb["rr_sum"] += rr
            for k in per_disease_ks:
                if d_rank <= k:
                    per_dis_hits_all[k] += 1
                    tb["per_disease_hits"][k] += 1
            for k in global_ks:
                if g_rank <= k:
                    global_hits_all[k] += 1
                    tb["global_hits"][k] += 1
            stv_rec: list[float] | None = [round(s, 6), round(c, 6)]
            sc_rec: float | None = round(sc, 6)
        else:
            stv_rec = None
            sc_rec = None

        targets_detail.append(
            {
                "src_sym": t.src_sym,
                "src_label": t.src_label,
                "dst_sym": t.dst_sym,
                "dst_label": t.dst_label,
                "tier": t.tier,
                "difficulty": t.difficulty,
                "recovered": rec,
                "stv": stv_rec,
                "sc": sc_rec,
                "disease_rank": d_rank,
                "global_rank": g_rank,
            }
        )

    targets_detail.sort(
        key=lambda r: (
            not r["recovered"],
            r["tier"],
            r["disease_rank"] if r["disease_rank"] is not None else 10**9,
            r["src_sym"],
            r["dst_sym"],
        )
    )

    by_tier_out: dict[str, Any] = {}
    for tier, tb in tier_acc.items():
        tot = tb["total"]
        rec_c = tb["recovered"]
        by_tier_out[tier] = {
            "total": tot,
            "recovered": rec_c,
            "recall": round(rec_c / tot, 6) if tot > 0 else 0.0,
            "mrr": round(tb["rr_sum"] / tot, 6) if tot > 0 else 0.0,
            "mrr_recovered_only": round(tb["rr_sum"] / rec_c, 6) if rec_c > 0 else 0.0,
            "per_disease_hits": {f"hits@{k}": tb["per_disease_hits"][k] for k in per_disease_ks},
            "global_hits": {f"hits@{k}": tb["global_hits"][k] for k in global_ks},
        }

    return {
        "novel_predictions_count": len(novel),
        "holdout_total": total_holdout,
        "recovered_total": recovered_total,
        "recall_total": round(recovered_total / total_holdout, 6) if total_holdout > 0 else 0.0,
        "mrr_overall": round(rr_sum_all / total_holdout, 6) if total_holdout > 0 else 0.0,
        "mrr_recovered_only": round(rr_sum_all / recovered_total, 6) if recovered_total > 0 else 0.0,
        "per_disease_ranking": {
            f"hits@{k}": per_dis_hits_all[k] for k in per_disease_ks
        }
        | {
            f"recall@{k}": round(per_dis_hits_all[k] / total_holdout, 6) if total_holdout > 0 else 0.0
            for k in per_disease_ks
        },
        "global_ranking": {
            f"hits@{k}": global_hits_all[k] for k in global_ks
        }
        | {
            f"precision@{k}": round(global_hits_all[k] / k, 6) if k > 0 else 0.0
            for k in global_ks
        }
        | {
            f"recall@{k}": round(global_hits_all[k] / total_holdout, 6) if total_holdout > 0 else 0.0
            for k in global_ks
        },
        "by_tier": by_tier_out,
        "targets_detail": targets_detail,
    }


def trace_holdout_derivations(
    events: Sequence[LoggedEvent],
    holdout_targets: Sequence[HoldoutTarget],
    acs_report: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Trace discovery bottleneck rule STVs, hop depths, and Active ACS support per target."""
    active_acs_rules: set[str] = set()
    all_core_rules: set[str] = set()
    if acs_report is not None:
        for cand in acs_report.get("candidates", ()):
            c_rules = set(cand.get("rules", ()))
            all_core_rules.update(c_rules)
            if cand.get("is_active_acs"):
                active_acs_rules.update(c_rules)

    ordered = sorted(events, key=lambda e: (e.tick, e.seq))
    first_disc: dict[EdgeKey, dict[str, Any]] = {}
    max_bottleneck_s: dict[EdgeKey, float] = {}
    supporting_rules: dict[EdgeKey, set[str]] = defaultdict(set)
    cyclic_support: dict[EdgeKey, bool] = defaultdict(bool)

    for ev in ordered:
        # Ensure food reactants are registered with base hop=0 / bottleneck=1.0
        reactant_ready = True
        for rk, is_f in zip(ev.reactants, ev.reactant_is_food):
            if is_f:
                if rk not in first_disc:
                    first_disc[rk] = {
                        "is_food": True,
                        "first_tick": 0,
                        "first_seq": 0,
                        "hops": 0,
                        "min_rule_s": 1.0,
                        "min_rule_sc": 1.0,
                        "chain_rules": set(),
                    }
                    max_bottleneck_s[rk] = 1.0
            elif rk not in first_disc:
                reactant_ready = False

        if not reactant_ready:
            continue

        pk = ev.product_key
        r_s = float(ev.rule_tv[0])
        r_sc = float(ev.rule_tv[0]) * float(ev.rule_tv[1])

        if ev.product_is_food:
            if pk not in first_disc:
                first_disc[pk] = {
                    "is_food": True,
                    "first_tick": 0,
                    "first_seq": 0,
                    "hops": 0,
                    "min_rule_s": 1.0,
                    "min_rule_sc": 1.0,
                    "chain_rules": set(),
                }
                max_bottleneck_s[pk] = 1.0
            if ev.effectively_modified:
                supporting_rules[pk].add(ev.rule_id)
                for rk in ev.reactants:
                    supporting_rules[pk].update(supporting_rules[rk])
                if ev.is_cyclic_feedback or any(cyclic_support[rk] for rk in ev.reactants):
                    cyclic_support[pk] = True
            continue

        cand_hops = 1 + max(
            (0 if is_f else int(first_disc[rk]["hops"]))
            for rk, is_f in zip(ev.reactants, ev.reactant_is_food)
        )
        cand_min_s = min(
            [r_s]
            + [
                1.0 if is_f else float(first_disc[rk]["min_rule_s"])
                for rk, is_f in zip(ev.reactants, ev.reactant_is_food)
            ]
        )
        cand_min_sc = min(
            [r_sc]
            + [
                1.0 if is_f else float(first_disc[rk]["min_rule_sc"])
                for rk, is_f in zip(ev.reactants, ev.reactant_is_food)
            ]
        )
        cand_best_bneck = min(
            [r_s]
            + [
                1.0 if is_f else float(max_bottleneck_s[rk])
                for rk, is_f in zip(ev.reactants, ev.reactant_is_food)
            ]
        )

        if pk not in first_disc:
            chain_r: set[str] = {ev.rule_id}
            for rk, is_f in zip(ev.reactants, ev.reactant_is_food):
                if not is_f:
                    chain_r.update(first_disc[rk]["chain_rules"])
            first_disc[pk] = {
                "is_food": False,
                "first_tick": ev.tick,
                "first_seq": ev.seq,
                "hops": cand_hops,
                "min_rule_s": cand_min_s,
                "min_rule_sc": cand_min_sc,
                "chain_rules": chain_r,
            }
            max_bottleneck_s[pk] = cand_best_bneck
        else:
            if cand_best_bneck > max_bottleneck_s[pk]:
                max_bottleneck_s[pk] = cand_best_bneck

        supporting_rules[pk].add(ev.rule_id)
        for rk in ev.reactants:
            supporting_rules[pk].update(supporting_rules[rk])
        if ev.is_cyclic_feedback or any(cyclic_support[rk] for rk in ev.reactants):
            cyclic_support[pk] = True

    per_target: list[dict[str, Any]] = []
    for t in holdout_targets:
        ek = t.edge_key
        fd = first_disc.get(ek)
        if fd is None or fd.get("is_food"):
            continue
        sup = supporting_rules[ek]
        acs_overlap = sorted(sup & active_acs_rules)
        core_overlap = sorted(sup & all_core_rules)
        per_target.append(
            {
                "src_sym": t.src_sym,
                "src_label": t.src_label,
                "dst_sym": t.dst_sym,
                "dst_label": t.dst_label,
                "tier": t.tier,
                "first_tick": int(fd["first_tick"]),
                "first_seq": int(fd["first_seq"]),
                "first_hops": int(fd["hops"]),
                "first_min_rule_s": round(float(fd["min_rule_s"]), 6),
                "first_min_rule_sc": round(float(fd["min_rule_sc"]), 6),
                "max_bottleneck_rule_s": round(float(max_bottleneck_s[ek]), 6),
                "first_chain_rules": sorted(fd["chain_rules"]),
                "supporting_rules_count": len(sup),
                "touches_active_acs": len(acs_overlap) > 0,
                "active_acs_rules_used": acs_overlap,
                "touches_any_scc_core": len(core_overlap) > 0,
                "cyclic_supported": bool(cyclic_support[ek]),
            }
        )

    return summarize_target_traces(per_target)


def summarize_target_traces(per_target: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Aggregate per-target derivation trace records overall and across tiers."""

    def _agg(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        if not rows:
            return {
                "recovered_traced": 0,
                "mean_first_min_rule_s": None,
                "median_first_min_rule_s": None,
                "mean_max_bottleneck_rule_s": None,
                "mean_first_hops": None,
                "mean_first_seq": None,
                "active_acs_supported_count": 0,
                "cyclic_supported_count": 0,
            }
        f_min_s = [float(r["first_min_rule_s"]) for r in rows]
        m_bneck_s = [float(r["max_bottleneck_rule_s"]) for r in rows]
        hops = [int(r["first_hops"]) for r in rows]
        seqs = [int(r["first_seq"]) for r in rows]
        return {
            "recovered_traced": len(rows),
            "mean_first_min_rule_s": round(statistics.fmean(f_min_s), 6),
            "median_first_min_rule_s": round(float(statistics.median(f_min_s)), 6),
            "mean_max_bottleneck_rule_s": round(statistics.fmean(m_bneck_s), 6),
            "mean_first_hops": round(statistics.fmean(hops), 4),
            "mean_first_seq": round(statistics.fmean(seqs), 2),
            "active_acs_supported_count": sum(1 for r in rows if r["touches_active_acs"]),
            "cyclic_supported_count": sum(1 for r in rows if r["cyclic_supported"]),
        }

    by_tier: dict[str, Any] = {}
    for tier in TIER_ORDER:
        sub = [r for r in per_target if r["tier"] == tier]
        by_tier[tier] = _agg(sub)

    ordered_targets = sorted(
        (dict(r) for r in per_target),
        key=lambda r: (r["tier"], r["first_seq"], r["src_sym"], r["dst_sym"]),
    )
    return {
        "overall": _agg(ordered_targets),
        "by_tier": by_tier,
        "recovered_targets_trace": ordered_targets,
    }


def select_rq3_upstream_ablation_sets(
    space: SpaceIndex,
    events: Sequence[LoggedEvent],
    acs_report: Mapping[str, Any],
) -> dict[str, Any]:
    """Select non-`Treats` Active ACS upstream feedback rules + activity-matched non-ACS rules."""
    treats_rules: set[str] = set()
    for r in space.shape_a_by_id.values():
        if r.rhs[0] == "Treats":
            treats_rules.add(r.rule_id)
    for rc in space.shape_c_by_id.values():
        if rc.rhs_rel == "Treats":
            treats_rules.add(rc.rule_id)

    active_acs_rules: set[str] = set()
    all_scc_core_rules: set[str] = set()
    for cand in acs_report.get("candidates", ()):
        c_rules = set(cand.get("rules", ()))
        all_scc_core_rules.update(c_rules)
        if cand.get("is_active_acs"):
            active_acs_rules.update(c_rules)

    firings = Counter(ev.rule_id for ev in events)
    protected_treats_in_acs = sorted(active_acs_rules & treats_rules)
    acs_upstream = sorted(
        (r for r in active_acs_rules if r not in treats_rules and firings[r] > 0),
        key=lambda rid: (-firings[rid], rid),
    )

    non_acs_pool = sorted(
        r
        for r, cnt in firings.items()
        if cnt > 0 and r not in all_scc_core_rules and r not in treats_rules
    )

    used_ctrl: set[str] = set()
    matched_ctrl: list[str] = []
    pairings: list[dict[str, Any]] = []
    for r_acs in acs_upstream:
        f_acs = firings[r_acs]
        avail = [rc for rc in non_acs_pool if rc not in used_ctrl]
        if not avail:
            break
        best_ctrl = min(avail, key=lambda rc: (abs(firings[rc] - f_acs), -firings[rc], rc))
        used_ctrl.add(best_ctrl)
        matched_ctrl.append(best_ctrl)
        pairings.append(
            {
                "acs_rule": r_acs,
                "acs_firings": f_acs,
                "control_rule": best_ctrl,
                "control_firings": firings[best_ctrl],
            }
        )

    # Trim acs_upstream to len(matched_ctrl) if pool was smaller so rule counts match 1-to-1
    acs_final = sorted(p["acs_rule"] for p in pairings)
    ctrl_final = sorted(matched_ctrl)
    return {
        "protected_treats_rules_in_active_acs": protected_treats_in_acs,
        "unmatched_acs_upstream_dropped": sorted(set(acs_upstream) - set(acs_final)),
        "ablation_rule_count": len(acs_final),
        "acs_upstream_rules": acs_final,
        "matched_non_acs_rules": ctrl_final,
        "acs_upstream_total_firings": sum(firings[r] for r in acs_final),
        "matched_non_acs_total_firings": sum(firings[r] for r in ctrl_final),
        "pairings": pairings,
    }


_COMPILEADD_KB_RE = re.compile(r"^\(compileadd\s+([^\s)]+)\s+")
_TIME_LINE_RE = re.compile(r"^\(BENCH_TIME\s+([^\s)]+)\s+([0-9eE.+\-]+)\)$")
_ANS_LINE_RE = re.compile(
    r"^\(BENCH_ANS\s+(\d+)\s+([^\s)]+)\s+([^\s)]+)\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\)$"
)
_BWD_META_RE = re.compile(
    r"^\(BENCH_BWD_META\s+cum_steps\s+(\d+)\s+delta_steps\s+(\d+)\s+t0\s+([0-9eE.+\-]+)\s+"
    r"t1\s+([0-9eE.+\-]+)\s+status\s+([^\s)]+)\s+metrics\s+\((.*)\)\)$"
)
_FWD_META_RE = re.compile(
    r"^\(BENCH_FWD_META\s+cum_units\s+(\d+)\s+delta_units\s+(\d+)\s+changed_count\s+(\d+)\s+"
    r"t0\s+([0-9eE.+\-]+)\s+t1\s+([0-9eE.+\-]+)\s+metrics\s+\((.*)\)\)$"
)
_METRIC_PAIR_RE = re.compile(r"\(query-metric\s+([^\s)]+)\s+([0-9eE.+\-]+)\)")


def _extract_compileadd_exprs(metta_path: Path, kb_name: str) -> list[str]:
    exprs: list[str] = []
    for raw in metta_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("!"):
            line = line[1:].strip()
        line = _COMPILEADD_KB_RE.sub(f"(compileadd {kb_name} ", line, count=1)
        exprs.append(line)
    return exprs


def build_pettachainer_bench_metta(
    *,
    script_path: Path,
    pettachainer_metta_dir: Path,
    pc_kb_path: Path,
    pc_rules_path: Path | None,
    disease_syms: Sequence[str],
    mode: str,
    budgets: Sequence[int],
    kb_name: str = "hetionetKb",
    k_lookahead: float = 10.0,
    forward_seed_share: float = 0.5,
    forward_min_evidence: float = 1.0,
    chunk_size: int = 1500,
) -> str:
    """Generate a portable, type-safe PeTTaChainer benchmark `.metta` script."""
    if mode not in ("backward", "forward"):
        raise ValueError(f"Unsupported PeTTaChainer mode {mode!r}; expected 'backward' or 'forward'")
    if not disease_syms:
        raise ValueError("disease_syms must be non-empty")
    clean_budgets = sorted({int(b) for b in budgets if int(b) >= 0})
    if not clean_budgets:
        raise ValueError("budgets must contain at least one non-negative integer")

    script_dir = script_path.resolve().parent
    rel_metta = os.path.relpath(pettachainer_metta_dir.resolve(), script_dir).replace("\\", "/")

    kb_exprs = _extract_compileadd_exprs(pc_kb_path, kb_name)
    rule_exprs = _extract_compileadd_exprs(pc_rules_path, kb_name) if pc_rules_path is not None else []

    lines: list[str] = [
        ";; Auto-generated PeTTaChainer benchmark script for Semantic Chemistry Pilot",
        f"!(import! &self {rel_metta}/petta_chainer)",
        f"!(import! &self {rel_metta}/core/logic_configs/pln)",
        f"!(set-evidence-confidence-k {float(k_lookahead)})",
        "!(set-backward-query-metrics true)",
    ]
    if mode == "forward":
        lines.append(f"!(set-forward-seed-share {float(forward_seed_share)})")
        lines.append(f"!(set-forward-min-evidence {float(forward_min_evidence)})")

    lines.append("!(println! (BENCH_TIME compile_start (current-time)))")
    for i in range(0, len(kb_exprs), chunk_size):
        chunk = " ".join(kb_exprs[i : i + chunk_size])
        lines.append(f"!(let $_ (collapse (superpose ({chunk}))) ())")
    lines.append("!(println! (BENCH_TIME after_kb_facts (current-time)))")

    for i in range(0, len(rule_exprs), chunk_size):
        chunk = " ".join(rule_exprs[i : i + chunk_size])
        lines.append(f"!(let $_ (collapse (superpose ({chunk}))) ())")
    lines.append("!(println! (BENCH_TIME after_rules (current-time)))")

    queries = "(" + " ".join(f"(: $prf (Treats $c {d}) $tv)" for d in disease_syms) + ")"

    def _emit_row_printer(budget_tag: int) -> str:
        return (
            "      (let $_ (collapse (let $row (superpose $rows) "
            "(case $row (((query-result $_idx $ans) "
            f"(case $ans (((: $_p (Treats $comp $dis) (STV $s $c)) (println! (BENCH_ANS {budget_tag} $comp $dis $s $c))) ($_ ())))) "
            "($_ ()))))) ())"
        )

    prev = 0
    if mode == "backward":
        for target in clean_budgets:
            delta = target - prev if target > 0 else 0
            if target > 0:
                prev = target
            lines.append("!(begin-backward-query-metrics!)")
            lines.append(
                "!(let* (($t0 (current-time))\n"
                f"        ($rows (collapse (query-many-refs {delta} {kb_name} {queries})))\n"
                "        ($t1 (current-time))\n"
                "        ($_end (end-backward-query-metrics!))\n"
                "        ($m (backward-query-metrics))\n"
                "        ($st (query-run-status)))\n"
                f"   (let $_ (println! (BENCH_BWD_META cum_steps {target} delta_steps {delta} t0 $t0 t1 $t1 status $st metrics $m))\n"
                + _emit_row_printer(target)
                + "))"
            )
    else:
        first_call = True
        for target in clean_budgets:
            delta = target - prev if target > 0 else 0
            if target > 0:
                prev = target
            lines.append("!(begin-backward-query-metrics!)")
            if first_call:
                seed_bind = (
                    f"        ($seeds (collapse (match &kb ($type ({kb_name} MAIN Nil) $prf $tv) "
                    f"(if (is-ground $type) "
                    f"(if (head-is-member? $type (Implication BiImplication ForAll Exists "
                    f"ExistsJudgment ExistentialAlternatives ExistentialClaim And Or Not)) "
                    f"(empty) ($type ({kb_name} MAIN Nil) $prf $tv)) "
                    f"(empty)))))\n"
                    f"        ($changed (forward-chain {delta} {kb_name} $seeds))\n"
                )
                first_call = False
            else:
                seed_bind = f"        ($changed (forward-chain {delta} {kb_name} ()))\n"
            lines.append(
                "!(let* (($t0 (current-time))\n"
                + seed_bind
                + "        ($t1 (current-time))\n"
                "        ($_end (end-backward-query-metrics!))\n"
                "        ($m (backward-query-metrics))\n"
                f"        ($rows (collapse (query-many-refs 0 {kb_name} {queries}))))\n"
                f"   (let $_ (println! (BENCH_FWD_META cum_units {target} delta_units {delta} changed_count (size-atom $changed) t0 $t0 t1 $t1 metrics $m))\n"
                + _emit_row_printer(target)
                + "))"
            )

    content = "\n".join(lines) + "\n"
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(content, encoding="utf-8")
    return content


def parse_pettachainer_bench_stdout(stdout: str, mode: str) -> dict[str, Any]:
    """Parse `BENCH_TIME`, `BENCH_*_META`, and `BENCH_ANS` stdout lines deterministically."""
    times: dict[str, float] = {}
    meta_by_budget: dict[int, dict[str, Any]] = {}
    preds_by_budget: dict[int, dict[tuple[str, str], STV]] = defaultdict(dict)

    for raw in stdout.splitlines():
        line = raw.strip()
        if not line.startswith("(BENCH_"):
            continue
        mt = _TIME_LINE_RE.match(line)
        if mt:
            times[mt.group(1)] = float(mt.group(2))
            continue
        ma = _ANS_LINE_RE.match(line)
        if ma:
            b = int(ma.group(1))
            comp, dis = ma.group(2), ma.group(3)
            s, c = float(ma.group(4)), float(ma.group(5))
            prev = preds_by_budget[b].get((comp, dis))
            if prev is None or (s * c, s, c) > (prev[0] * prev[1], prev[0], prev[1]):
                preds_by_budget[b][(comp, dis)] = (s, c)
            continue

        mm = _BWD_META_RE.match(line) if mode == "backward" else _FWD_META_RE.match(line)
        if mm:
            if mode == "backward":
                cum_b = int(mm.group(1))
                delta_b = int(mm.group(2))
                t0, t1 = float(mm.group(3)), float(mm.group(4))
                status = mm.group(5)
                m_str = mm.group(6)
                extra: dict[str, Any] = {"status": status}
            else:
                cum_b = int(mm.group(1))
                delta_b = int(mm.group(2))
                changed_cnt = int(mm.group(3))
                t0, t1 = float(mm.group(4)), float(mm.group(5))
                m_str = mm.group(6)
                extra = {"changed_count": changed_cnt}

            d_metrics: dict[str, int | float] = {}
            for k_raw, v_raw in _METRIC_PAIR_RE.findall(m_str):
                vf = float(v_raw)
                d_metrics[k_raw.replace("-", "_")] = int(vf) if vf.is_integer() else vf

            meta_by_budget[cum_b] = {
                "budget": cum_b,
                "delta_budget": delta_b,
                "delta_wall_sec": max(0.0, t1 - t0),
                "delta_metrics": d_metrics,
                **extra,
            }

    t_cs = times.get("compile_start")
    t_kb = times.get("after_kb_facts")
    t_rl = times.get("after_rules")
    compile_timing = {
        "kb_compile_sec": round(max(0.0, t_kb - t_cs), 4) if (t_cs is not None and t_kb is not None) else None,
        "rules_compile_sec": round(max(0.0, t_rl - t_kb), 4) if (t_kb is not None and t_rl is not None) else None,
        "total_compile_sec": round(max(0.0, t_rl - t_cs), 4) if (t_cs is not None and t_rl is not None) else None,
    }

    cum_metrics: Counter[str] = Counter()
    cum_inf_sec = 0.0
    checkpoints: list[dict[str, Any]] = []
    for b in sorted(meta_by_budget.keys()):
        rec = meta_by_budget[b]
        if b > 0:
            cum_inf_sec += float(rec["delta_wall_sec"])
            for mk, mv in rec["delta_metrics"].items():
                if not mk.startswith("skeleton_"):
                    cum_metrics[mk] += mv
        snap_cum = dict(cum_metrics)
        for mk, mv in rec["delta_metrics"].items():
            if mk.startswith("skeleton_"):
                snap_cum[mk] = mv
        checkpoints.append(
            {
                **rec,
                "delta_wall_sec": round(float(rec["delta_wall_sec"]), 4),
                "cum_active_inference_sec": round(cum_inf_sec if b > 0 else float(rec["delta_wall_sec"]), 4),
                "cum_metrics": snap_cum,
                "predictions": preds_by_budget.get(b, {}),
            }
        )

    return {
        "mode": mode,
        "compile_timing": compile_timing,
        "checkpoints": checkpoints,
    }


def run_pettachainer_benchmark(
    *,
    out_dir: Path,
    pc_kb_path: Path,
    pc_rules_path: Path | None,
    disease_syms: Sequence[str],
    holdout_targets: Sequence[HoldoutTarget],
    train_treats_pairs: set[tuple[str, str]],
    mode: str,
    budgets: Sequence[int],
    kb_name: str = "hetionetKb",
    k_lookahead: float = 10.0,
    forward_seed_share: float = 0.5,
    forward_min_evidence: float = 1.0,
    swipl_bin: str = "swipl",
    petta_main: Path = Path("/home/manhin/Dev/PeTTa/src/main.pl"),
    pettachainer_metta_dir: Path = Path("/home/manhin/Dev/PeTTaChainer/pettachainer/metta"),
    load_cache_dir: Path = Path("/tmp/petta_chainer_cache_bench"),
    stack_limit: str = "8g",
    ulimit_v_kb: int = 16000000,
    timeout_sec: int = 1800,
    allow_partial_on_timeout: bool = False,
) -> dict[str, Any]:
    """Generate, execute, and evaluate a multi-checkpoint PeTTaChainer benchmark run."""
    out_dir.mkdir(parents=True, exist_ok=True)
    script_path = out_dir / f"pc_{mode}_bench.metta"
    stdout_path = out_dir / f"pc_{mode}_stdout.log"
    stderr_path = out_dir / f"pc_{mode}_stderr.log"

    build_pettachainer_bench_metta(
        script_path=script_path,
        pettachainer_metta_dir=pettachainer_metta_dir,
        pc_kb_path=pc_kb_path,
        pc_rules_path=pc_rules_path,
        disease_syms=disease_syms,
        mode=mode,
        budgets=budgets,
        kb_name=kb_name,
        k_lookahead=k_lookahead,
        forward_seed_share=forward_seed_share,
        forward_min_evidence=forward_min_evidence,
    )

    load_cache_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.pop("DISPLAY", None)
    env["PETTA_LOAD_CACHE"] = str(load_cache_dir)

    swipl_cmd = [
        swipl_bin,
        f"--stack_limit={stack_limit}",
        "-q",
        "-s",
        str(petta_main),
        "--",
        str(script_path),
        "-s",
    ]
    if ulimit_v_kb and ulimit_v_kb > 0:
        shell_str = f"ulimit -v {int(ulimit_v_kb)} && exec " + " ".join(
            subprocess.list2cmdline([a]) for a in swipl_cmd
        )
        popen_args: list[str] | str = ["bash", "-c", shell_str]
    else:
        popen_args = swipl_cmd

    t0 = time.time()
    peak_rss_mb: float | None = None
    timed_out = False
    exit_code = -1
    with stdout_path.open("w", encoding="utf-8") as f_out, stderr_path.open("w", encoding="utf-8") as f_err:
        proc = subprocess.Popen(popen_args, stdout=f_out, stderr=f_err, env=env)
        deadline = t0 + timeout_sec
        if hasattr(os, "wait4"):
            while True:
                wpid, status, rusage = os.wait4(proc.pid, os.WNOHANG)
                if wpid == proc.pid:
                    exit_code = os.waitstatus_to_exitcode(status)
                    proc.returncode = exit_code
                    peak_rss_mb = round(float(rusage.ru_maxrss) / 1024.0, 2)
                    break
                if time.time() > deadline:
                    timed_out = True
                    proc.kill()
                    _, _, rusage = os.wait4(proc.pid, 0)
                    exit_code = -9
                    proc.returncode = exit_code
                    peak_rss_mb = round(float(rusage.ru_maxrss) / 1024.0, 2)
                    break
                time.sleep(0.05)
        else:
            try:
                exit_code = proc.wait(timeout=timeout_sec)
            except subprocess.TimeoutExpired:
                timed_out = True
                proc.kill()
                proc.wait()
                exit_code = -9

    total_wall_sec = round(time.time() - t0, 3)
    stdout_text = stdout_path.read_text(encoding="utf-8", errors="replace")
    stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace")

    parsed = parse_pettachainer_bench_stdout(stdout_text, mode=mode)
    evaluated_checkpoints: list[dict[str, Any]] = []
    for cp in parsed["checkpoints"]:
        preds = cp.pop("predictions")
        ev_metrics = evaluate_treats_predictions(preds, holdout_targets, train_treats_pairs)
        evaluated_checkpoints.append(
            {
                **cp,
                "cum_row_computes": int(cp["cum_metrics"].get("row_computes", 0)),
                "holdout_eval": ev_metrics,
            }
        )

    run_status = "timed_out" if timed_out else ("ok" if exit_code == 0 else "error")
    error_msg: str | None = None
    if timed_out:
        error_msg = f"PeTTaChainer {mode} benchmark timed out after {timeout_sec}s"
    elif exit_code != 0:
        error_msg = (
            f"PeTTaChainer {mode} run failed (exit={exit_code}, rss_mb={peak_rss_mb}):\n"
            f"STDERR:\n{stderr_text[-2000:]}\nSTDOUT tail:\n{stdout_text[-1000:]}"
        )

    result = {
        "mode": mode,
        "status": run_status,
        "error": error_msg,
        "exit_code": exit_code,
        "total_wall_sec": total_wall_sec,
        "peak_rss_mb": peak_rss_mb,
        "compile_timing": parsed["compile_timing"],
        "checkpoints": evaluated_checkpoints,
        "outputs": {
            "script_metta": str(script_path),
            "stdout_log": str(stdout_path),
            "stderr_log": str(stderr_path),
        },
    }
    (out_dir / f"pc_{mode}_result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    if timed_out and not allow_partial_on_timeout:
        raise TimeoutError(error_msg)
    if exit_code != 0 and not timed_out:
        raise RuntimeError(error_msg)
    return result
