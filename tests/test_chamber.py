"""Unit and determinism tests for the Semantic Chemistry reaction chamber."""

from __future__ import annotations

import json
import math
import random
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from semchem import (
    ACSDetector,
    ACSDetectorConfig,
    ChamberConfig,
    ReactionChamber,
    SpaceIndex,
    candidate_logit_score,
    conjunct_stvs,
    counts_to_stv,
    deduce_stv,
    safe_logit,
    softmax_select_without_replacement,
    stv_to_counts,
)


SYNTHETIC_KB = """\
;; Synthetic test KB
(sem-graph G_test)
(sem-node G_test N_C1)
(sem-node-kind N_C1 Compound)
(sem-node-label N_C1 "DrugA")
(sem-node G_test N_C2)
(sem-node-kind N_C2 Compound)
(sem-node-label N_C2 "DrugB")
(sem-node G_test N_G1)
(sem-node-kind N_G1 Gene)
(sem-node-label N_G1 "Gene1")
(sem-node G_test N_P1)
(sem-node-kind N_P1 Pathway)
(sem-node-label N_P1 "Path1")
(sem-node G_test N_D1)
(sem-node-kind N_D1 Disease)
(sem-node-label N_D1 "Migraine")
(sem-node G_test N_D2)
(sem-node-kind N_D2 Disease)
(sem-node-label N_D2 "Epilepsy")

(sem-edge G_test E_1 CompoundBindsGene N_C1 N_G1)
(sem-edge-tv G_test E_1 stv 0.9 0.9)
(sem-edge G_test E_2 DiseaseAssociatesGene N_D1 N_G1)
(sem-edge-tv G_test E_2 stv 0.9 0.9)
(sem-edge G_test E_3 GeneInPathway N_G1 N_P1)
(sem-edge-tv G_test E_3 stv 0.9 0.9)
(sem-edge G_test E_4 CompoundResembles N_C2 N_C1)
(sem-edge-tv G_test E_4 stv 0.9 0.9)
(sem-edge G_test E_5 CompoundResembles N_C1 N_C2)
(sem-edge-tv G_test E_5 stv 0.9 0.9)
(sem-edge G_test E_6 Treats N_C2 N_D2)
(sem-edge-tv G_test E_6 stv 0.9 0.9)
"""

