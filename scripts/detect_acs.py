#!/usr/bin/env python3
"""Run the Pass-1 domain-agnostic Event-Log ACS / RAF Detector on chamber `events.jsonl`.

Example usage:
  # Standalone analysis from events.jsonl alone
  python3 scripts/detect_acs.py --events /tmp/chamber_smoke/pln_migraine/events.jsonl

  # With optional KB + rules .metta for human-readable labels & rule formulas
  python3 scripts/detect_acs.py \\
    --events /tmp/chamber_smoke/pln_migraine/events.jsonl \\
    --kb data/hetionet/processed/pilot_6d_semchem.metta \\
    --rules data/hetionet/rules/pilot_6d_pln_minext3_L2_semchem_rules.metta

  # Also sample up to 5 minimal irreducible sub-cores (irrRAFs) inside large SCCs
  python3 scripts/detect_acs.py --events .../events.jsonl --max-irrrafs 5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from semchem import ACSDetector, ACSDetectorConfig, SpaceIndex


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Detect maxRAF, feedback SCC cores, and Active ACSs from a chamber events.jsonl log."
    )
    ap.add_argument(
        "--events",
        type=Path,
        required=True,
        help="Path to chamber events.jsonl log file.",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for acs_report.json and acs_atoms.metta (defaults to events.jsonl parent dir).",
    )
    ap.add_argument(
        "--kb",
        type=Path,
        default=None,
        help="Optional §10.1 KB .metta file (used only to render human-readable node labels).",
    )
    ap.add_argument(
        "--rules",
        type=Path,
        default=None,
        help="Optional §10.1 rules .metta file (used only to render LHS ==> RHS rule formulas).",
    )
    ap.add_argument(
        "--activity-threshold",
        type=int,
        default=2,
        help="Minimum firings per member rule across the run to label is_active_acs=True (default: 2).",
    )
    ap.add_argument(
        "--min-effective-delta",
        type=float,
        default=1e-4,
        help="Minimum |ds|+|dc| for an update to an existing edge to trigger downstream rules (default: 1e-4).",
    )
    ap.add_argument(
        "--track-tick-births",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Track [1..t] prefix births, growths, and merges over time (default: on).",
    )
    ap.add_argument(
        "--max-irrrafs",
        type=int,
        default=0,
        help="Sample up to N minimal irreducible sub-cores inside large SCCs (default: 0 = off).",
    )
    ap.add_argument(
        "--export-metta",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Export §10.1 acs_atoms.metta alongside acs_report.json (default: on).",
    )
    args = ap.parse_args()

    out_dir = args.out_dir or args.events.resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    # Fail fast before loading optional large rule files if out_dir is read-only
    (out_dir / "acs_report.json").touch()

    space: SpaceIndex | None = None
    if args.kb is not None or args.rules is not None:
        space = SpaceIndex()
        if args.kb is not None:
            space.load_kb(args.kb)
        if args.rules is not None:
            space.load_rules(args.rules, allow_zero_strength=True)

    cfg = ACSDetectorConfig(
        activity_threshold=args.activity_threshold,
        min_effective_delta=args.min_effective_delta,
        track_tick_births=args.track_tick_births,
        max_irrrafs=args.max_irrrafs,
        export_metta=args.export_metta,
    )
    detector = ACSDetector(config=cfg, space=space)
    result = detector.run(events_path=args.events, out_dir=out_dir)

    compact_candidates = [
        {
            "acs_id": c["acs_id"],
            "size": c["size"],
            "tier": c["tier"],
            "is_active_acs": c["is_active_acs"],
            "has_ground_closure": c["has_ground_closure"],
            "directly_food_bootstrapped": c["directly_food_bootstrapped"],
            "min_rule_firings": c["activity"]["min_rule_firings"],
            "total_firings": c["activity"]["total_firings"],
            "birth_tick": c["activity"]["birth_tick"],
            "last_tick": c["activity"]["last_tick"],
            "downstream_tail_size": c["downstream_tail_size"],
            "relations": c["relations"],
            "sample_rules": c["rules"][:8],
            "minimal_irrrafs": c["minimal_irrrafs"],
        }
        for c in result.report["candidates"][:10]
    ]
    summary_view = {
        "log_summary": result.report["log_summary"],
        "raf_summary": result.report["raf_summary"],
        "birth_timeline_preview": result.report["birth_timeline"][:12],
        "candidates_preview": compact_candidates,
        "outputs": result.report["outputs"],
    }
    print(json.dumps(summary_view, indent=2))


if __name__ == "__main__":
    main()
