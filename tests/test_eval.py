"""Unit tests for holdout evaluation, derivation tracing, RQ3 ablation, and PeTTaChainer harness."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from semchem import (
    HoldoutTarget,
    LoggedEvent,
    SpaceIndex,
    build_pettachainer_bench_metta,
    evaluate_treats_predictions,
    load_holdout_targets,
    merge_novel_treats_predictions,
    parse_pettachainer_bench_stdout,
    run_pettachainer_benchmark,
    select_rq3_upstream_ablation_sets,
    trace_holdout_derivations,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestEvalMetricsAndTracing(unittest.TestCase):
    def setUp(self) -> None:
        self.targets = [
            HoldoutTarget("Treats", "N_C1", "Drug1", "N_D1", "Migraine", "obvious", "tier1_obvious"),
            HoldoutTarget("Treats", "N_C2", "Drug2", "N_D1", "Migraine", "non-obvious", "tier2_direct_2hop"),
            HoldoutTarget("Treats", "N_C3", "Drug3", "N_D2", "Epilepsy", "non-obvious", "tier3_distant_creative"),
            HoldoutTarget("Treats", "N_C4", "Drug4", "N_D2", "Epilepsy", "non-obvious", "tier3_distant_creative"),
        ]
        self.train_treats = {("N_CTRAIN", "N_D1")}

    def test_evaluate_treats_predictions_excludes_train_and_stratifies_tiers(self) -> None:
        preds = {
            ("N_CTRAIN", "N_D1"): (0.99, 0.99),  # training edge -> must be filtered out
            ("N_C1", "N_D1"): (0.80, 0.80),  # sc=0.64 -> rank 1 in D1, global rank 1
            ("N_C_FP", "N_D1"): (0.70, 0.70),  # sc=0.49 -> rank 2 in D1, global rank 2
            ("N_C2", "N_D1"): (0.50, 0.50),  # sc=0.25 -> rank 3 in D1, global rank 3
            ("N_C3", "N_D2"): (0.30, 0.40),  # sc=0.12 -> rank 1 in D2, global rank 4
            ("N_C_ZERO", "N_D2"): (0.0, 0.8),  # zero strength -> ignored
        }
        ev = evaluate_treats_predictions(
            preds,
            self.targets,
            self.train_treats,
            global_ks=(2, 5),
            per_disease_ks=(1, 3),
        )
        self.assertEqual(ev["novel_predictions_count"], 4)
        self.assertEqual(ev["recovered_total"], 3)
        self.assertAlmostEqual(ev["recall_total"], 0.75)
        # RR: N_C1=1.0, N_C2=1/3, N_C3=1.0, N_C4=0.0 => sum = 7/3 => MRR = (7/3)/4 = 7/12
        self.assertAlmostEqual(ev["mrr_overall"], 7.0 / 12.0, places=5)
        self.assertEqual(ev["by_tier"]["tier1_obvious"]["recovered"], 1)
        self.assertEqual(ev["by_tier"]["tier2_direct_2hop"]["recovered"], 1)
        self.assertEqual(ev["by_tier"]["tier3_distant_creative"]["recovered"], 1)
        self.assertEqual(ev["per_disease_ranking"]["hits@1"], 2)
        self.assertEqual(ev["global_ranking"]["hits@2"], 1)

    def test_merge_novel_treats_predictions(self) -> None:
        m = merge_novel_treats_predictions(
            [
                {("N_C1", "N_D1"): (0.4, 0.5)},
                {("N_C1", "N_D1"): (0.6, 0.5), ("N_C3", "N_D2"): (0.2, 0.4)},
            ]
        )
        self.assertEqual(m[("N_C1", "N_D1")], (0.6, 0.5))
        self.assertEqual(m[("N_C3", "N_D2")], (0.2, 0.4))

    def test_trace_holdout_derivations_and_acs_support(self) -> None:
        events = [
            LoggedEvent(
                tick=1,
                seq=1,
                chamber="CH",
                rule_id="R_WEAK",
                rule_shape="shape-a",
                rule_tv=(0.18, 0.50),
                reactants=(("CompoundBindsGene", "N_C3", "N_G1"),),
                reactant_is_food=(True,),
                product_key=("CompoundBindsGene", "N_C3", "N_G2"),
                product_edge_id="ED_1",
                product_is_food=False,
                product_is_new=True,
                delta_stv=(0.15, 0.4),
                is_cyclic_feedback=False,
                is_refire=False,
                effectively_modified=True,
            ),
            LoggedEvent(
                tick=2,
                seq=2,
                chamber="CH",
                rule_id="R_LOOP_FB",
                rule_shape="shape-a",
                rule_tv=(0.35, 0.60),
                reactants=(("CompoundBindsGene", "N_C3", "N_G2"),),
                reactant_is_food=(False,),
                product_key=("CompoundBindsGene", "N_C3", "N_G1"),
                product_edge_id="E_1",
                product_is_food=True,
                product_is_new=False,
                delta_stv=(0.01, 0.02),
                is_cyclic_feedback=True,
                is_refire=False,
                effectively_modified=True,
            ),
            LoggedEvent(
                tick=3,
                seq=3,
                chamber="CH",
                rule_id="R_OUT_TREATS",
                rule_shape="shape-c",
                rule_tv=(0.65, 0.90),
                reactants=(
                    ("CompoundBindsGene", "N_C3", "N_G2"),
                    ("DiseaseAssociatesGene", "N_D2", "N_G2"),
                ),
                reactant_is_food=(False, True),
                product_key=("Treats", "N_C3", "N_D2"),
                product_edge_id="ED_2",
                product_is_food=False,
                product_is_new=True,
                delta_stv=(0.10, 0.35),
                is_cyclic_feedback=False,
                is_refire=False,
                effectively_modified=True,
            ),
        ]
        acs_rep = {
            "candidates": [
                {"acs_id": "ACS_1", "is_active_acs": True, "rules": ["R_WEAK", "R_LOOP_FB"]}
            ]
        }
        trace = trace_holdout_derivations(events, self.targets, acs_rep)
        self.assertEqual(trace["overall"]["recovered_traced"], 1)
        rec = trace["recovered_targets_trace"][0]
        self.assertEqual(rec["src_sym"], "N_C3")
        self.assertEqual(rec["first_hops"], 2)
        self.assertAlmostEqual(rec["first_min_rule_s"], 0.18)
        self.assertAlmostEqual(rec["max_bottleneck_rule_s"], 0.18)
        self.assertTrue(rec["touches_active_acs"])

    def test_rq3_upstream_ablation_never_ablates_treats_conclusion_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            kb_p = tmp / "kb.metta"
            rules_p = tmp / "rules.metta"
            kb_p.write_text(
                "(sem-graph G_t)\n"
                "(sem-node G_t N_C1)\n(sem-node-kind N_C1 Compound)\n"
                "(sem-node G_t N_G1)\n(sem-node-kind N_G1 Gene)\n"
                "(sem-node G_t N_D1)\n(sem-node-kind N_D1 Disease)\n"
                "(sem-edge G_t E_1 CompoundBindsGene N_C1 N_G1)\n"
                "(sem-edge-tv G_t E_1 stv 0.9 0.9)\n",
                encoding="utf-8",
            )
            rules_p.write_text(
                "(sem-rule R_TREATS_IN_ACS)\n(rule-shape R_TREATS_IN_ACS shape-a)\n"
                "(rule-lhs R_TREATS_IN_ACS (sem-edge G_t ?e1 CompoundBindsGene ?x N_G1))\n"
                "(rule-rhs R_TREATS_IN_ACS (sem-edge G_t ?e2 Treats ?x N_D1))\n"
                "(rule-tv R_TREATS_IN_ACS intensional-implication 0.5 0.6)\n"
                "(sem-rule R_UPSTREAM_ACS)\n(rule-shape R_UPSTREAM_ACS shape-a)\n"
                "(rule-lhs R_UPSTREAM_ACS (sem-edge G_t ?e1 Treats ?x N_D1))\n"
                "(rule-rhs R_UPSTREAM_ACS (sem-edge G_t ?e2 CompoundBindsGene ?x N_G1))\n"
                "(rule-tv R_UPSTREAM_ACS intensional-implication 0.5 0.6)\n"
                "(sem-rule R_CTRL_NON_ACS)\n(rule-shape R_CTRL_NON_ACS shape-a)\n"
                "(rule-lhs R_CTRL_NON_ACS (sem-edge G_t ?e1 CompoundBindsGene ?x N_G1))\n"
                "(rule-rhs R_CTRL_NON_ACS (sem-edge G_t ?e2 CompoundResembles ?x N_C1))\n"
                "(rule-tv R_CTRL_NON_ACS intensional-implication 0.5 0.6)\n",
                encoding="utf-8",
            )
            space = SpaceIndex()
            space.load_kb(kb_p)
            space.load_rules(rules_p)

            def _mk_ev(seq: int, rid: str) -> LoggedEvent:
                return LoggedEvent(
                    tick=1,
                    seq=seq,
                    chamber="CH",
                    rule_id=rid,
                    rule_shape="shape-a",
                    rule_tv=(0.5, 0.6),
                    reactants=(("CompoundBindsGene", "N_C1", "N_G1"),),
                    reactant_is_food=(True,),
                    product_key=("CompoundBindsGene", "N_C1", "N_G1"),
                    product_edge_id="E_1",
                    product_is_food=True,
                    product_is_new=False,
                    delta_stv=(0.01, 0.01),
                    is_cyclic_feedback=False,
                    is_refire=False,
                    effectively_modified=True,
                )

            events = [
                _mk_ev(1, "R_TREATS_IN_ACS"),
                _mk_ev(2, "R_TREATS_IN_ACS"),
                _mk_ev(3, "R_UPSTREAM_ACS"),
                _mk_ev(4, "R_UPSTREAM_ACS"),
                _mk_ev(5, "R_UPSTREAM_ACS"),
                _mk_ev(6, "R_CTRL_NON_ACS"),
                _mk_ev(7, "R_CTRL_NON_ACS"),
                _mk_ev(8, "R_CTRL_NON_ACS"),
            ]
            acs_rep = {
                "candidates": [
                    {
                        "acs_id": "ACS_1",
                        "is_active_acs": True,
                        "rules": ["R_TREATS_IN_ACS", "R_UPSTREAM_ACS"],
                    }
                ]
            }
            plan = select_rq3_upstream_ablation_sets(space, events, acs_rep)
            self.assertEqual(plan["protected_treats_rules_in_active_acs"], ["R_TREATS_IN_ACS"])
            self.assertEqual(plan["acs_upstream_rules"], ["R_UPSTREAM_ACS"])
            self.assertEqual(plan["matched_non_acs_rules"], ["R_CTRL_NON_ACS"])
            self.assertEqual(plan["acs_upstream_total_firings"], 3)
            self.assertEqual(plan["matched_non_acs_total_firings"], 3)

    def test_pettachainer_metta_generator_parser_and_cli_orchestrator(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            pc_kb = tmp / "pc_kb.metta"
            pc_rules = tmp / "pc_rules.metta"
            pc_kb.write_text(
                "!(compileadd hetionetKb (: E_1 (CompoundBindsGene N_C1 N_G1) (STV 0.9 0.9)))\n",
                encoding="utf-8",
            )
            pc_rules.write_text(
                "!(compileadd hetionetKb (: R_A_1 (Implication (CompoundBindsGene $x N_G1) (Treats $x N_D1)) (STV 0.4 0.5)))\n",
                encoding="utf-8",
            )
            bwd_script = build_pettachainer_bench_metta(
                script_path=tmp / "sub" / "bwd.metta",
                pettachainer_metta_dir=Path("/home/manhin/Dev/PeTTaChainer/pettachainer/metta"),
                pc_kb_path=pc_kb,
                pc_rules_path=pc_rules,
                disease_syms=["N_D1", "N_D2"],
                mode="backward",
                budgets=[0, 2, 10],
            )
            self.assertIn("!(set-evidence-confidence-k 10.0)", bwd_script)
            self.assertIn("query-many-refs 8 hetionetKb", bwd_script)  # incremental delta 10 - 2 = 8

            fwd_script = build_pettachainer_bench_metta(
                script_path=tmp / "sub" / "fwd.metta",
                pettachainer_metta_dir=Path("/home/manhin/Dev/PeTTaChainer/pettachainer/metta"),
                pc_kb_path=pc_kb,
                pc_rules_path=pc_rules,
                disease_syms=["N_D1", "N_D2"],
                mode="forward",
                budgets=[10, 30],
            )
            self.assertIn("(if (is-ground $type)", fwd_script)
            self.assertIn("Implication BiImplication ForAll", fwd_script)
            self.assertIn("(forward-chain 10 hetionetKb $seeds)", fwd_script)
            self.assertIn("(forward-chain 20 hetionetKb ())", fwd_script)

            # Verify partial checkpoint salvage on timeout
            fake_swipl = tmp / "fake_swipl.py"
            fake_swipl.write_text(
                "#!/usr/bin/env python3\n"
                "import sys, time\n"
                "print('(BENCH_TIME compile_start 1.0)', flush=True)\n"
                "print('(BENCH_TIME after_kb_facts 1.1)', flush=True)\n"
                "print('(BENCH_TIME after_rules 1.5)', flush=True)\n"
                "print('(BENCH_FWD_META cum_units 10 delta_units 10 changed_count 1 t0 1.5 t1 1.7 "
                "metrics ((query-metric row-computes 10)))', flush=True)\n"
                "print('(BENCH_ANS 10 N_C1 N_D1 0.36 0.45)', flush=True)\n"
                "time.sleep(10)\n",
                encoding="utf-8",
            )
            fake_swipl.chmod(0o755)
            partial_res = run_pettachainer_benchmark(
                out_dir=tmp / "pc_timeout_salvage",
                pc_kb_path=pc_kb,
                pc_rules_path=pc_rules,
                disease_syms=["N_D1"],
                holdout_targets=self.targets[:1],
                train_treats_pairs=set(),
                mode="forward",
                budgets=[10, 30],
                swipl_bin=str(fake_swipl),
                ulimit_v_kb=0,
                timeout_sec=1,
                allow_partial_on_timeout=True,
            )
            self.assertEqual(partial_res["status"], "timed_out")
            self.assertEqual(len(partial_res["checkpoints"]), 1)
            self.assertEqual(partial_res["checkpoints"][0]["cum_row_computes"], 10)
            self.assertTrue((tmp / "pc_timeout_salvage" / "pc_forward_result.json").exists())

            fake_stdout = (
                "(BENCH_TIME compile_start 100.0)\n"
                "(BENCH_TIME after_kb_facts 100.5)\n"
                "(BENCH_TIME after_rules 102.0)\n"
                "(BENCH_BWD_META cum_steps 0 delta_steps 0 t0 102.0 t1 102.1 status ran-out "
                "metrics ((query-metric expansions 0) (query-metric row-computes 0)))\n"
                "(BENCH_BWD_META cum_steps 2 delta_steps 2 t0 102.1 t1 102.4 status ran-out "
                "metrics ((query-metric expansions 2) (query-metric row-computes 14)))\n"
                "(BENCH_ANS 2 N_C1 N_D1 0.36 0.45)\n"
                "(BENCH_BWD_META cum_steps 10 delta_steps 8 t0 102.4 t1 103.2 status did-not-run-out "
                "metrics ((query-metric expansions 8) (query-metric row-computes 41)))\n"
                "(BENCH_ANS 10 N_C1 N_D1 0.36 0.45)\n"
                "(BENCH_ANS 10 N_C2 N_D1 0.25 0.30)\n"
            )
            parsed = parse_pettachainer_bench_stdout(fake_stdout, mode="backward")
            self.assertAlmostEqual(parsed["compile_timing"]["total_compile_sec"], 2.0)
            self.assertEqual(len(parsed["checkpoints"]), 3)
            cp10 = parsed["checkpoints"][2]
            self.assertEqual(cp10["budget"], 10)
            self.assertEqual(cp10["cum_metrics"]["expansions"], 10)
            self.assertEqual(cp10["cum_metrics"]["row_computes"], 55)
            self.assertEqual(len(cp10["predictions"]), 2)

            # End-to-end synthetic CLI check of run_pilot_benchmark.py (--skip-pettachainer)
            sc_kb = tmp / "sc_kb.metta"
            sc_rules = tmp / "sc_rules.metta"
            hold_json = tmp / "holdout.json"
            sc_kb.write_text(
                "(sem-graph G_t)\n"
                "(sem-node G_t N_C1)\n(sem-node-kind N_C1 Compound)\n(sem-node-label N_C1 \"Drug1\")\n"
                "(sem-node G_t N_G1)\n(sem-node-kind N_G1 Gene)\n(sem-node-label N_G1 \"Gene1\")\n"
                "(sem-node G_t N_D1)\n(sem-node-kind N_D1 Disease)\n(sem-node-label N_D1 \"Migraine\")\n"
                "(sem-edge G_t E_1 CompoundBindsGene N_C1 N_G1)\n(sem-edge-tv G_t E_1 stv 0.9 0.9)\n"
                "(sem-edge G_t E_2 DiseaseAssociatesGene N_D1 N_G1)\n(sem-edge-tv G_t E_2 stv 0.9 0.9)\n",
                encoding="utf-8",
            )
            sc_rules.write_text(
                "(sem-rule R_A_1)\n(rule-shape R_A_1 shape-a)\n"
                "(rule-lhs R_A_1 (sem-edge G_t ?e1 CompoundBindsGene ?x N_G1))\n"
                "(rule-rhs R_A_1 (sem-edge G_t ?e2 Treats ?x N_D1))\n"
                "(rule-tv R_A_1 intensional-implication 0.4 0.5)\n"
                "(rule-tv R_A_1 extensional-implication 0.0 0.5)\n"
                "(sem-rule R_A_FB)\n(rule-shape R_A_FB shape-a)\n"
                "(rule-lhs R_A_FB (sem-edge G_t ?e1 Treats ?x N_D1))\n"
                "(rule-rhs R_A_FB (sem-edge G_t ?e2 CompoundBindsGene ?x N_G1))\n"
                "(rule-tv R_A_FB intensional-implication 0.5 0.6)\n"
                "(sem-rule R_A_EXT)\n(rule-shape R_A_EXT shape-a)\n"
                "(rule-lhs R_A_EXT (sem-edge G_t ?e1 CompoundBindsGene ?x N_G1))\n"
                "(rule-rhs R_A_EXT (sem-edge G_t ?e2 CompoundResembles ?x N_C1))\n"
                "(rule-tv R_A_EXT intensional-implication 0.4 0.5)\n"
                "(rule-tv R_A_EXT extensional-implication 0.3 0.5)\n",
                encoding="utf-8",
            )
            hold_json.write_text(
                json.dumps(
                    [
                        {
                            "relation": "Treats",
                            "src_sym": "N_C1",
                            "src_label": "Drug1",
                            "dst_sym": "N_D1",
                            "dst_label": "Migraine",
                            "difficulty": "non-obvious",
                            "tier": "tier3_distant_creative",
                        }
                    ]
                ),
                encoding="utf-8",
            )
            loaded = load_holdout_targets(hold_json)
            self.assertEqual(len(loaded), 1)

            bench_out = tmp / "bench_out"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "run_pilot_benchmark.py"),
                    "--preset",
                    "custom",
                    "--skip-pettachainer",
                    "--kb",
                    str(sc_kb),
                    "--holdout",
                    str(hold_json),
                    "--semchem-rules",
                    str(sc_rules),
                    "--fallback-firings",
                    "10",
                    "--temperatures",
                    "2.0",
                    "--chamber-ticks",
                    "4",
                    "--out-dir",
                    str(bench_out),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Pilot Benchmark Report", proc.stdout)
            self.assertTrue((bench_out / "benchmark_report.json").exists())
            self.assertTrue((bench_out / "benchmark_summary.md").exists())


if __name__ == "__main__":
    unittest.main()