SYNTHETIC_RULES = """\
;; Synthetic Shape-A + 2-hop Shape-C + 3-hop Shape-C + cyclic loop rules
(sem-rule R_A_1)
(rule-shape R_A_1 shape-a)
(rule-lhs R_A_1 (sem-edge G_test ?e1 CompoundBindsGene ?x N_G1))
(rule-rhs R_A_1 (sem-edge G_test ?e2 Treats ?x N_D1))
(rule-tv R_A_1 intensional-implication 0.4 0.5)
(rule-tv R_A_1 extensional-implication 0.0 0.5)

(sem-rule R_A_2)
(rule-shape R_A_2 shape-a)
(rule-lhs R_A_2 (sem-edge G_test ?e1 Treats ?x N_D1))
(rule-rhs R_A_2 (sem-edge G_test ?e2 Treats ?x N_D2))
(rule-tv R_A_2 intensional-implication 0.6 0.6)
(rule-tv R_A_2 extensional-implication 0.2 0.6)

(sem-rule R_A_3)
(rule-shape R_A_3 shape-a)
(rule-lhs R_A_3 (sem-edge G_test ?e1 Treats ?x N_D2))
(rule-rhs R_A_3 (sem-edge G_test ?e2 CompoundBindsGene ?x N_G1))
(rule-tv R_A_3 intensional-implication 0.7 0.6)
(rule-tv R_A_3 extensional-implication 0.3 0.6)

;; Self-resemblance guard test: applied to CompoundResembles(N_C1, N_C2) would try (N_C1, N_C1)
(sem-rule R_A_SELF)
(rule-shape R_A_SELF shape-a)
(rule-lhs R_A_SELF (sem-edge G_test ?e1 CompoundResembles ?x N_C2))
(rule-rhs R_A_SELF (sem-edge G_test ?e2 CompoundResembles ?x N_C1))
(rule-tv R_A_SELF intensional-implication 0.8 0.8)
(rule-tv R_A_SELF extensional-implication 0.8 0.8)

;; 2-hop forward Shape-C rule ending with ?y)): CompoundResembles(?x, ?z1) ^ Treats(?z1, ?y) ==> Treats(?x, ?y)
(sem-rule R_C_FWD)
(rule-shape R_C_FWD shape-c)
(rule-lhs R_C_FWD (, (sem-edge G_test ?e1 CompoundResembles ?x ?z1) (sem-edge G_test ?e2 Treats ?z1 ?y)))
(rule-rhs R_C_FWD (sem-edge G_test ?e3 Treats ?x ?y))
(rule-tv R_C_FWD intensional-implication 0.85 0.95)
(rule-tv R_C_FWD extensional-implication 0.6 0.95)

;; 2-hop Shape-C rule: CompoundBindsGene(?x, ?z1) ^ DiseaseAssociatesGene(?y, ?z1) ==> Treats(?x, ?y)
(sem-rule R_C_2HOP)
(rule-shape R_C_2HOP shape-c)
(rule-lhs R_C_2HOP (, (sem-edge G_test ?e1 CompoundBindsGene ?x ?z1) (sem-edge G_test ?e2 DiseaseAssociatesGene ?y ?z1)))
(rule-rhs R_C_2HOP (sem-edge G_test ?e3 Treats ?x ?y))
(rule-tv R_C_2HOP intensional-implication 0.65 0.9)
(rule-tv R_C_2HOP extensional-implication 0.25 0.9)

;; 3-hop Shape-C rule: CompoundResembles(?x, ?z1) ^ CompoundBindsGene(?z1, ?z2) ^ DiseaseAssociatesGene(?y, ?z2) ==> Treats(?x, ?y)
(sem-rule R_C_3HOP)
(rule-shape R_C_3HOP shape-c)
(rule-lhs R_C_3HOP (, (sem-edge G_test ?e1 CompoundResembles ?x ?z1) (sem-edge G_test ?e2 CompoundBindsGene ?z1 ?z2) (sem-edge G_test ?e3 DiseaseAssociatesGene ?y ?z2)))
(rule-rhs R_C_3HOP (sem-edge G_test ?e4 Treats ?x ?y))
(rule-tv R_C_3HOP intensional-implication 0.5 0.8)
(rule-tv R_C_3HOP extensional-implication 0.1 0.8)

;; Zero-strength intensional rule (skipped by default)
(sem-rule R_A_ZERO)
(rule-shape R_A_ZERO shape-a)
(rule-lhs R_A_ZERO (sem-edge G_test ?e1 CompoundBindsGene ?x N_G1))
(rule-rhs R_A_ZERO (sem-edge G_test ?e2 Treats ?x N_D2))
(rule-tv R_A_ZERO intensional-implication 0.0 0.5)
(rule-tv R_A_ZERO extensional-implication 0.5 0.5)
"""


class TestPLNMath(unittest.TestCase):
    def test_stv_counts_roundtrip(self) -> None:
        for s, c in [(0.9, 0.9), (0.5, 0.25), (0.12, 0.41), (1.0, 0.8)]:
            wp, wm = stv_to_counts(s, c, k=10.0)
            s2, c2 = counts_to_stv(wp, wm, k=10.0)
            self.assertAlmostEqual(s, s2, places=9)
            self.assertAlmostEqual(c, c2, places=9)

    def test_deduction_and_conjunction(self) -> None:
        self.assertEqual(conjunct_stvs([(0.8, 0.7)]), (0.8, 0.7))
        sc = conjunct_stvs([(0.8, 0.7), (0.5, 0.9)])
        self.assertAlmostEqual(sc[0], 0.4)
        self.assertAlmostEqual(sc[1], 0.7)
        s_out, c_out = deduce_stv([(0.9, 0.9)], (0.2, 0.5), hop_damp=0.9)
        self.assertAlmostEqual(s_out, 0.18)
        self.assertAlmostEqual(c_out, 0.405)

    def test_safe_logit_and_softmax_distribution(self) -> None:
        self.assertTrue(math.isfinite(safe_logit(1.0)))
        self.assertTrue(math.isfinite(safe_logit(0.0)))
        score_hi = candidate_logit_score((0.99, 0.8), [(0.9, 0.9)])
        score_lo = candidate_logit_score((0.12, 0.41), [(0.9, 0.9)])
        self.assertGreater(score_hi, score_lo)

        # Verify Gumbel-Top-K matches exact categorical softmax probabilities
        scores = [2.0, 1.0, 0.0]
        tau = 1.5
        raw_w = [math.exp(s / tau) for s in scores]
        expected_p = [w / sum(raw_w) for w in raw_w]
        rng = random.Random(12345)
        counts: Counter[int] = Counter()
        n_trials = 6000
        for _ in range(n_trials):
            picked = softmax_select_without_replacement(scores, budget=1, temperature=tau, rng=rng)
            counts[picked[0]] += 1
        for i, ep in enumerate(expected_p):
            emp = counts[i] / n_trials
            self.assertAlmostEqual(emp, ep, delta=0.025)


