"""Semantic Chemistry single-soup reaction chamber package.

Provides a backend-neutral, strictly deterministic Pass-1 implementation of the
Semantic Chemistry reaction chamber over §10.1 MeTTa KBs and mined PLN rules.
"""

from .acs import (
    ACSDetectionResult,
    ACSDetector,
    ACSDetectorConfig,
    LoggedEvent,
    build_time_ordered_rule_triggers,
    compute_maxraf_fixpoint,
    food_closure_events,
    load_events_jsonl,
    tarjan_nontrivial_sccs,
)
from .chamber import ChamberConfig, ChamberRunResult, ReactionChamber
from .eval import (
    TIER_ORDER,
    HoldoutTarget,
    build_pettachainer_bench_metta,
    evaluate_treats_predictions,
    extract_chamber_novel_treats,
    extract_train_treats_pairs,
    load_holdout_targets,
    merge_novel_treats_predictions,
    parse_pettachainer_bench_stdout,
    run_pettachainer_benchmark,
    select_rq3_upstream_ablation_sets,
    summarize_target_traces,
    trace_holdout_derivations,
)
from .pln import (
    STV,
    candidate_logit_score,
    conjunct_stvs,
    counts_to_stv,
    deduce_stv,
    safe_logit,
    softmax_select_without_replacement,
    stv_to_counts,
)
from .space import EdgeKey, MoleculeState, ShapeAPattern, ShapeARule, ShapeCPremise, ShapeCRule, SpaceIndex

__all__ = [
    "STV",
    "EdgeKey",
    "ShapeAPattern",
    "ShapeARule",
    "ShapeCPremise",
    "ShapeCRule",
    "MoleculeState",
    "SpaceIndex",
    "ChamberConfig",
    "ChamberRunResult",
    "ReactionChamber",
    "ACSDetectorConfig",
    "ACSDetectionResult",
    "ACSDetector",
    "LoggedEvent",
    "load_events_jsonl",
    "tarjan_nontrivial_sccs",
    "food_closure_events",
    "build_time_ordered_rule_triggers",
    "compute_maxraf_fixpoint",
    "stv_to_counts",
    "counts_to_stv",
    "conjunct_stvs",
    "deduce_stv",
    "safe_logit",
    "candidate_logit_score",
    "softmax_select_without_replacement",
    "TIER_ORDER",
    "HoldoutTarget",
    "load_holdout_targets",
    "extract_train_treats_pairs",
    "extract_chamber_novel_treats",
    "merge_novel_treats_predictions",
    "evaluate_treats_predictions",
    "trace_holdout_derivations",
    "summarize_target_traces",
    "select_rq3_upstream_ablation_sets",
    "build_pettachainer_bench_metta",
    "parse_pettachainer_bench_stdout",
    "run_pettachainer_benchmark",
]
