"""Unit and integration tests for default prefix-first MORK KB and rule exports."""

from __future__ import annotations

import bz2
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
LOCAL_MORK_BIN = Path("/home/manhin/Dev/MORK/target/release/mork")


def _find_mork_bin() -> str | None:
    if LOCAL_MORK_BIN.exists():
        return str(LOCAL_MORK_BIN)
    return shutil.which("mork")


class TestMorkExports(unittest.TestCase):
    def test_kb_and_rule_mork_exports_and_live_act_query(self) -> None:
        long_pathway_name = (
            "Regulation of lipid metabolism by Peroxisome proliferator-activated receptor alpha (PPARalpha)"
        )
        self.assertGreater(len(long_pathway_name.encode("utf-8")), 63)

        metaedge_tuples = [
            ["Compound", "Disease", "treats", "both"],
            ["Compound", "Disease", "palliates", "both"],
            ["Disease", "Symptom", "presents", "both"],
            ["Disease", "Anatomy", "localizes", "both"],
            ["Pharmacologic Class", "Compound", "includes", "both"],
            ["Compound", "Compound", "resembles", "both"],
            ["Disease", "Disease", "resembles", "both"],
            ["Compound", "Side Effect", "causes", "both"],
            ["Compound", "Gene", "binds", "both"],
            ["Compound", "Gene", "upregulates", "both"],
            ["Compound", "Gene", "downregulates", "both"],
            ["Disease", "Gene", "associates", "both"],
            ["Disease", "Gene", "upregulates", "both"],
            ["Disease", "Gene", "downregulates", "both"],
            ["Gene", "Pathway", "participates", "both"],
            ["Gene", "Gene", "regulates", "forward"],
            ["Gene", "Gene", "interacts", "both"],
            ["Gene", "Gene", "covaries", "both"],
            ["Gene", "Biological Process", "participates", "both"],
            ["Gene", "Molecular Function", "participates", "both"],
            ["Gene", "Cellular Component", "participates", "both"],
            ["Anatomy", "Gene", "expresses", "both"],
            ["Anatomy", "Gene", "upregulates", "both"],
            ["Anatomy", "Gene", "downregulates", "both"],
        ]
        fake_hetionet = {
            "kind_to_abbrev": {
                "Anatomy": "A", "Biological Process": "BP", "Cellular Component": "CC",
                "Compound": "C", "Disease": "D", "Gene": "G", "Molecular Function": "MF",
                "Pathway": "PW", "Pharmacologic Class": "PC", "Side Effect": "SE", "Symptom": "S",
                "treats": "t", "palliates": "p", "presents": "p", "localizes": "l",
                "includes": "i", "resembles": "r", "causes": "c", "binds": "b",
                "upregulates": "u", "downregulates": "d", "associates": "a", "participates": "p",
                "regulates": "r", "interacts": "i", "covaries": "c", "expresses": "e",
            },
            "metaedge_tuples": metaedge_tuples,
            "nodes": [
                {"kind": "Compound", "identifier": "DB001", "name": "DrugAlpha"},
                {"kind": "Compound", "identifier": "DB002", "name": "DrugBeta"},
                {"kind": "Disease", "identifier": "DOID:1", "name": "migraine"},
                {"kind": "Gene", "identifier": 101, "name": "GENE1"},
                {"kind": "Pathway", "identifier": "PW_LONG", "name": long_pathway_name},
            ],
            "edges": [
                {"source_id": ["Compound", "DB001"], "target_id": ["Disease", "DOID:1"], "kind": "treats", "direction": "both"},
                {"source_id": ["Compound", "DB002"], "target_id": ["Disease", "DOID:1"], "kind": "treats", "direction": "both"},
                {"source_id": ["Compound", "DB001"], "target_id": ["Gene", 101], "kind": "binds", "direction": "both"},
                {"source_id": ["Compound", "DB002"], "target_id": ["Gene", 101], "kind": "binds", "direction": "both"},
                {"source_id": ["Disease", "DOID:1"], "target_id": ["Gene", 101], "kind": "associates", "direction": "both"},
                {"source_id": ["Gene", 101], "target_id": ["Pathway", "PW_LONG"], "kind": "participates", "direction": "both"},
            ],
        }

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bz2_path = tmp / "mini_hetionet.json.bz2"
            with bz2.open(bz2_path, "wt", encoding="utf-8") as f:
                json.dump(fake_hetionet, f)

            proc_dir = tmp / "processed"
            rules_dir = tmp / "rules"
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "build_hetionet_kb.py"),
                    "--input", str(bz2_path),
                    "--out-dir", str(proc_dir),
                    "--slice", "full",
                    "--holdout-frac", "0.5",
                    "--tag", "mini",
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            mork_kb = proc_dir / "mini_mork.metta"
            labels_json = proc_dir / "mini_labels.json"
            holdout_mork = proc_dir / "mini_holdout_mork.metta"
            self.assertTrue(mork_kb.exists())
            self.assertTrue(labels_json.exists())
            self.assertTrue(holdout_mork.exists())

            labels = json.loads(labels_json.read_text(encoding="utf-8"))
            self.assertEqual(labels["N_Pathway_PW_LONG"]["name"], long_pathway_name)
            mork_kb_text = mork_kb.read_text(encoding="utf-8")
            self.assertNotIn(long_pathway_name, mork_kb_text)
            self.assertIn("(node-kind Pathway N_Pathway_PW_LONG)", mork_kb_text)
            self.assertIn("(edge-fwd CompoundBindsGene N_Compound_DB001 N_Gene_101)", mork_kb_text)
            self.assertIn("(edge-rev CompoundBindsGene N_Gene_101 N_Compound_DB001)", mork_kb_text)

            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "scripts" / "mine_hetionet_rules.py"),
                    "--kb", str(proc_dir / "mini_semchem.metta"),
                    "--out-dir", str(rules_dir),
                    "--tag", "mini_rules",
                    "--min-ext", "1",
                    "--weighting", "unweighted",
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            mork_rules = rules_dir / "mini_rules_mork_rules.metta"
            semchem_rules = rules_dir / "mini_rules_semchem_rules.metta"
            self.assertTrue(mork_rules.exists())
            sc_ids = [
                ln.strip("()").split()[1]
                for ln in semchem_rules.read_text(encoding="utf-8").splitlines()
                if ln.startswith("(sem-rule ")
            ]
            mk_ids = []
            for ln in mork_rules.read_text(encoding="utf-8").splitlines():
                if ln.startswith("(rule-a "):
                    parts = ln.strip("()").split()
                    self.assertEqual(len(parts), 12)
                    mk_ids.append(parts[-1])
                elif ln.startswith("(rule-c "):
                    mk_ids.append(ln.strip("()").split()[1])
            self.assertEqual(sc_ids, mk_ids)
            self.assertGreater(len(mk_ids), 0)

            mork_bin = _find_mork_bin()
            if mork_bin:
                act_dir = tmp / "act"
                act_dir.mkdir()
                env = dict(os.environ, MORK_ACT_PATH=str(act_dir))
                subprocess.run(
                    [mork_bin, "convert", "--xmx", "1", "metta", "act", "$", "_1", str(mork_kb), str(act_dir / "mini_kb.act")],
                    env=env,
                    check=True,
                    capture_output=True,
                )
                subprocess.run(
                    [mork_bin, "convert", "--xmx", "1", "metta", "act", "$", "_1", str(mork_rules), str(act_dir / "mini_rules.act")],
                    env=env,
                    check=True,
                    capture_output=True,
                )
                q_mm2 = tmp / "fire.mm2"
                out_mm2 = tmp / "fired.metta"
                q_mm2.write_text(
                    "(exec 0 (I (ACT mini_kb (edge-fwd CompoundBindsGene $c $g)) "
                    "(ACT mini_rules (rule-a CompoundBindsGene src $g Treats src $d $si $ci $se $ce $rid))) "
                    "(O (+ (fired $rid $c $d $si))))\n",
                    encoding="utf-8",
                )
                subprocess.run([mork_bin, "run", str(q_mm2), str(out_mm2)], env=env, check=True, capture_output=True)
                fired = [ln for ln in out_mm2.read_text(encoding="utf-8").splitlines() if ln.startswith("(fired ")]
                self.assertGreaterEqual(len(fired), 1)


if __name__ == "__main__":
    unittest.main()
