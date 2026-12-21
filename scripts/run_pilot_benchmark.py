#!/usr/bin/env python3
"""End-to-end Pilot Benchmark Harness: Semantic Chemistry + ACSs vs. PeTTaChainer (RQ1-RQ3).

Supports Stage 1 local head-to-head presets (`option-a1`, `option-a2`), Stage 2 high-RAM
Colab full `pilot-6d-full`, and `custom` slices:
  - RQ1: Extensional (`s_ext > 0`) vs. Intensional (`s_int > 0`) rules on PeTTaChainer & Chamber.
  - RQ2: Chemistry (`softmax` across temperatures, `uniform`, `topk`) vs. PeTTaChainer
         (`forward-chain` & multi-root `query-many-refs`) at matched `row-computes` budgets.
  - RQ3: Non-confounded causal role of ACSs:
         (1) Acyclic chamber control (`--disable-cycles`), and
         (2) Upstream non-`Treats` Active ACS feedback rule ablation vs. activity-matched
             non-ACS rule ablation.

Example invocations:
  # Prepare Option A1 & A2 KBs + leak-free rules without running benchmarks yet:
  python3 scripts/run_pilot_benchmark.py --preset option-a1 --prepare-only
  python3 scripts/run_pilot_benchmark.py --preset option-a2 --prepare-only

  # Run full RQ1 + RQ2 + RQ3 benchmark on Option A1 and Option A2:
  python3 scripts/run_pilot_benchmark.py --preset option-a1
  python3 scripts/run_pilot_benchmark.py --preset option-a2
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from semchem import (
    ACSDetector,
    ACSDetectorConfig,
    ChamberConfig,
    HoldoutTarget,
    ReactionChamber,
    SpaceIndex,
    evaluate_treats_predictions,
    extract_chamber_novel_treats,
    extract_train_treats_pairs,
    load_events_jsonl,
    load_holdout_targets,
    merge_novel_treats_predictions,
    run_pettachainer_benchmark,
    select_rq3_upstream_ablation_sets,
    summarize_target_traces,
    trace_holdout_derivations,
)

PRESETS: dict[str, dict[str, Any]] = {
    "option-a1": {
        "description": "Option A1: pilot-6d (all 6 diseases, 35 holdouts), pathways >= 20 genes, PLN min-ext=4, seed=42",
        "kb_tag": "option_a1_6d_pw20_train80_s42",
        "slice": "pilot-6d",
        "seed_diseases": None,
        "min_pathway_genes": 20,
        "holdout_frac": 0.2,
        "holdout_seed": 42,
        "rules_tag": "option_a1_6d_pw20_train80_s42_pln_minext4_L2",
        "weighting": "pln",
        "min_ext": 4,
        "max_lhs_edges": 2,
    },
    "option-a2": {
        "description": "Option A2: pilot-3d (migraine, epilepsy syndrome, hypertension; 20 holdouts), pathways >= 15 genes, PLN min-ext=3, seed=21",
        "kb_tag": "option_a2_3d_pw15_train80_s21",
        "slice": "pilot-6d",
        "seed_diseases": "migraine,epilepsy syndrome,hypertension",
        "min_pathway_genes": 15,
        "holdout_frac": 0.2,
        "holdout_seed": 21,
        "rules_tag": "option_a2_3d_pw15_train80_s21_pln_minext3_L2",
        "weighting": "pln",
        "min_ext": 3,
        "max_lhs_edges": 2,
    },
    "pilot-6d-full": {
        "description": "Stage 2 Full pilot-6d: all 6 diseases, pathways >= 5 genes, PLN min-ext=3, seed=42 (~51 GB Colab)",
        "kb_tag": "pilot_6d_train80_s42",
        "slice": "pilot-6d",
        "seed_diseases": None,
        "min_pathway_genes": 5,
        "holdout_frac": 0.2,
        "holdout_seed": 42,
        "rules_tag": "pilot_6d_train80_s42_pln_minext3_L2",
        "weighting": "pln",
        "min_ext": 3,
        "max_lhs_edges": 2,
    },
}


def parse_int_list(raw: str) -> list[int]:
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def parse_float_list(raw: str) -> list[float]:
    return [float(x.strip()) for x in raw.split(",") if x.strip()]


def budget_to_ticks_and_bpt(target_firings: int, max_ticks: int) -> tuple[int, int]:
    """Map a target total firing budget into `(ticks, budget_per_tick)` without overshooting small budgets."""
    f = max(1, int(target_firings))
    t_max = max(1, int(max_ticks))
    if f <= t_max:
        return f, 1
    bpt = max(1, round(f / t_max))
    return t_max, bpt


def partition_integer_budget(total: int, parts: int) -> list[int]:
    """Split `total` evenly across `parts` positive slices summing to `max(parts, total)`."""
    if parts <= 0:
        return []
    eff = max(parts, int(total))
    base, rem = divmod(eff, parts)
    return [base + (1 if i < rem else 0) for i in range(parts)]


def ensure_dataset_prepared(
    args: argparse.Namespace,
    data_root: Path,
) -> dict[str, Path]:
    """Resolve or build the leak-free 80/20 KB split and mined intensional + extensional rulesets."""
    if args.preset == "custom":
        missing = [
            name
            for name, val in (
                ("--kb", args.kb),
                ("--holdout", args.holdout),
                ("--semchem-rules", args.semchem_rules),
            )
            if val is None
        ]
        if missing:
            raise ValueError(f"--preset custom requires {', '.join(missing)}")
        return {
            "semchem_kb": args.kb,
            "pc_kb": args.pc_kb,
            "holdout_json": args.holdout,
            "semchem_rules": args.semchem_rules,
            "pc_rules": args.pc_rules,
            "pc_ext_rules": args.pc_ext_rules,
        }

    spec = PRESETS[args.preset]
    proc_dir = data_root / "processed"
    rules_dir = data_root / "rules"
    kb_tag = spec["kb_tag"]
    r_tag = spec["rules_tag"]

    paths = {
        "semchem_kb": proc_dir / f"{kb_tag}_semchem.metta",
        "pc_kb": proc_dir / f"{kb_tag}_pettachainer.metta",
        "mork_kb": proc_dir / f"{kb_tag}_mork.metta",
        "labels_json": proc_dir / f"{kb_tag}_labels.json",
        "holdout_json": proc_dir / f"{kb_tag}_holdout.json",
        "manifest_json": proc_dir / f"{kb_tag}_manifest.json",
        "semchem_rules": rules_dir / f"{r_tag}_semchem_rules.metta",
        "pc_rules": rules_dir / f"{r_tag}_pettachainer_rules.metta",
        "pc_ext_rules": rules_dir / f"{r_tag}_pettachainer_ext_rules.metta",
        "mork_rules": rules_dir / f"{r_tag}_mork_rules.metta",
    }

    need_kb = args.force_rebuild or not (
        paths["semchem_kb"].exists()
        and paths["pc_kb"].exists()
        and paths["mork_kb"].exists()
        and paths["labels_json"].exists()
        and paths["holdout_json"].exists()
    )
    if need_kb:
        cmd = [
            sys.executable,
            str(REPO_ROOT / "scripts" / "build_hetionet_kb.py"),
            "--input",
            str(args.hetionet_bz2),
            "--out-dir",
            str(proc_dir),
            "--slice",
            spec["slice"],
            "--min-pathway-genes",
            str(spec["min_pathway_genes"]),
            "--holdout-frac",
            str(spec["holdout_frac"]),
            "--seed",
            str(spec["holdout_seed"]),
            "--tag",
            kb_tag,
            "--kb-name",
            args.kb_name,
        ]
        if spec["seed_diseases"]:
            cmd.extend(["--seed-diseases", spec["seed_diseases"]])
        subprocess.run(cmd, check=True)

    need_rules = (
        args.force_rebuild
        or need_kb
        or not (
            paths["semchem_rules"].exists()
            and paths["pc_rules"].exists()
            and paths["pc_ext_rules"].exists()
            and paths["mork_rules"].exists()
        )
    )
    if need_rules:
        cmd_r = [
            sys.executable,
            str(REPO_ROOT / "scripts" / "mine_hetionet_rules.py"),
            "--kb",
            str(paths["semchem_kb"]),
            "--out-dir",
            str(rules_dir),
            "--tag",
            r_tag,
            "--weighting",
            spec["weighting"],
            "--min-ext",
            str(spec["min_ext"]),
            "--max-lhs-edges",
            str(spec["max_lhs_edges"]),
            "--k",
            str(args.k),
            "--kb-name",
            args.kb_name,
        ]
        subprocess.run(cmd_r, check=True)

    return paths


def run_whole_soup_chamber_condition(
    *,
    label: str,
    out_dir: Path,
    kb_path: Path,
    rules_path: Path,
    holdout_targets: Sequence[HoldoutTarget],
    train_treats: set[tuple[str, str]],
    target_firings: int,
    max_ticks: int,
    select_mode: str = "softmax",
    temperature: float = 2.0,
    rule_tv_source: str = "intensional",
    food_feed_per_tick: int = 50,
    disable_cycles: bool = False,
    disabled_rules: set[str] | None = None,
    k_lookahead: float = 10.0,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Run one whole-soup (`seed_mode='all'`) chamber condition + ACS detector + holdout trace."""
    ticks, bpt = budget_to_ticks_and_bpt(target_firings, max_ticks)
    t_load0 = time.time()
    space = SpaceIndex(k_lookahead=k_lookahead)
    space.load_kb(kb_path)
    space.load_rules(
        rules_path,
        rule_tv_source=rule_tv_source,
        disabled_rules=disabled_rules,
        allow_zero_strength=False,
    )
    load_sec = round(time.time() - t_load0, 4)

    cfg = ChamberConfig(
        chamber_id=f"CH_{label}",
        ticks=ticks,
        budget_per_tick=bpt,
        select_mode=select_mode,
        temperature=temperature,
        rule_tv_source=rule_tv_source,
        k_lookahead=k_lookahead,
        seed_mode="all",
        food_feed_per_tick=food_feed_per_tick,
        disable_cycles=disable_cycles,
        random_seed=random_seed,
        export_derived_metta=False,
    )
    t_inf0 = time.time()
    run_res = ReactionChamber(space, cfg).run(out_dir=out_dir, kb_path=kb_path, rules_path=rules_path)
    active_inf_sec = round(time.time() - t_inf0, 4)

    acs_res = ACSDetector(ACSDetectorConfig(export_metta=False), space=space).run(
        run_res.events_path, out_dir
    )
    events = load_events_jsonl(run_res.events_path)
    preds = extract_chamber_novel_treats(space)
    ev_metrics = evaluate_treats_predictions(preds, holdout_targets, train_treats)
    trace = trace_holdout_derivations(events, holdout_targets, acs_res.report)

    return {
        "label": label,
        "pairing": "open_ended_whole_soup",
        "select_mode": select_mode,
        "temperature": temperature if select_mode == "softmax" else None,
        "rule_tv_source": rule_tv_source,
        "disable_cycles": disable_cycles,
        "disabled_rules_count": len(disabled_rules or ()),
        "target_firings": int(target_firings),
        "actual_firings": int(run_res.summary["totals"]["firings"]),
        "cyclic_feedback_firings": int(run_res.summary["totals"]["cyclic_feedback_firings"]),
        "cyclic_candidates_pruned": int(run_res.summary["totals"].get("cyclic_candidates_pruned", 0)),
        "ticks": ticks,
        "budget_per_tick": bpt,
        "load_sec": load_sec,
        "active_inference_sec": active_inf_sec,
        "events_sha256": run_res.summary["events_sha256"],
        "acs_summary": acs_res.report["raf_summary"],
        "holdout_eval": ev_metrics,
        "derivation_trace": trace,
        "out_dir": str(out_dir),
    }