class TestChamberMechanics(unittest.TestCase):
    def _build_space(
        self,
        tmp: Path,
        disabled_rules: set[str] | None = None,
        rule_tv_source: str = "intensional",
    ) -> tuple[SpaceIndex, Path, Path]:
        kb_p = tmp / "kb.metta"
        rules_p = tmp / "rules.metta"
        kb_p.write_text(SYNTHETIC_KB, encoding="utf-8")
        rules_p.write_text(SYNTHETIC_RULES, encoding="utf-8")
        space = SpaceIndex(k_lookahead=10.0, c_max=0.99)
        space.load_kb(kb_p)
        space.load_rules(rules_p, rule_tv_source=rule_tv_source, disabled_rules=disabled_rules)
        return space, kb_p, rules_p

    def test_shape_c_2hop_and_3hop_and_no_self_resemblance(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            space, kb_p, rules_p = self._build_space(tmp)
            self.assertEqual(space.load_stats["rules_skipped_zero_strength"], 1)

            cfg = ChamberConfig(
                ticks=5,
                select_mode="all",
                food_feed_per_tick=0,
                revise_food=True,
                cycle_damp=0.25,
                emit_metta_events=True,
            )
            res = ReactionChamber(space, cfg).run(tmp / "run", kb_p, rules_p)
            events = [json.loads(l) for l in res.events_path.read_text(encoding="utf-8").splitlines()]

            # 2-hop R_C_2HOP must derive Treats(N_C1, N_D1) and 3-hop R_C_3HOP must derive Treats(N_C2, N_D1)
            self.assertIn(("Treats", "N_C1", "N_D1"), space.molecules)
            self.assertIn(("Treats", "N_C2", "N_D1"), space.molecules)
            # Self-resemblance CompoundResembles(N_C1, N_C1) must be filtered out
            self.assertNotIn(("CompoundResembles", "N_C1", "N_C1"), space.molecules)

            # Both R_A_1 and R_C_2HOP independently derived Treats(N_C1, N_D1) -> confidence boosted above either alone!
            m_c1_d1 = space.molecules[("Treats", "N_C1", "N_D1")]
            self.assertGreaterEqual(len(m_c1_d1.derivations), 2)
            s_only_c2, c_only_c2 = deduce_stv([(0.9, 0.9), (0.9, 0.9)], (0.65, 0.9), hop_damp=0.9)
            self.assertGreater(m_c1_d1.stv[1], c_only_c2)

            # Loop N_C1-binds-N_G1 -> Treats(N_C1, N_D1) -> Treats(N_C1, N_D2) -> CompoundBindsGene(N_C1, N_G1)
            # closes back onto food edge E_1 and must be flagged as cyclic feedback!
            cyclic_events = [e for e in events if e["is_cyclic_feedback"]]
            self.assertTrue(len(cyclic_events) >= 1)
            self.assertTrue(any(e["rule_id"] == "R_A_3" and e["product"]["is_food"] for e in cyclic_events))

            # Verify events.metta and derived_semchem.metta were written
            self.assertTrue(res.events_metta_path is not None and res.events_metta_path.exists())
            self.assertTrue(res.derived_metta_path is not None and res.derived_metta_path.exists())

    def test_no_double_counting_and_fixed_point_convergence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            space, kb_p, rules_p = self._build_space(tmp)
            cfg = ChamberConfig(
                ticks=15,
                select_mode="all",
                food_feed_per_tick=0,
                revise_food=True,
                cycle_damp=0.25,
                min_stv_delta=1e-4,
            )
            res = ReactionChamber(space, cfg).run(tmp / "run", kb_p, rules_p)
            # Cycle must contract and settle well before tick 15 (zero firings on late ticks)
            last_tick = res.summary["per_tick"][-1]
            self.assertEqual(last_tick["firings"], 0)
            # Food edge E_1 must NOT blow up to c_max = 0.99 from self-looping
            e1 = space.molecules[("CompoundBindsGene", "N_C1", "N_G1")]
            self.assertLess(e1.stv[1], 0.95)

    def test_revise_food_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            space, kb_p, rules_p = self._build_space(tmp)
            cfg = ChamberConfig(ticks=6, select_mode="all", food_feed_per_tick=0, revise_food=False)
            res = ReactionChamber(space, cfg).run(tmp / "run", kb_p, rules_p)
            e1 = space.molecules[("CompoundBindsGene", "N_C1", "N_G1")]
            self.assertEqual(e1.stv, (0.9, 0.9))
            self.assertEqual(res.summary["totals"]["food_molecules_revised"], 0)

    def test_strict_determinism_all_select_modes(self) -> None:
        for mode in ("softmax", "uniform", "topk", "all"):
            for ff in (0, 2, -1):
                with tempfile.TemporaryDirectory() as td:
                    tmp = Path(td)
                    s1, kb1, r1 = self._build_space(tmp / "a" if False else tmp)
                    s2 = SpaceIndex(k_lookahead=10.0, c_max=0.99)
                    s2.load_kb(kb1)
                    s2.load_rules(r1)
                    cfg = ChamberConfig(
                        ticks=5,
                        budget_per_tick=3,
                        select_mode=mode,
                        food_feed_per_tick=ff,
                        random_seed=777,
                    )
                    res1 = ReactionChamber(s1, cfg).run(tmp / "run1", kb1, r1)
                    res2 = ReactionChamber(s2, cfg).run(tmp / "run2", kb1, r1)
                    self.assertEqual(
                        res1.summary["events_sha256"],
                        res2.summary["events_sha256"],
                        msg=f"Non-deterministic event log for mode={mode}, ff={ff}",
                    )
                    self.assertEqual(
                        res1.events_path.read_bytes(),
                        res2.events_path.read_bytes(),
                    )

    def test_ablation_disabled_rules_and_disease_seed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            space, kb_p, rules_p = self._build_space(tmp, disabled_rules={"R_C_2HOP", "R_C_3HOP"})
            self.assertEqual(space.load_stats["rules_skipped_disabled"], 2)
            cfg = ChamberConfig(
                ticks=4,
                select_mode="all",
                seed_mode="disease:migraine",
                seed_hops=2,
                food_feed_per_tick=0,
            )
            res = ReactionChamber(space, cfg).run(tmp / "run", kb_p, rules_p)
            events = [json.loads(l) for l in res.events_path.read_text(encoding="utf-8").splitlines()]
            fired_ids = {e["rule_id"] for e in events}
            self.assertNotIn("R_C_2HOP", fired_ids)
            self.assertNotIn("R_C_3HOP", fired_ids)
            self.assertIn("N_D1", res.summary["resolved_seed_entity"])

    def test_disable_cycles_enforces_strict_dag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "cyc").mkdir()
            (tmp / "dag").mkdir()
            s_cyc, kb_p, rules_p = self._build_space(tmp / "cyc")
            s_dag, _, _ = self._build_space(tmp / "dag")

            res_cyc = ReactionChamber(
                s_cyc,
                ChamberConfig(ticks=8, select_mode="all", food_feed_per_tick=0, disable_cycles=False),
            ).run(tmp / "out_cyc", kb_p, rules_p)
            self.assertGreater(res_cyc.summary["totals"]["cyclic_feedback_firings"], 0)

            res_dag = ReactionChamber(
                s_dag,
                ChamberConfig(ticks=8, select_mode="all", food_feed_per_tick=0, disable_cycles=True),
            ).run(tmp / "out_dag", kb_p, rules_p)
            self.assertEqual(res_dag.summary["totals"]["cyclic_feedback_firings"], 0)
            self.assertGreater(res_dag.summary["totals"]["cyclic_candidates_pruned"], 0)

            # Acyclic multi-hop derivations must still succeed
            self.assertIn(("Treats", "N_C1", "N_D1"), s_dag.molecules)
            self.assertIn(("Treats", "N_C1", "N_D2"), s_dag.molecules)

            acs_dag = ACSDetector(ACSDetectorConfig(export_metta=False), space=s_dag).run(
                res_dag.events_path, tmp / "out_dag"
            )
            self.assertEqual(acs_dag.report["raf_summary"]["ground_molecule_scc_count"], 0)
            self.assertEqual(acs_dag.report["raf_summary"]["active_acs_count"], 0)


if __name__ == "__main__":
    unittest.main()
