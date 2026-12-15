"""Unit and determinism tests for the Pass-1 domain-agnostic Event-Log ACS Detector."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from semchem import ACSDetector, ACSDetectorConfig


def _mk_event(
    tick: int,
    seq: int,
    rule_id: str,
    reactants: list[tuple[str, str, str, bool]],
    product: tuple[str, str, str, bool, bool],
    delta_stv: tuple[float, float] = (0.1, 0.1),
    rule_shape: str = "shape-a",
    is_cyclic: bool = False,
    is_refire: bool = False,
) -> dict[str, Any]:
    """Helper building a domain-agnostic chamber firing JSON object."""
    rel_p, u_p, v_p, p_food, p_new = product
    return {
        "tick": tick,
        "seq": seq,
        "chamber": "CH_test",
        "rule_id": rule_id,
        "rule_shape": rule_shape,
        "rule_tv": [0.5, 0.5],
        "rule_tv_ext": [0.2, 0.5],
        "score": 1.0,
        "reactants": [
            {
                "edge_id": f"E_{r}_{u}_{v}",
                "rel": r,
                "u": u,
                "v": v,
                "is_food": is_f,
                "stv": [0.9, 0.9],
            }
            for r, u, v, is_f in reactants
        ],
        "product": {
            "edge_id": f"E_{rel_p}_{u_p}_{v_p}",
            "rel": rel_p,
            "u": u_p,
            "v": v_p,
            "is_food": p_food,
            "is_new": p_new,
            "stv_before": None if p_new else [0.5, 0.5],
            "stv_after": [0.6, 0.6],
            "delta_stv": [delta_stv[0], delta_stv[1]],
        },
        "is_cyclic_feedback": is_cyclic,
        "is_refire": is_refire,
        "catalysts": [],
    }


def _write_events(path: Path, records: list[dict[str, Any]]) -> Path:
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    return path


class TestACSDetector(unittest.TestCase):
    def test_ungrounded_fantasy_loop_pruned_by_food_check(self) -> None:
        """Unicorn <-> Dragon loop with zero path from Food F must be rejected."""
        records = [
            # Real food reaction (1-hop dead end)
            _mk_event(1, 1, "R_FOOD", [("Alpha", "A", "B", True)], ("Beta", "A", "B", False, True)),
            # Ungrounded floating loop (is_food=False, never produced from food)
            _mk_event(1, 2, "R_U1", [("Myth", "Unicorn", "X", False)], ("Myth", "Dragon", "X", False, True)),
            _mk_event(2, 3, "R_U2", [("Myth", "Dragon", "X", False)], ("Myth", "Unicorn", "X", False, True)),
            _mk_event(3, 4, "R_U1", [("Myth", "Unicorn", "X", False)], ("Myth", "Dragon", "X", False, False)),
            _mk_event(4, 5, "R_U2", [("Myth", "Dragon", "X", False)], ("Myth", "Unicorn", "X", False, False)),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ev_p = _write_events(tmp / "events.jsonl", records)
            res = ACSDetector().run(ev_p, tmp / "out")
            rep = res.report
            self.assertEqual(rep["log_summary"]["ungrounded_events_filtered"], 4)
            self.assertEqual(rep["raf_summary"]["seeded_maxraf_rule_count"], 0)
            self.assertEqual(rep["raf_summary"]["candidate_scc_count"], 0)

    def test_core_vs_downstream_tail_and_strict_time_order(self) -> None:
        """SCC isolates feedback core {R1, R2} from one-way downstream tail {R3, R4} inside maxRAF."""
        records = [
            # Backward-time trap: R_EARLY fires on food M0 at tick 1, R_LATE revises M0 at tick 3;
            # R_LATE -> R_EARLY must NOT be added because t1=3 > t2=1!
            _mk_event(1, 1, "R_EARLY", [("RelA", "N1", "N2", True)], ("RelZ", "N1", "N2", False, True)),
            _mk_event(3, 10, "R_LATE", [("RelZ", "N1", "N2", False)], ("RelA", "N1", "N2", True, False)),

            # Genuine cross-relation 2-cycle {R1, R2} firing twice -> Active ACS!
            _mk_event(1, 2, "R1", [("RelA", "X", "Y", True)], ("RelB", "X", "Y", False, True)),
            _mk_event(2, 3, "R2", [("RelB", "X", "Y", False)], ("RelA", "X", "Y", True, False), is_cyclic=True),
            _mk_event(3, 4, "R1", [("RelA", "X", "Y", True)], ("RelB", "X", "Y", False, False), is_refire=True),
            _mk_event(4, 5, "R2", [("RelB", "X", "Y", False)], ("RelA", "X", "Y", True, False), is_cyclic=True, is_refire=True),

            # Downstream 1-way tail fed by R1's output RelB(X, Y): R3 -> R4 (never loops back)
            _mk_event(2, 6, "R3", [("RelB", "X", "Y", False)], ("RelC", "X", "Y", False, True)),
            _mk_event(3, 7, "R4", [("RelC", "X", "Y", False)], ("RelD", "X", "Y", False, True)),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ev_p = _write_events(tmp / "events.jsonl", records)
            res = ACSDetector(ACSDetectorConfig(activity_threshold=2)).run(ev_p, tmp / "out")
            rep = res.report

            # R_EARLY/R_LATE did NOT close (R_EARLY never fired after tick 3), so only {R1,R2} + tail {R3,R4} in maxRAF
            self.assertEqual(rep["raf_summary"]["seeded_maxraf_rule_count"], 4)
            self.assertEqual(rep["raf_summary"]["maxraf_core_rule_count"], 2)
            self.assertEqual(rep["raf_summary"]["maxraf_downstream_tail_rule_count"], 2)
            self.assertEqual(rep["raf_summary"]["candidate_scc_count"], 1)
            self.assertEqual(rep["raf_summary"]["active_acs_count"], 1)

            c = rep["candidates"][0]
            self.assertEqual(c["rules"], ["R1", "R2"])
            self.assertEqual(c["tier"], "cross-relation-2cycle")
            self.assertTrue(c["is_active_acs"])
            self.assertTrue(c["has_ground_closure"])
            self.assertTrue(c["directly_food_bootstrapped"])
            self.assertEqual(c["downstream_tail_rules"], ["R3", "R4"])
            self.assertEqual(c["activity"]["min_rule_firings"], 2)
            self.assertTrue(res.metta_path is not None and res.metta_path.exists())

    def test_sequential_birth_growth_and_optional_irrraf_extraction(self) -> None:
        """Verify [R1, R2, R3, R1, R4, R5, R1] across ticks 1..7 catches Tick-4 birth, Tick-7 growth, and both irrRAFs."""
        # Loop A: M1 --R1--> M2 --R2--> M3 --R3--> M1 (closes at Tick 4 when R1 fires again!)
        # Loop B: M1 --R1--> M2 (at Tick 4), plus M1 --R4--> M5 --R5--> M1 -> R1 fires at Tick 7!
        # More directly matching [R1, R2, R3, R1, R4, R5, R1]:
        #   Tick 1: R1(M0_food) -> M1
        #   Tick 2: R2(M1) -> M2
        #   Tick 3: R3(M2) -> M0_food
        #   Tick 4: R1(M0_food) -> M1   [closes {R1, R2, R3}!]
        #   Tick 5: R4(M1) -> M4
        #   Tick 6: R5(M4) -> M0_food
        #   Tick 7: R1(M0_food) -> M1   [closes {R1, R4, R5}, growing {R1,R2,R3} -> {R1,R2,R3,R4,R5}!]
        M0 = ("Rel0", "A", "B")
        records = [
            _mk_event(1, 1, "R1", [(*M0, True)], ("Rel1", "A", "B", False, True)),
            _mk_event(2, 2, "R2", [("Rel1", "A", "B", False)], ("Rel2", "A", "B", False, True)),
            _mk_event(3, 3, "R3", [("Rel2", "A", "B", False)], (*M0, True, False)),
            _mk_event(4, 4, "R1", [(*M0, True)], ("Rel1", "A", "B", False, False)),
            _mk_event(5, 5, "R4", [("Rel1", "A", "B", False)], ("Rel4", "A", "B", False, True)),
            _mk_event(6, 6, "R5", [("Rel4", "A", "B", False)], (*M0, True, False)),
            _mk_event(7, 7, "R1", [(*M0, True)], ("Rel1", "A", "B", False, False)),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ev_p = _write_events(tmp / "events.jsonl", records)
            res = ACSDetector(ACSDetectorConfig(activity_threshold=1, max_irrrafs=5)).run(ev_p, tmp / "out")
            rep = res.report

            timeline = rep["birth_timeline"]
            self.assertEqual(len(timeline), 2)
            self.assertEqual(timeline[0]["tick"], 4)
            self.assertEqual(timeline[0]["event"], "birth")
            self.assertEqual(timeline[0]["rules"], ["R1", "R2", "R3"])
            self.assertEqual(timeline[1]["tick"], 7)
            self.assertEqual(timeline[1]["event"], "growth")
            self.assertEqual(timeline[1]["added_rules"], ["R4", "R5"])
            self.assertEqual(timeline[1]["rules"], ["R1", "R2", "R3", "R4", "R5"])

            # Optional max_irrrafs=5 recovers BOTH 3-rule minimal building blocks!
            c = rep["candidates"][0]
            self.assertEqual(c["tier"], "multi-step-acs")
            self.assertIn(["R1", "R2", "R3"], c["minimal_irrrafs"])
            self.assertIn(["R1", "R4", "R5"], c["minimal_irrrafs"])

    def test_feeder_sparked_krebs_style_loop_and_determinism(self) -> None:
        """A 1-hop food feeder R0 sparking derived cycle {R1, R2} is detected with directly_food_bootstrapped=False."""
        records = [
            _mk_event(1, 1, "R0", [("FoodRel", "S", "T", True)], ("Mid1", "S", "T", False, True)),
            _mk_event(2, 2, "R1", [("Mid1", "S", "T", False)], ("Mid2", "S", "T", False, True)),
            _mk_event(3, 3, "R2", [("Mid2", "S", "T", False)], ("Mid1", "S", "T", False, False)),
            _mk_event(4, 4, "R1", [("Mid1", "S", "T", False)], ("Mid2", "S", "T", False, False)),
            _mk_event(5, 5, "R2", [("Mid2", "S", "T", False)], ("Mid1", "S", "T", False, False)),
        ]
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ev_p = _write_events(tmp / "events.jsonl", records)
            r1 = ACSDetector(ACSDetectorConfig(activity_threshold=2)).run(ev_p, tmp / "o1")
            r2 = ACSDetector(ACSDetectorConfig(activity_threshold=2)).run(ev_p, tmp / "o2")

            self.assertEqual(r1.report["raf_summary"]["strict_raw_food_maxraf_rule_count"], 0)
            self.assertEqual(r1.report["raf_summary"]["seeded_maxraf_rule_count"], 2)
            cand = r1.report["candidates"][0]
            self.assertEqual(cand["rules"], ["R1", "R2"])
            self.assertTrue(cand["is_active_acs"])
            self.assertFalse(cand["directly_food_bootstrapped"])

            # Byte-for-byte identical analysis payload & MeTTa output across runs
            rep1 = {k: v for k, v in r1.report.items() if k != "outputs"}
            rep2 = {k: v for k, v in r2.report.items() if k != "outputs"}
            self.assertEqual(json.dumps(rep1, sort_keys=True), json.dumps(rep2, sort_keys=True))
            assert r1.metta_path is not None and r2.metta_path is not None
            self.assertEqual(r1.metta_path.read_bytes(), r2.metta_path.read_bytes())


if __name__ == "__main__":
    unittest.main()