def run_query_focused_chamber_condition(
    *,
    label: str,
    out_dir: Path,
    kb_path: Path,
    rules_path: Path,
    disease_syms: Sequence[str],
    holdout_targets: Sequence[HoldoutTarget],
    train_treats: set[tuple[str, str]],
    target_firings: int,
    max_ticks: int,
    seed_hops: int = 2,
    select_mode: str = "softmax",
    temperature: float = 2.0,
    rule_tv_source: str = "intensional",
    food_feed_per_tick: int = 50,
    disable_cycles: bool = False,
    k_lookahead: float = 10.0,
    random_seed: int = 42,
) -> dict[str, Any]:
    """Run query-focused per-disease chambers splitting `target_firings` evenly across `disease_syms`."""
    per_dis_targets = partition_integer_budget(target_firings, len(disease_syms))
    pred_dicts: list[dict[tuple[str, str], tuple[float, float]]] = []
    best_trace_by_pair: dict[tuple[str, str], dict[str, Any]] = {}

    total_actual_firings = 0
    total_cyclic_firings = 0
    total_active_acs = 0
    total_candidate_scc = 0
    total_load_sec = 0.0
    total_inf_sec = 0.0

    for idx, (dis_sym, dis_budget) in enumerate(zip(disease_syms, per_dis_targets)):
        sub_dir = out_dir / dis_sym
        ticks, bpt = budget_to_ticks_and_bpt(dis_budget, max_ticks)

        t_l0 = time.time()
        space = SpaceIndex(k_lookahead=k_lookahead)
        space.load_kb(kb_path)
        space.load_rules(rules_path, rule_tv_source=rule_tv_source, allow_zero_strength=False)
        total_load_sec += time.time() - t_l0

        cfg = ChamberConfig(
            chamber_id=f"CH_{label}_{dis_sym}",
            ticks=ticks,
            budget_per_tick=bpt,
            select_mode=select_mode,
            temperature=temperature,
            rule_tv_source=rule_tv_source,
            k_lookahead=k_lookahead,
            seed_mode=f"disease:{dis_sym}",
            seed_hops=seed_hops,
            food_feed_per_tick=food_feed_per_tick,
            disable_cycles=disable_cycles,
            random_seed=random_seed + idx,
            export_derived_metta=False,
        )
        t_i0 = time.time()
        run_res = ReactionChamber(space, cfg).run(out_dir=sub_dir, kb_path=kb_path, rules_path=rules_path)
        total_inf_sec += time.time() - t_i0

        total_actual_firings += int(run_res.summary["totals"]["firings"])
        total_cyclic_firings += int(run_res.summary["totals"]["cyclic_feedback_firings"])

        acs_res = ACSDetector(ACSDetectorConfig(export_metta=False), space=space).run(
            run_res.events_path, sub_dir
        )
        total_active_acs += int(acs_res.report["raf_summary"]["active_acs_count"])
        total_candidate_scc += int(acs_res.report["raf_summary"]["candidate_scc_count"])

        preds = extract_chamber_novel_treats(space)
        pred_dicts.append(preds)

        events = load_events_jsonl(run_res.events_path)
        dis_trace = trace_holdout_derivations(events, holdout_targets, acs_res.report)
        for tr in dis_trace["recovered_targets_trace"]:
            pair = (tr["src_sym"], tr["dst_sym"])
            prev = best_trace_by_pair.get(pair)
            # Prefer trace from the target's own disease soup, else earliest discovery
            if prev is None or (tr["dst_sym"] == dis_sym and prev.get("_from_dis") != dis_sym):
                tr_copy = dict(tr)
                tr_copy["_from_dis"] = dis_sym
                best_trace_by_pair[pair] = tr_copy

    merged_preds = merge_novel_treats_predictions(pred_dicts)
    ev_metrics = evaluate_treats_predictions(merged_preds, holdout_targets, train_treats)
    clean_traces = []
    for tr in best_trace_by_pair.values():
        c_tr = {k: v for k, v in tr.items() if k != "_from_dis"}
        clean_traces.append(c_tr)
    merged_trace = summarize_target_traces(clean_traces)

    return {
        "label": label,
        "pairing": "query_focused_per_disease",
        "diseases_count": len(disease_syms),
        "seed_hops": seed_hops,
        "select_mode": select_mode,
        "temperature": temperature if select_mode == "softmax" else None,
        "rule_tv_source": rule_tv_source,
        "disable_cycles": disable_cycles,
        "target_firings": int(target_firings),
        "actual_firings": total_actual_firings,
        "cyclic_feedback_firings": total_cyclic_firings,
        "load_sec": round(total_load_sec, 4),
        "active_inference_sec": round(total_inf_sec, 4),
        "acs_summary": {
            "total_active_acs_across_diseases": total_active_acs,
            "total_candidate_sccs_across_diseases": total_candidate_scc,
        },
        "holdout_eval": ev_metrics,
        "derivation_trace": merged_trace,
        "out_dir": str(out_dir),
    }


