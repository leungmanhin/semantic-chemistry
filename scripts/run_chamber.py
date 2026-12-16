#!/usr/bin/env python3
"""Run the Pass-1 Semantic Chemistry single-soup reaction chamber over §10.1 KB + rules.

Example runs:
  # Default softmax chamber on pilot-6d (PLN min-ext=3, 15 ticks, 200 firings/tick)
  python3 scripts/run_chamber.py

  # Focused migraine 2-hop seed with uniform sampling
  python3 scripts/run_chamber.py --seed-mode disease:migraine --seed-hops 2 --select-mode uniform

  # Raw unweighted min-ext=1 ruleset comparison
  python3 scripts/run_chamber.py --rules data/hetionet/rules/pilot_6d_unweighted_minext1_L2_semchem_rules.metta

  # Ablation test disabling specific rule IDs
  python3 scripts/run_chamber.py --disable-rules R_C_1,R_C_5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure repo root is on sys.path when invoked as `python3 scripts/run_chamber.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from semchem import ChamberConfig, ReactionChamber, SpaceIndex


def parse_food_feed(val: str) -> int:
    s = val.strip().lower()
    if s == "all":
        return -1
    return int(s)


def load_disabled_rules(inline: str | None, file_path: Path | None) -> set[str]:
    disabled: set[str] = set()
    if inline:
        for tok in inline.split(","):
            t = tok.strip()
            if t:
                disabled.add(t)
    if file_path is not None:
        for raw in file_path.read_text(encoding="utf-8").splitlines():
            t = raw.strip()
            if t and not t.startswith("#") and not t.startswith(";"):
                disabled.add(t)
    return disabled


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Run the deterministic Semantic Chemistry single-soup reaction chamber."
    )
    ap.add_argument(
        "--kb",
        type=Path,
        default=Path("data/hetionet/processed/pilot_6d_semchem.metta"),
        help="Path to §10.1 base KB .metta file (Food Set F).",
    )
    ap.add_argument(
        "--rules",
        type=Path,
        default=Path("data/hetionet/rules/pilot_6d_pln_minext3_L2_semchem_rules.metta"),
        help="Path to §10.1 mined rules .metta file.",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory (auto-named under data/hetionet/runs/ if omitted).",
    )
    ap.add_argument("--tag", default=None, help="Optional run folder name under data/hetionet/runs/.")
    ap.add_argument("--chamber-id", default="CH_pilot")

    # Core loop & selection knobs
    ap.add_argument("--ticks", type=int, default=15)
    ap.add_argument("--budget-per-tick", type=int, default=200)
    ap.add_argument(
        "--select-mode",
        choices=("softmax", "uniform", "topk", "all"),
        default="softmax",
        help="Candidate selection mode per tick (default: softmax).",
    )
    ap.add_argument(
        "--all-mode-safety-cap",
        type=int,
        default=50000,
        help="Explicit cap in --select-mode all (0 = uncapped).",
    )
    ap.add_argument("--max-firings-per-rule-per-tick", type=int, default=0)

    # §E.5 softmax & §3.5 Gate_C logit parameters
    ap.add_argument("--temperature", type=float, default=2.0)
    ap.add_argument("--a-rule", type=float, default=0.5)
    ap.add_argument("--b-rule", type=float, default=1.0)
    ap.add_argument("--a-prem", type=float, default=0.5)
    ap.add_argument("--b-prem", type=float, default=1.0)
    ap.add_argument("--logit-eps", type=float, default=1e-3)

    # PLN STV propagation & revision knobs
    ap.add_argument("--rule-tv-source", choices=("intensional", "extensional"), default="intensional")
    ap.add_argument(
        "--allow-zero-strength-rules",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Allow firing rules whose active strength is 0.0 (default: disabled).",
    )
    ap.add_argument("--hop-damp", type=float, default=0.9)
    ap.add_argument("--cycle-damp", type=float, default=0.25)
    ap.add_argument("--k", type=float, default=10.0, help="PLN lookahead k for c = N/(N+k).")
    ap.add_argument("--c-max", type=float, default=0.99)
    ap.add_argument(
        "--revise-food",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Allow base food edges to receive STV revisions when re-derived (default: on).",
    )
    ap.add_argument("--min-stv-delta", type=float, default=1e-4)

    # Seeding & food replenishment
    ap.add_argument(
        "--seed-mode",
        default="all",
        help="Initial frontier seed: 'all', 'disease:<name>', 'entity:<name>', or 'food-sample:<N>'.",
    )
    ap.add_argument("--seed-hops", type=int, default=1)
    ap.add_argument(
        "--food-feed-per-tick",
        type=parse_food_feed,
        default=50,
        help="Food edges injected into Tick 2+ frontier: 0 (none), N (draw N/tick), or -1/'all' (all seed food).",
    )

    # Causal ablation & acyclic control hooks
    ap.add_argument("--disable-rules", default=None, help="Comma-separated rule IDs to disable (ablation).")
    ap.add_argument("--disable-rules-file", type=Path, default=None, help="File with rule IDs to disable.")
    ap.add_argument(
        "--disable-cycles",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="RQ3 acyclic chamber control: prune all cycle-closing derivations so G_mol stays a strict DAG.",
    )

    # Determinism & output format
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--emit-metta-events",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Also emit §P.1 events.metta alongside events.jsonl.",
    )
    ap.add_argument(
        "--export-derived-metta",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Export derived_semchem.metta for PeTTa/MORK inspection (default: on).",
    )

    args = ap.parse_args()

    rules_stem = args.rules.stem.replace("_semchem_rules", "")
    seed_slug = args.seed_mode.replace(":", "_").replace(" ", "_")
    ff_slug = "all" if args.food_feed_per_tick < 0 else str(args.food_feed_per_tick)
    cyc_slug = "_acyclic" if args.disable_cycles else ""
    default_tag = (
        f"{rules_stem}_{args.select_mode}_B{args.budget_per_tick}_T{args.ticks}"
        f"_{seed_slug}_ff{ff_slug}{cyc_slug}_s{args.seed}"
    )
    out_dir = args.out_dir or (Path("data/hetionet/runs") / (args.tag or default_tag))
    out_dir.mkdir(parents=True, exist_ok=True)
    # Fail fast if output directory is read-only before loading rules
    (out_dir / "summary.json").touch()

    disabled = load_disabled_rules(args.disable_rules, args.disable_rules_file)

    cfg = ChamberConfig(
        chamber_id=args.chamber_id,
        ticks=args.ticks,
        budget_per_tick=args.budget_per_tick,
        select_mode=args.select_mode,
        all_mode_safety_cap=args.all_mode_safety_cap,
        temperature=args.temperature,
        a_rule=args.a_rule,
        b_rule=args.b_rule,
        a_prem=args.a_prem,
        b_prem=args.b_prem,
        logit_eps=args.logit_eps,
        rule_tv_source=args.rule_tv_source,
        allow_zero_strength_rules=args.allow_zero_strength_rules,
        hop_damp=args.hop_damp,
        cycle_damp=args.cycle_damp,
        k_lookahead=args.k,
        c_max=args.c_max,
        revise_food=args.revise_food,
        min_stv_delta=args.min_stv_delta,
        seed_mode=args.seed_mode,
        seed_hops=args.seed_hops,
        food_feed_per_tick=args.food_feed_per_tick,
        max_firings_per_rule_per_tick=args.max_firings_per_rule_per_tick,
        disable_cycles=args.disable_cycles,
        random_seed=args.seed,
        emit_metta_events=args.emit_metta_events,
        export_derived_metta=args.export_derived_metta,
    )

    space = SpaceIndex(k_lookahead=cfg.k_lookahead, c_max=cfg.c_max)
    space.load_kb(args.kb)
    space.load_rules(
        args.rules,
        rule_tv_source=cfg.rule_tv_source,
        disabled_rules=disabled,
        allow_zero_strength=cfg.allow_zero_strength_rules,
    )

    chamber = ReactionChamber(space, cfg)
    result = chamber.run(out_dir=out_dir, kb_path=args.kb, rules_path=args.rules)

    # Print concise summary (without dumping all per-tick details if huge)
    compact = {
        "events_sha256": result.summary["events_sha256"],
        "elapsed_sec": result.summary["elapsed_sec"],
        "resolved_seed_entity": result.summary["resolved_seed_entity"],
        "load_stats": result.summary["load_stats"],
        "totals": result.summary["totals"],
        "top_novel_treats_5": result.summary["top_novel_treats"][:5],
        "outputs": result.summary["outputs"],
    }
    print(json.dumps(compact, indent=2))


if __name__ == "__main__":
    main()