def _fmt_tier_cell(ev: dict[str, Any], tier: str) -> str:
    tb = ev["by_tier"].get(tier, {"recovered": 0, "total": 0})
    return f"{tb['recovered']}/{tb['total']}"


def render_markdown_summary(report: dict[str, Any]) -> str:
    """Render a clean human-readable Markdown summary table across RQ1, RQ2, and RQ3."""
    lines: list[str] = [
        f"# Pilot Benchmark Report — `{report['preset']}`",
        "",
        f"- **KB:** `{report['dataset']['semchem_kb']}` ({report['dataset']['train_edges']} train edges, "
        f"{report['dataset']['diseases_count']} target diseases)",
        f"- **Holdout Targets:** **{report['dataset']['holdout_total']}** "
        f"(`T1={report['dataset']['holdout_by_tier'].get('tier1_obvious', 0)}`, "
        f"`T2={report['dataset']['holdout_by_tier'].get('tier2_direct_2hop', 0)}`, "
        f"`T3={report['dataset']['holdout_by_tier'].get('tier3_distant_creative', 0)}`)",
        f"- **Rules:** `{report['dataset']['semchem_rules']}`",
        "",
    ]

    def _append_table(title: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        lines.append(f"## {title}")
        lines.append("")
        lines.append(
            "| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | "
            "Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in rows:
            ev = r["holdout_eval"]
            tot_str = f"{ev['recovered_total']}/{ev['holdout_total']} ({ev['recall_total']:.3f})"
            h25 = ev["global_ranking"].get("hits@25", 0)
            acs_cnt = r.get("active_acs", "-")
            mrs = r.get("mean_min_rule_s")
            mrs_str = f"{mrs:.3f}" if isinstance(mrs, (int, float)) else "-"
            lines.append(
                f"| {r['name']} | {r['work']:,} | {r['inf_sec']:.3f} | {tot_str} | "
                f"{_fmt_tier_cell(ev, 'tier1_obvious')} | {_fmt_tier_cell(ev, 'tier2_direct_2hop')} | "
                f"{_fmt_tier_cell(ev, 'tier3_distant_creative')} | {ev['mrr_overall']:.4f} | "
                f"{h25} | {acs_cnt} | {mrs_str} |"
            )
        lines.append("")

    if "rq1" in report:
        rq1_rows: list[dict[str, Any]] = []
        for tag_key, disp in (
            ("pc_backward_extensional", "PeTTaChainer BWD (Extensional)"),
            ("pc_backward_intensional", "PeTTaChainer BWD (Intensional)"),
            ("pc_forward_extensional", "PeTTaChainer FWD (Extensional)"),
            ("pc_forward_intensional", "PeTTaChainer FWD (Intensional)"),
        ):
            pc_blk = report["rq1"].get(tag_key)
            if pc_blk and pc_blk.get("checkpoints"):
                cp = pc_blk["checkpoints"][-1]
                st_suffix = f" ({pc_blk['status']})" if pc_blk.get("status", "ok") != "ok" else ""
                rq1_rows.append(
                    {
                        "name": f"{disp} [budget={cp['budget']}]{st_suffix}",
                        "work": cp["cum_row_computes"],
                        "inf_sec": cp["cum_active_inference_sec"],
                        "holdout_eval": cp["holdout_eval"],
                        "active_acs": "-",
                        "mean_min_rule_s": None,
                    }
                )
            elif pc_blk and pc_blk.get("status", "ok") != "ok":
                lines.append(
                    f"> **Note:** `{disp}` ended with `status={pc_blk.get('status')}` "
                    f"(`wall={pc_blk.get('total_wall_sec')}s`, `rss_mb={pc_blk.get('peak_rss_mb')}`, `0` completed checkpoints)."
                )
                lines.append("")
        for ch_key, disp in (
            ("chamber_whole_extensional", "Chamber Softmax (Extensional)"),
            ("chamber_whole_intensional", "Chamber Softmax (Intensional)"),
        ):
            ch_blk = report["rq1"].get(ch_key)
            if ch_blk:
                rq1_rows.append(
                    {
                        "name": disp,
                        "work": ch_blk["actual_firings"],
                        "inf_sec": ch_blk["active_inference_sec"],
                        "holdout_eval": ch_blk["holdout_eval"],
                        "active_acs": ch_blk["acs_summary"].get("active_acs_count", 0),
                        "mean_min_rule_s": ch_blk["derivation_trace"]["overall"]["mean_first_min_rule_s"],
                    }
                )
        _append_table("RQ1 — Extensional vs. Intensional Rules", rq1_rows)

    if "rq2" in report:
        for section_key, title in (
            ("open_ended_rows", "RQ2A — Open-Ended Whole-Soup Chemistry vs. PeTTaChainer `forward-chain`"),
            ("query_focused_rows", "RQ2B — Query-Focused Per-Disease Chemistry vs. PeTTaChainer `query-many-refs`"),
        ):
            _append_table(title, report["rq2"].get(section_key, []))

    if "rq3" in report and report["rq3"].get("rows"):
        _append_table("RQ3 — Non-Confounded Causal Role of ACSs (Acyclic & Upstream Ablation Controls)", report["rq3"]["rows"])

    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Run the Semantic Chemistry vs. PeTTaChainer Pilot Benchmark (RQ1, RQ2, RQ3)."
    )
    ap.add_argument(
        "--preset",
        choices=("option-a1", "option-a2", "pilot-6d-full", "custom"),
        default="option-a1",
        help="Benchmark slice preset (default: option-a1).",
    )
    ap.add_argument(
        "--prepare-only",
        action="store_true",
        help="Only build the leak-free 80/20 KB + mined rulesets and exit without running benchmarks.",
    )
    ap.add_argument("--force-rebuild", action="store_true", help="Force rebuilding KB and rulesets.")
    ap.add_argument(
        "--stages",
        default="rq1,rq2,rq3",
        help="Comma-separated research stages to run: rq1,rq2,rq3 (default: rq1,rq2,rq3).",
    )
    ap.add_argument(
        "--skip-pettachainer",
        action="store_true",
        help="Skip live PeTTaChainer runs and align chamber budgets to --fallback-firings.",
    )

    # Custom dataset overrides
    ap.add_argument("--data-root", type=Path, default=REPO_ROOT / "data" / "hetionet")
    ap.add_argument(
        "--hetionet-bz2",
        type=Path,
        default=REPO_ROOT / "data" / "hetionet" / "hetionet-v1.0.json.bz2",
    )
    ap.add_argument("--kb", type=Path, default=None, help="Custom §10.1 SemChem KB .metta path.")
    ap.add_argument("--pc-kb", type=Path, default=None, help="Custom PeTTaChainer KB .metta path.")
    ap.add_argument("--holdout", type=Path, default=None, help="Custom holdout .json path.")
    ap.add_argument("--semchem-rules", type=Path, default=None, help="Custom §10.1 SemChem rules .metta.")
    ap.add_argument("--pc-rules", type=Path, default=None, help="Custom PeTTaChainer intensional rules .metta.")
    ap.add_argument("--pc-ext-rules", type=Path, default=None, help="Custom PeTTaChainer extensional rules .metta.")

    # Budgets & hyperparameters
    ap.add_argument("--bwd-steps", default="2,10,30,80", help="Cumulative PeTTaChainer backward $steps sweep.")
    ap.add_argument("--fwd-units", default="300,1000,3000", help="Cumulative PeTTaChainer forward $units sweep.")
    ap.add_argument(
        "--fallback-firings",
        default="300,1000,3000",
        help="Fallback chamber firing budgets when --skip-pettachainer is set.",
    )
    ap.add_argument("--pc-forward-seed-share", type=float, default=0.5)
    ap.add_argument("--pc-forward-min-evidence", type=float, default=1.0)
    ap.add_argument("--temperatures", default="0.5,2.0,5.0", help="Softmax temperatures for RQ2 sweep.")
    ap.add_argument("--primary-temperature", type=float, default=2.0, help="Primary softmax tau for RQ1/RQ3.")
    ap.add_argument("--chamber-ticks", type=int, default=15)
    ap.add_argument("--disease-seed-hops", type=int, default=2)
    ap.add_argument("--food-feed-per-tick", type=int, default=50)
    ap.add_argument("--k", type=float, default=10.0)
    ap.add_argument("--kb-name", default="hetionetKb")
    ap.add_argument("--seed", type=int, default=42)

    # PeTTa / SWI-Prolog runtime settings
    ap.add_argument("--swipl-bin", default="swipl")
    ap.add_argument("--petta-main", type=Path, default=Path("/home/manhin/Dev/PeTTa/src/main.pl"))
    ap.add_argument(
        "--pettachainer-metta-dir",
        type=Path,
        default=Path("/home/manhin/Dev/PeTTaChainer/pettachainer/metta"),
    )
    ap.add_argument("--load-cache-dir", type=Path, default=Path("/tmp/petta_chainer_cache_bench"))
    ap.add_argument("--stack-limit", default="8g")
    ap.add_argument(
        "--ulimit-v-kb",
        type=int,
        default=16000000,
        help="Virtual memory cap in KiB for local PeTTaChainer safety (set 0 on ~51 GB Colab).",
    )
    ap.add_argument("--pc-timeout-sec", type=int, default=1800)
    ap.add_argument("--out-dir", type=Path, default=None)

    args = ap.parse_args()
    stages = {s.strip().lower() for s in args.stages.split(",") if s.strip()}

    paths = ensure_dataset_prepared(args, args.data_root)
    if args.prepare_only:
        print(json.dumps({"status": "prepared", "preset": args.preset, "paths": {k: str(v) for k, v in paths.items() if v is not None}}, indent=2))
        return

    out_dir = args.out_dir or (args.data_root / "benchmarks" / f"{args.preset}_s{args.seed}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "benchmark_report.json").touch()

    base_space = SpaceIndex(k_lookahead=args.k)
    base_space.load_kb(paths["semchem_kb"])
    train_treats = extract_train_treats_pairs(base_space)
    holdout_targets = load_holdout_targets(paths["holdout_json"])

    holdout_diseases = sorted({t.dst_sym for t in holdout_targets})
    all_kb_diseases = sorted(nid for nid, kd in base_space.node_kind.items() if kd == "Disease")
    disease_syms = all_kb_diseases if all_kb_diseases else holdout_diseases

    tier_counts: dict[str, int] = {}
    for t in holdout_targets:
        tier_counts[t.tier] = tier_counts.get(t.tier, 0) + 1

    bwd_steps = sorted(set(parse_int_list(args.bwd_steps)))
    fwd_units = sorted(set(parse_int_list(args.fwd_units)))
    fallback_budgets = sorted(set(parse_int_list(args.fallback_firings)))
    temperatures = parse_float_list(args.temperatures)

    report: dict[str, Any] = {
        "preset": args.preset,
        "description": PRESETS.get(args.preset, {}).get("description", "Custom benchmark slice"),
        "stages": sorted(stages),
        "dataset": {
            "semchem_kb": str(paths["semchem_kb"]),
            "pc_kb": str(paths["pc_kb"]) if paths.get("pc_kb") else None,
            "holdout_json": str(paths["holdout_json"]),
            "semchem_rules": str(paths["semchem_rules"]),
            "pc_rules": str(paths["pc_rules"]) if paths.get("pc_rules") else None,
            "pc_ext_rules": str(paths["pc_ext_rules"]) if paths.get("pc_ext_rules") else None,
            "train_edges": len(base_space.food_keys),
            "train_treats": len(train_treats),
            "diseases_count": len(disease_syms),
            "disease_syms": disease_syms,
            "holdout_total": len(holdout_targets),
            "holdout_by_tier": tier_counts,
        },
    }

    report_path = out_dir / "benchmark_report.json"

    def _flush_checkpoint_report() -> None:
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    pc_bwd_int: dict[str, Any] | None = None
    pc_fwd_int: dict[str, Any] | None = None
    pc_bwd_ext: dict[str, Any] | None = None
    pc_fwd_ext: dict[str, Any] | None = None
    report["pettachainer_runs"] = {}

    def _run_pc(sub_name: str, mode: str, r_path: Path | None, b_list: Sequence[int]) -> dict[str, Any]:
        assert paths["pc_kb"] is not None, "PeTTaChainer KB path is required unless --skip-pettachainer is set"
        try:
            res = run_pettachainer_benchmark(
                out_dir=out_dir / sub_name,
                pc_kb_path=paths["pc_kb"],
                pc_rules_path=r_path,
                disease_syms=disease_syms,
                holdout_targets=holdout_targets,
                train_treats_pairs=train_treats,
                mode=mode,
                budgets=b_list,
                kb_name=args.kb_name,
                k_lookahead=args.k,
                forward_seed_share=args.pc_forward_seed_share,
                forward_min_evidence=args.pc_forward_min_evidence,
                swipl_bin=args.swipl_bin,
                petta_main=args.petta_main,
                pettachainer_metta_dir=args.pettachainer_metta_dir,
                load_cache_dir=args.load_cache_dir,
                stack_limit=args.stack_limit,
                ulimit_v_kb=args.ulimit_v_kb,
                timeout_sec=args.pc_timeout_sec,
                allow_partial_on_timeout=True,
            )
        except Exception as exc:
            print(f"[WARN] PeTTaChainer stage {sub_name} failed cleanly without aborting suite: {exc}", flush=True)
            partial_json = out_dir / sub_name / f"pc_{mode}_result.json"
            if partial_json.exists():
                res = json.loads(partial_json.read_text(encoding="utf-8"))
            else:
                res = {
                    "mode": mode,
                    "status": "error",
                    "error": str(exc),
                    "exit_code": -1,
                    "total_wall_sec": None,
                    "peak_rss_mb": None,
                    "compile_timing": {},
                    "checkpoints": [],
                }
        if res.get("status", "ok") != "ok":
            print(
                f"[WARN] PeTTaChainer stage {sub_name} finished with status={res.get('status')} "
                f"(salvaged {len(res.get('checkpoints', []))} checkpoints); continuing remaining benchmark stages.",
                flush=True,
            )
        report["pettachainer_runs"][sub_name] = res
        _flush_checkpoint_report()
        return res

    if not args.skip_pettachainer and ("rq1" in stages or "rq2" in stages):
        pc_bwd_int = _run_pc("pc_bwd_intensional", "backward", paths["pc_rules"], [0] + bwd_steps)
        pc_fwd_int = _run_pc("pc_fwd_intensional", "forward", paths["pc_rules"], fwd_units)
        if "rq1" in stages and paths.get("pc_ext_rules") is not None:
            pc_bwd_ext = _run_pc("pc_bwd_extensional", "backward", paths["pc_ext_rules"], [0] + bwd_steps)
            pc_fwd_ext = _run_pc("pc_fwd_extensional", "forward", paths["pc_ext_rules"], fwd_units)

    # Determine aligned firing budgets from PeTTaChainer's actual measured row_computes (or fallback if empty/timed out)
    measured_open = (
        sorted({max(1, cp["cum_row_computes"]) for cp in pc_fwd_int.get("checkpoints", []) if cp["budget"] > 0})
        if pc_fwd_int is not None
        else []
    )
    open_budgets = measured_open if measured_open else fallback_budgets

    measured_query = (
        sorted(
            {
                max(len(disease_syms), cp["cum_row_computes"])
                for cp in pc_bwd_int.get("checkpoints", [])
                if cp["budget"] > 0
            }
        )
        if pc_bwd_int is not None
        else []
    )
    query_budgets = measured_query if measured_query else fallback_budgets

    max_open_budget = open_budgets[-1]
    primary_whole_int: dict[str, Any] | None = None

    # --- RQ1: Extensional vs. Intensional ---
    if "rq1" in stages:
        ch_ext = run_whole_soup_chamber_condition(
            label="rq1_whole_extensional",
            out_dir=out_dir / "rq1_whole_extensional",
            kb_path=paths["semchem_kb"],
            rules_path=paths["semchem_rules"],
            holdout_targets=holdout_targets,
            train_treats=train_treats,
            target_firings=max_open_budget,
            max_ticks=args.chamber_ticks,
            select_mode="softmax",
            temperature=args.primary_temperature,
            rule_tv_source="extensional",
            food_feed_per_tick=args.food_feed_per_tick,
            k_lookahead=args.k,
            random_seed=args.seed,
        )
        primary_whole_int = run_whole_soup_chamber_condition(
            label="rq1_whole_intensional",
            out_dir=out_dir / "rq1_whole_intensional",
            kb_path=paths["semchem_kb"],
            rules_path=paths["semchem_rules"],
            holdout_targets=holdout_targets,
            train_treats=train_treats,
            target_firings=max_open_budget,
            max_ticks=args.chamber_ticks,
            select_mode="softmax",
            temperature=args.primary_temperature,
            rule_tv_source="intensional",
            food_feed_per_tick=args.food_feed_per_tick,
            k_lookahead=args.k,
            random_seed=args.seed,
        )
        report["rq1"] = {
            "pc_backward_extensional": pc_bwd_ext,
            "pc_backward_intensional": pc_bwd_int,
            "pc_forward_extensional": pc_fwd_ext,
            "pc_forward_intensional": pc_fwd_int,
            "chamber_whole_extensional": ch_ext,
            "chamber_whole_intensional": primary_whole_int,
        }

    # --- RQ2: Chemistry vs. PeTTaChainer across Matched Budgets & Propensity Regimes ---
    if "rq2" in stages:
        open_runs: list[dict[str, Any]] = []
        open_rows: list[dict[str, Any]] = []
        if pc_fwd_int is not None:
            for cp in pc_fwd_int["checkpoints"]:
                open_rows.append(
                    {
                        "name": f"PeTTaChainer FWD [units={cp['budget']}]",
                        "work": cp["cum_row_computes"],
                        "inf_sec": cp["cum_active_inference_sec"],
                        "holdout_eval": cp["holdout_eval"],
                        "active_acs": "-",
                        "mean_min_rule_s": None,
                    }
                )
        for fb in open_budgets:
            for tau in temperatures:
                if fb == max_open_budget and abs(tau - args.primary_temperature) < 1e-9 and primary_whole_int is not None:
                    res_w = primary_whole_int
                else:
                    lbl = f"rq2_whole_softmax_tau{tau:g}_B{fb}"
                    res_w = run_whole_soup_chamber_condition(
                        label=lbl,
                        out_dir=out_dir / lbl,
                        kb_path=paths["semchem_kb"],
                        rules_path=paths["semchem_rules"],
                        holdout_targets=holdout_targets,
                        train_treats=train_treats,
                        target_firings=fb,
                        max_ticks=args.chamber_ticks,
                        select_mode="softmax",
                        temperature=tau,
                        food_feed_per_tick=args.food_feed_per_tick,
                        k_lookahead=args.k,
                        random_seed=args.seed,
                    )
                    if fb == max_open_budget and abs(tau - args.primary_temperature) < 1e-9:
                        primary_whole_int = res_w
                open_runs.append(res_w)
                open_rows.append(
                    {
                        "name": f"Chamber Whole Softmax (tau={tau:g}) [target={fb}]",
                        "work": res_w["actual_firings"],
                        "inf_sec": res_w["active_inference_sec"],
                        "holdout_eval": res_w["holdout_eval"],
                        "active_acs": res_w["acs_summary"].get("active_acs_count", 0),
                        "mean_min_rule_s": res_w["derivation_trace"]["overall"]["mean_first_min_rule_s"],
                    }
                )
            for mode in ("uniform", "topk"):
                lbl = f"rq2_whole_{mode}_B{fb}"
                res_m = run_whole_soup_chamber_condition(
                    label=lbl,
                    out_dir=out_dir / lbl,
                    kb_path=paths["semchem_kb"],
                    rules_path=paths["semchem_rules"],
                    holdout_targets=holdout_targets,
                    train_treats=train_treats,
                    target_firings=fb,
                    max_ticks=args.chamber_ticks,
                    select_mode=mode,
                    food_feed_per_tick=args.food_feed_per_tick,
                    k_lookahead=args.k,
                    random_seed=args.seed,
                )
                open_runs.append(res_m)
                open_rows.append(
                    {
                        "name": f"Chamber Whole {mode.upper()} [target={fb}]",
                        "work": res_m["actual_firings"],
                        "inf_sec": res_m["active_inference_sec"],
                        "holdout_eval": res_m["holdout_eval"],
                        "active_acs": res_m["acs_summary"].get("active_acs_count", 0),
                        "mean_min_rule_s": res_m["derivation_trace"]["overall"]["mean_first_min_rule_s"],
                    }
                )

        qf_runs: list[dict[str, Any]] = []
        qf_rows: list[dict[str, Any]] = []
        if pc_bwd_int is not None:
            for cp in pc_bwd_int["checkpoints"]:
                if cp["budget"] == 0:
                    continue
                qf_rows.append(
                    {
                        "name": f"PeTTaChainer BWD [steps={cp['budget']}]",
                        "work": cp["cum_row_computes"],
                        "inf_sec": cp["cum_active_inference_sec"],
                        "holdout_eval": cp["holdout_eval"],
                        "active_acs": "-",
                        "mean_min_rule_s": None,
                    }
                )
        for qb in query_budgets:
            for mode, tau in [("softmax", args.primary_temperature), ("uniform", 2.0), ("topk", 2.0)]:
                lbl = f"rq2_qf_{mode}_B{qb}"
                res_q = run_query_focused_chamber_condition(
                    label=lbl,
                    out_dir=out_dir / lbl,
                    kb_path=paths["semchem_kb"],
                    rules_path=paths["semchem_rules"],
                    disease_syms=disease_syms,
                    holdout_targets=holdout_targets,
                    train_treats=train_treats,
                    target_firings=qb,
                    max_ticks=args.chamber_ticks,
                    seed_hops=args.disease_seed_hops,
                    select_mode=mode,
                    temperature=tau,
                    food_feed_per_tick=args.food_feed_per_tick,
                    k_lookahead=args.k,
                    random_seed=args.seed,
                )
                qf_runs.append(res_q)
                m_disp = f"Softmax(tau={tau:g})" if mode == "softmax" else mode.upper()
                qf_rows.append(
                    {
                        "name": f"Chamber Disease-Seeded {m_disp} [target={qb}]",
                        "work": res_q["actual_firings"],
                        "inf_sec": res_q["active_inference_sec"],
                        "holdout_eval": res_q["holdout_eval"],
                        "active_acs": res_q["acs_summary"]["total_active_acs_across_diseases"],
                        "mean_min_rule_s": res_q["derivation_trace"]["overall"]["mean_first_min_rule_s"],
                    }
                )

        report["rq2"] = {
            "open_budgets_aligned": open_budgets,
            "query_budgets_aligned": query_budgets,
            "open_ended_runs": open_runs,
            "query_focused_runs": qf_runs,
            "open_ended_rows": open_rows,
            "query_focused_rows": qf_rows,
        }

    # --- RQ3: Non-Confounded Causal Role of ACSs ---
    if "rq3" in stages:
        if primary_whole_int is None:
            primary_whole_int = run_whole_soup_chamber_condition(
                label="rq3_baseline_cyclic",
                out_dir=out_dir / "rq3_baseline_cyclic",
                kb_path=paths["semchem_kb"],
                rules_path=paths["semchem_rules"],
                holdout_targets=holdout_targets,
                train_treats=train_treats,
                target_firings=max_open_budget,
                max_ticks=args.chamber_ticks,
                select_mode="softmax",
                temperature=args.primary_temperature,
                food_feed_per_tick=args.food_feed_per_tick,
                k_lookahead=args.k,
                random_seed=args.seed,
            )

        acyclic_ctrl = run_whole_soup_chamber_condition(
            label="rq3_acyclic_control",
            out_dir=out_dir / "rq3_acyclic_control",
            kb_path=paths["semchem_kb"],
            rules_path=paths["semchem_rules"],
            holdout_targets=holdout_targets,
            train_treats=train_treats,
            target_firings=max_open_budget,
            max_ticks=args.chamber_ticks,
            select_mode="softmax",
            temperature=args.primary_temperature,
            food_feed_per_tick=args.food_feed_per_tick,
            disable_cycles=True,
            k_lookahead=args.k,
            random_seed=args.seed,
        )

        base_dir = Path(primary_whole_int["out_dir"])
        base_events = load_events_jsonl(base_dir / "events.jsonl")
        base_acs_report = json.loads((base_dir / "acs_report.json").read_text(encoding="utf-8"))
        rule_space = SpaceIndex(k_lookahead=args.k)
        rule_space.load_kb(paths["semchem_kb"])
        rule_space.load_rules(paths["semchem_rules"], rule_tv_source="intensional")

        ablation_plan = select_rq3_upstream_ablation_sets(rule_space, base_events, base_acs_report)

        rq3_rows = [
            {
                "name": f"Baseline Cyclic Softmax (tau={args.primary_temperature:g})",
                "work": primary_whole_int["actual_firings"],
                "inf_sec": primary_whole_int["active_inference_sec"],
                "holdout_eval": primary_whole_int["holdout_eval"],
                "active_acs": primary_whole_int["acs_summary"].get("active_acs_count", 0),
                "mean_min_rule_s": primary_whole_int["derivation_trace"]["overall"]["mean_first_min_rule_s"],
            },
            {
                "name": "Control 1: Acyclic Chamber (--disable-cycles)",
                "work": acyclic_ctrl["actual_firings"],
                "inf_sec": acyclic_ctrl["active_inference_sec"],
                "holdout_eval": acyclic_ctrl["holdout_eval"],
                "active_acs": acyclic_ctrl["acs_summary"].get("active_acs_count", 0),
                "mean_min_rule_s": acyclic_ctrl["derivation_trace"]["overall"]["mean_first_min_rule_s"],
            },
        ]

        acs_abl_run: dict[str, Any] | None = None
        ctrl_abl_run: dict[str, Any] | None = None
        if ablation_plan["ablation_rule_count"] > 0:
            acs_abl_run = run_whole_soup_chamber_condition(
                label="rq3_ablate_acs_upstream",
                out_dir=out_dir / "rq3_ablate_acs_upstream",
                kb_path=paths["semchem_kb"],
                rules_path=paths["semchem_rules"],
                holdout_targets=holdout_targets,
                train_treats=train_treats,
                target_firings=max_open_budget,
                max_ticks=args.chamber_ticks,
                select_mode="softmax",
                temperature=args.primary_temperature,
                food_feed_per_tick=args.food_feed_per_tick,
                disabled_rules=set(ablation_plan["acs_upstream_rules"]),
                k_lookahead=args.k,
                random_seed=args.seed,
            )
            ctrl_abl_run = run_whole_soup_chamber_condition(
                label="rq3_ablate_matched_non_acs",
                out_dir=out_dir / "rq3_ablate_matched_non_acs",
                kb_path=paths["semchem_kb"],
                rules_path=paths["semchem_rules"],
                holdout_targets=holdout_targets,
                train_treats=train_treats,
                target_firings=max_open_budget,
                max_ticks=args.chamber_ticks,
                select_mode="softmax",
                temperature=args.primary_temperature,
                food_feed_per_tick=args.food_feed_per_tick,
                disabled_rules=set(ablation_plan["matched_non_acs_rules"]),
                k_lookahead=args.k,
                random_seed=args.seed,
            )
            n_ab = ablation_plan["ablation_rule_count"]
            rq3_rows.extend(
                [
                    {
                        "name": f"Control 2A: Ablate {n_ab} Upstream Non-Treats ACS Rules",
                        "work": acs_abl_run["actual_firings"],
                        "inf_sec": acs_abl_run["active_inference_sec"],
                        "holdout_eval": acs_abl_run["holdout_eval"],
                        "active_acs": acs_abl_run["acs_summary"].get("active_acs_count", 0),
                        "mean_min_rule_s": acs_abl_run["derivation_trace"]["overall"]["mean_first_min_rule_s"],
                    },
                    {
                        "name": f"Control 2B: Ablate {n_ab} Activity-Matched Non-ACS Rules",
                        "work": ctrl_abl_run["actual_firings"],
                        "inf_sec": ctrl_abl_run["active_inference_sec"],
                        "holdout_eval": ctrl_abl_run["holdout_eval"],
                        "active_acs": ctrl_abl_run["acs_summary"].get("active_acs_count", 0),
                        "mean_min_rule_s": ctrl_abl_run["derivation_trace"]["overall"]["mean_first_min_rule_s"],
                    },
                ]
            )

        report["rq3"] = {
            "baseline_cyclic": primary_whole_int,
            "acyclic_control": acyclic_ctrl,
            "ablation_plan": ablation_plan,
            "ablate_acs_upstream": acs_abl_run,
            "ablate_matched_non_acs": ctrl_abl_run,
            "rows": rq3_rows,
        }

    report_path = out_dir / "benchmark_report.json"
    summary_md_path = out_dir / "benchmark_summary.md"
    md_text = render_markdown_summary(report)
    report["outputs"] = {
        "benchmark_report_json": str(report_path),
        "benchmark_summary_md": str(summary_md_path),
    }
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    summary_md_path.write_text(md_text, encoding="utf-8")
    print(md_text)


if __name__ == "__main__":
    main()
