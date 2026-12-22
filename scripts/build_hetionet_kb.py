#!/usr/bin/env python3
"""Preprocess Hetionet v1.0 into Semantic Chemistry (§10.1) and PeTTaChainer MeTTa files.

Pilot Slice & Selection Rationale
---------------------------------
Hetionet v1.0 contains 47,031 nodes (11 kinds) and 2,250,197 edges (24 metaedges).
All 24 metaedges are mapped deterministically below and verified at runtime against
Hetionet's official `metaedge_tuples` and `kind_to_abbrev` metadata, so any subset
(up to the full graph) can be exported via `--slice`.

Available slices:
  1. `--slice pilot-6d` (Option 1 — compact, self-contained 6-disease pilot, 10 relations):
     Designed so 100% of unfiltered `s_int > 0` Shape-A + Shape-C rules can be mined
     and loaded into PeTTa without hidden rule cutoffs (`--min-strength` / `--top-k`).
     Seeds 6 interconnected, human-readable diseases spanning 3 systems (customizable
     via `--seed-diseases`):
       migraine, epilepsy syndrome (neurological), hypertension (cardiovascular),
       asthma, rheumatoid arthritis, psoriasis (respiratory / autoimmune).
     Retains all Compounds treating/palliating those diseases, their Pharmacologic Classes,
     direct binding bridge Genes (`CompoundBindsGene` ∩ `DiseaseAssociatesGene`),
     shared Pathways (>= 5 bridge genes), and shared Symptoms/Anatomies (>= 2 seed
     diseases) — ~722 nodes and ~4,067 directed edges (173 Treats).
     Skips noisy LINCS/STARGEO Up/Down gene-expression edges and 1-disease leaf
     symptoms/anatomies/pathways so the entire unfiltered rule soup stays tractable.

  2. `--slice clinical-bridge` (default, 14 relations, 112,609 raw edges):
     Included:
       - Clinical core (7 relations): Treats, Palliates, PresentsSymptom, LocalizesIn,
         ClassIncludes, CompoundResembles, DiseaseResembles.
       - Bridge-gene mechanisms (7 relations) restricted to the 4,577 "bridge" genes
         connected to BOTH at least one Compound and at least one Disease:
         CompoundBindsGene, CompoundUpregulatesGene, CompoundDownregulatesGene,
         DiseaseAssociatesGene, DiseaseUpregulatesGene, DiseaseDownregulatesGene,
         and GeneInPathway.
     Skipped by default (and why):
       - CausesSideEffect (138,944 edges): opt in via `--include-side-effects`.
       - Heavy background / technical relations (~85% of full Hetionet):
         Anatomy->{expresses,upregulates,downregulates}->Gene (726k),
         Gene->participates->{Biological Process,Molecular Function,Cellular Component} (730k),
         and dense Gene<->{regulates,interacts,covaries}->Gene (475k).
         Enable anytime via `--slice bridge-all` (~946k edges) or `--slice full` (2.25M).

Atom Schema (§10.1 of Semantic Chemistry)
-----------------------------------------
  (sem-graph G_hetionet)
  (sem-graph-kind G_hetionet hetionet-v1)
  (sem-node G_hetionet N_<Kind>_<id>)
  (sem-node-kind N_<Kind>_<id> <Kind>)
  (sem-node-label N_<Kind>_<id> "<human-readable name>")
  (sem-edge G_hetionet E_<i> <Rel> <Src> <Dst>)
  (sem-edge-tv G_hetionet E_<i> stv <strength> <confidence>)

Base KB edges receive a uniform observation STV (default 0.9 0.9); PLN intensional
implication TVs (§2.3) are reserved for mined semantic reaction rules.
"""

from __future__ import annotations

import argparse
import bz2
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

GRAPH_ID = "G_hetionet"

KIND_PREFIX = {
    "Anatomy": "Anatomy",
    "Biological Process": "BioProcess",
    "Cellular Component": "CellComp",
    "Compound": "Compound",
    "Disease": "Disease",
    "Gene": "Gene",
    "Molecular Function": "MolFunc",
    "Pathway": "Pathway",
    "Pharmacologic Class": "PharmClass",
    "Side Effect": "SideEffect",
    "Symptom": "Symptom",
}

# Exact deterministic mapping for all 24 Hetionet v1.0 metaedges:
#   (src_kind, dst_kind, kind, direction) -> (RelationSymbol, official_abbrev, symmetric)
METAEDGE_MAP: dict[tuple[str, str, str, str], tuple[str, str, bool]] = {
    # Clinical core (7)
    ("Compound", "Disease", "treats", "both"):                 ("Treats",                    "CtD",  False),
    ("Compound", "Disease", "palliates", "both"):              ("Palliates",                 "CpD",  False),
    ("Disease", "Symptom", "presents", "both"):                ("PresentsSymptom",           "DpS",  False),
    ("Disease", "Anatomy", "localizes", "both"):               ("LocalizesIn",               "DlA",  False),
    ("Pharmacologic Class", "Compound", "includes", "both"):   ("ClassIncludes",             "PCiC", False),
    ("Compound", "Compound", "resembles", "both"):             ("CompoundResembles",         "CrC",  True),
    ("Disease", "Disease", "resembles", "both"):               ("DiseaseResembles",          "DrD",  True),
    # Optional clinical (1)
    ("Compound", "Side Effect", "causes", "both"):             ("CausesSideEffect",          "CcSE", False),
    # Bridge-gene mechanisms (7)
    ("Compound", "Gene", "binds", "both"):                     ("CompoundBindsGene",         "CbG",  False),
    ("Compound", "Gene", "upregulates", "both"):               ("CompoundUpregulatesGene",   "CuG",  False),
    ("Compound", "Gene", "downregulates", "both"):             ("CompoundDownregulatesGene", "CdG",  False),
    ("Disease", "Gene", "associates", "both"):                 ("DiseaseAssociatesGene",     "DaG",  False),
    ("Disease", "Gene", "upregulates", "both"):                ("DiseaseUpregulatesGene",    "DuG",  False),
    ("Disease", "Gene", "downregulates", "both"):              ("DiseaseDownregulatesGene",  "DdG",  False),
    ("Gene", "Pathway", "participates", "both"):               ("GeneInPathway",             "GpPW", False),
    # Gene-Gene network (3)
    ("Gene", "Gene", "regulates", "forward"):                  ("GeneRegulatesGene",         "Gr>G", False),
    ("Gene", "Gene", "interacts", "both"):                     ("GeneInteractsGene",         "GiG",  True),
    ("Gene", "Gene", "covaries", "both"):                      ("GeneCovariesGene",          "GcG",  True),
    # Heavy background ontology & tissue expression (6)
    ("Gene", "Biological Process", "participates", "both"):    ("GeneInBioProcess",          "GpBP", False),
    ("Gene", "Molecular Function", "participates", "both"):    ("GeneInMolFunc",             "GpMF", False),
    ("Gene", "Cellular Component", "participates", "both"):    ("GeneInCellComp",            "GpCC", False),
    ("Anatomy", "Gene", "expresses", "both"):                  ("AnatomyExpressesGene",      "AeG",  False),
    ("Anatomy", "Gene", "upregulates", "both"):                ("AnatomyUpregulatesGene",    "AuG",  False),
    ("Anatomy", "Gene", "downregulates", "both"):              ("AnatomyDownregulatesGene",  "AdG",  False),
}

CLINICAL_CORE_RELS = {
    "Treats", "Palliates", "PresentsSymptom", "LocalizesIn",
    "ClassIncludes", "CompoundResembles", "DiseaseResembles",
}
BRIDGE_MECH_RELS = {
    "CompoundBindsGene", "CompoundUpregulatesGene", "CompoundDownregulatesGene",
    "DiseaseAssociatesGene", "DiseaseUpregulatesGene", "DiseaseDownregulatesGene",
    "GeneInPathway",
}


def verify_metaedge_map(data: dict) -> None:
    """Assert METAEDGE_MAP matches Hetionet's official metaedge_tuples & kind_to_abbrev."""
    k2a = data["kind_to_abbrev"]
    official_tuples = {tuple(t) for t in data["metaedge_tuples"]}
    if official_tuples != set(METAEDGE_MAP.keys()):
        missing = official_tuples - set(METAEDGE_MAP.keys())
        extra = set(METAEDGE_MAP.keys()) - official_tuples
        raise ValueError(f"METAEDGE_MAP mismatch! missing={missing}, extra={extra}")

    for (sk, tk, kind, direction), (_, abbrev, _) in METAEDGE_MAP.items():
        arrow = ">" if direction == "forward" else ""
        expected = f"{k2a[sk]}{k2a[kind]}{arrow}{k2a[tk]}"
        if abbrev != expected:
            raise ValueError(f"Abbrev mismatch for {(sk, tk, kind, direction)}: {abbrev} != {expected}")


def node_sym(kind: str, ident) -> str:
    clean = re.sub(r"[^A-Za-z0-9_]", "_", str(ident))
    return f"N_{KIND_PREFIX[kind]}_{clean}"


def metta_str(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return f'"{escaped}"'


def edge_meta_key(edge: dict) -> tuple[str, str, str, str]:
    return (edge["source_id"][0], edge["target_id"][0], edge["kind"], edge["direction"])


DEFAULT_PILOT_6D_DISEASES = (
    "migraine",
    "epilepsy syndrome",
    "hypertension",
    "asthma",
    "rheumatoid arthritis",
    "psoriasis",
)

PILOT_6D_RELS = CLINICAL_CORE_RELS | {
    "CompoundBindsGene", "DiseaseAssociatesGene", "GeneInPathway",
}


def select_edges(
    edges: list[dict],
    nodes: list[dict],
    slice_mode: str,
    include_side_effects: bool,
    seed_diseases: list[str] | None = None,
    min_pathway_genes: int = 5,
) -> tuple[list[dict], int]:
    """Filter Hetionet edges according to slice_mode. Returns (kept_edges, bridge_gene_count)."""
    if slice_mode == "pilot-6d":
        target_names = [s.strip().lower() for s in (seed_diseases or DEFAULT_PILOT_6D_DISEASES)]
        name_to_dkey = {n["name"].lower(): (n["kind"], n["identifier"]) for n in nodes if n["kind"] == "Disease"}
        missing = [nm for nm in target_names if nm not in name_to_dkey]
        if missing:
            raise ValueError(f"Unknown seed diseases in Hetionet: {missing}")
        d_set = {name_to_dkey[nm] for nm in target_names}

        c_set = {
            tuple(e["source_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] in ("Treats", "Palliates") and tuple(e["target_id"]) in d_set
        }
        cg = {
            tuple(e["target_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] == "CompoundBindsGene" and tuple(e["source_id"]) in c_set
        }
        dg = {
            tuple(e["target_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] == "DiseaseAssociatesGene" and tuple(e["source_id"]) in d_set
        }
        g_set = cg & dg

        pw_deg = Counter(
            tuple(e["target_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] == "GeneInPathway" and tuple(e["source_id"]) in g_set
        )
        pw_set = {pw for pw, cnt in pw_deg.items() if cnt >= min_pathway_genes}

        sym_deg = Counter(
            tuple(e["target_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] == "PresentsSymptom" and tuple(e["source_id"]) in d_set
        )
        sym_set = {s for s, cnt in sym_deg.items() if cnt >= 2}

        ana_deg = Counter(
            tuple(e["target_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] == "LocalizesIn" and tuple(e["source_id"]) in d_set
        )
        ana_set = {a for a, cnt in ana_deg.items() if cnt >= 2}

        pc_set = {
            tuple(e["source_id"]) for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] == "ClassIncludes" and tuple(e["target_id"]) in c_set
        }

        allowed_nodes = d_set | c_set | g_set | pw_set | sym_set | ana_set | pc_set
        allowed_rels = set(PILOT_6D_RELS)
        if include_side_effects:
            allowed_rels.add("CausesSideEffect")
            se_set = {
                tuple(e["target_id"]) for e in edges
                if METAEDGE_MAP[edge_meta_key(e)][0] == "CausesSideEffect" and tuple(e["source_id"]) in c_set
            }
            allowed_nodes |= se_set

        kept = [
            e for e in edges
            if METAEDGE_MAP[edge_meta_key(e)][0] in allowed_rels
            and tuple(e["source_id"]) in allowed_nodes
            and tuple(e["target_id"]) in allowed_nodes
        ]
        return kept, len(g_set)

    comp_genes = {tuple(e["target_id"]) for e in edges if e["source_id"][0] == "Compound" and e["target_id"][0] == "Gene"}
    dis_genes = {tuple(e["target_id"]) for e in edges if e["source_id"][0] == "Disease" and e["target_id"][0] == "Gene"}
    bridge_genes = comp_genes & dis_genes

    if slice_mode == "full":
        return list(edges), len(bridge_genes)

    if slice_mode == "bridge-all":
        kept = []
        for e in edges:
            sid, tid = tuple(e["source_id"]), tuple(e["target_id"])
            if sid[0] == "Gene" and sid not in bridge_genes:
                continue
            if tid[0] == "Gene" and tid not in bridge_genes:
                continue
            kept.append(e)
        return kept, len(bridge_genes)

    allowed_rels = set(CLINICAL_CORE_RELS)
    if include_side_effects:
        allowed_rels.add("CausesSideEffect")
    if slice_mode == "clinical-bridge":
        allowed_rels |= BRIDGE_MECH_RELS

    kept = []
    for e in edges:
        rel, _, _ = METAEDGE_MAP[edge_meta_key(e)]
        if rel not in allowed_rels:
            continue
        if slice_mode == "clinical-bridge":
            sid, tid = tuple(e["source_id"]), tuple(e["target_id"])
            if sid[0] == "Gene" and sid not in bridge_genes:
                continue
            if tid[0] == "Gene" and tid not in bridge_genes:
                continue
        kept.append(e)
    return kept, len(bridge_genes)


def split_treats_holdout(
    edges: list[dict],
    holdout_frac: float,
    seed: int,
) -> tuple[list[dict], list[tuple[dict, str]]]:
    """Split Treats edges into train and stratified (obvious / non-obvious) holdout.

    A held-out Treats(C, D) edge is 'obvious' if the remaining training set still has
    a Treats edge connecting D to another compound in the same Pharmacologic Class or
    CompoundResembles neighbor of C, or connecting C to a DiseaseResembles neighbor of D;
    otherwise it is 'non-obvious' (cross-class / no similarity shortcut).
    """
    if holdout_frac <= 0.0:
        return edges, []

    rng = random.Random(seed)
    comp_classes: dict[tuple, set[tuple]] = defaultdict(set)
    comp_sim: dict[tuple, set[tuple]] = defaultdict(set)
    dis_sim: dict[tuple, set[tuple]] = defaultdict(set)
    treats_indices: list[int] = []

    for idx, e in enumerate(edges):
        rel, _, _ = METAEDGE_MAP[edge_meta_key(e)]
        sid, tid = tuple(e["source_id"]), tuple(e["target_id"])
        if rel == "ClassIncludes":
            comp_classes[tid].add(sid)
        elif rel == "CompoundResembles":
            comp_sim[sid].add(tid)
            comp_sim[tid].add(sid)
        elif rel == "DiseaseResembles":
            dis_sim[sid].add(tid)
            dis_sim[tid].add(sid)
        elif rel == "Treats":
            treats_indices.append(idx)

    target_total = max(1, round(len(treats_indices) * holdout_frac))
    target_nonobvious = target_total // 2

    # Group Treats indices by (PharmClass, Disease) blocks so holding out whole blocks
    # removes the same-class shortcut cleanly.
    block_to_idxs: dict[tuple, list[int]] = defaultdict(list)
    for idx in treats_indices:
        c = tuple(edges[idx]["source_id"])
        d = tuple(edges[idx]["target_id"])
        classes = sorted(comp_classes.get(c, ()))
        block_key = (classes[0] if classes else ("NO_CLASS", c), d)
        block_to_idxs[block_key].append(idx)

    blocks = list(block_to_idxs.values())
    rng.shuffle(blocks)

    holdout_set: set[int] = set()
    # First pick whole blocks for non-obvious candidates (preferring small blocks <= 4 edges)
    for grp in sorted(blocks, key=lambda g: (len(g) > 4, rng.random())):
        if len(holdout_set) >= target_nonobvious:
            break
        if len(holdout_set) + len(grp) <= target_total:
            holdout_set.update(grp)

    # Fill remainder with individual Treats edges (tending toward obvious / same-class)
    remaining = [i for i in treats_indices if i not in holdout_set]
    rng.shuffle(remaining)
    for idx in remaining:
        if len(holdout_set) >= target_total:
            break
        holdout_set.add(idx)

    train_edges = [e for i, e in enumerate(edges) if i not in holdout_set]
    train_treats = {
        (tuple(e["source_id"]), tuple(e["target_id"]))
        for e in train_edges
        if METAEDGE_MAP[edge_meta_key(e)][0] == "Treats"
    }
    train_treats_by_d: dict[tuple, set[tuple]] = defaultdict(set)
    train_treats_by_c: dict[tuple, set[tuple]] = defaultdict(set)
    for c, d in train_treats:
        train_treats_by_d[d].add(c)
        train_treats_by_c[c].add(d)

    comp_genes: dict[tuple, set[tuple]] = defaultdict(set)
    dis_genes: dict[tuple, set[tuple]] = defaultdict(set)
    for e in train_edges:
        rel, _, _ = METAEDGE_MAP[edge_meta_key(e)]
        sid, tid = tuple(e["source_id"]), tuple(e["target_id"])
        if rel in ("CompoundBindsGene", "CompoundUpregulatesGene", "CompoundDownregulatesGene"):
            comp_genes[sid].add(tid)
        elif rel in ("DiseaseAssociatesGene", "DiseaseUpregulatesGene", "DiseaseDownregulatesGene"):
            dis_genes[sid].add(tid)

    labeled_holdout: list[tuple[dict, str, str]] = []
    for idx in sorted(holdout_set):
        e = edges[idx]
        c, d = tuple(e["source_id"]), tuple(e["target_id"])
        c_cls = comp_classes.get(c, set())
        same_class = any(comp_classes.get(other_c, set()) & c_cls for other_c in train_treats_by_d[d])
        sim_comp = bool(comp_sim.get(c, set()) & train_treats_by_d[d])
        sim_dis = bool(dis_sim.get(d, set()) & train_treats_by_c[c])
        direct_2hop = bool(comp_genes.get(c, set()) & dis_genes.get(d, set()))
        if same_class or sim_comp or sim_dis:
            label = "obvious"
            tier = "tier1_obvious"
        elif direct_2hop:
            label = "non-obvious"
            tier = "tier2_direct_2hop"
        else:
            label = "non-obvious"
            tier = "tier3_distant_creative"
        labeled_holdout.append((e, label, tier))

    return train_edges, labeled_holdout


def expand_directed_edges(edges: list[dict]) -> list[tuple[str, str, str]]:
    """Expand symmetric metaedges into deduplicated directed (rel, src_sym, dst_sym) triples."""
    seen: set[tuple[str, str, str]] = set()
    directed: list[tuple[str, str, str]] = []
    for e in edges:
        rel, _, sym = METAEDGE_MAP[edge_meta_key(e)]
        u = node_sym(*e["source_id"])
        v = node_sym(*e["target_id"])
        pairs = [(u, v), (v, u)] if sym and u != v else [(u, v)]
        for a, b in pairs:
            triple = (rel, a, b)
            if triple not in seen:
                seen.add(triple)
                directed.append(triple)
    return directed


def write_semchem_metta(
    nodes_used: list[dict],
    directed_edges: list[tuple[str, str, str]],
    out_path: Path,
    strength: float,
    confidence: float,
    graph_id: str = GRAPH_ID,
    edge_prefix: str = "E",
    include_header_and_nodes: bool = True,
) -> None:
    with out_path.open("w", encoding="utf-8") as f:
        if include_header_and_nodes:
            f.write(f";; Auto-generated from Hetionet v1.0 in Semantic Chemistry (§10.1) atom schemas\n")
            f.write(f"(sem-graph {graph_id})\n")
            f.write(f"(sem-graph-kind {graph_id} hetionet-v1)\n\n")
            for n in nodes_used:
                ns = node_sym(n["kind"], n["identifier"])
                f.write(f"(sem-node {graph_id} {ns})\n")
                f.write(f"(sem-node-kind {ns} {KIND_PREFIX[n['kind']]})\n")
                f.write(f"(sem-node-label {ns} {metta_str(n['name'])})\n")
            f.write("\n")
        for i, (rel, u, v) in enumerate(directed_edges, start=1):
            eid = f"{edge_prefix}_{i}"
            f.write(f"(sem-edge {graph_id} {eid} {rel} {u} {v})\n")
            f.write(f"(sem-edge-tv {graph_id} {eid} stv {strength} {confidence})\n")


def write_pettachainer_metta(
    directed_edges: list[tuple[str, str, str]],
    out_path: Path,
    kb_name: str,
    strength: float,
    confidence: float,
) -> None:
    with out_path.open("w", encoding="utf-8") as f:
        f.write(f";; Auto-generated from Hetionet v1.0 for PeTTaChainer baseline ({kb_name})\n")
        for i, (rel, u, v) in enumerate(directed_edges, start=1):
            f.write(f"!(compileadd {kb_name} (: E_{i} ({rel} {u} {v}) (STV {strength} {confidence})))\n")


def write_mork_metta_and_labels(
    nodes_used: list[dict],
    directed_edges: list[tuple[str, str, str]],
    mork_path: Path,
    labels_path: Path | None,
    strength: float,
    confidence: float,
    include_nodes: bool = True,
) -> dict[str, int]:
    """Write prefix-first, <=63B-token MORK .metta atoms and optional side JSON label map."""
    s_tok, c_tok = str(strength), str(confidence)
    max_sym_bytes = max(len(s_tok.encode("utf-8")), len(c_tok.encode("utf-8")))
    atom_count = 0
    labels: dict[str, dict[str, str]] = {}

    def _chk(tok: str) -> str:
        nonlocal max_sym_bytes
        blen = len(tok.encode("utf-8"))
        if blen > 63:
            raise ValueError(f"MORK inline token exceeds 63-byte limit ({blen} B): {tok!r}")
        if blen > max_sym_bytes:
            max_sym_bytes = blen
        return tok

    with mork_path.open("w", encoding="utf-8") as f:
        f.write(";; Auto-generated from Hetionet v1.0 for MORK (prefix-first, <=63B inline-safe symbols)\n")
        if include_nodes:
            for n in nodes_used:
                ns = _chk(node_sym(n["kind"], n["identifier"]))
                kp = _chk(KIND_PREFIX[n["kind"]])
                f.write(f"(node-kind {kp} {ns})\n")
                atom_count += 1
                if labels_path is not None:
                    labels[ns] = {
                        "kind": kp,
                        "identifier": str(n["identifier"]),
                        "name": n["name"],
                    }
            if nodes_used:
                f.write("\n")

        for rel, u, v in directed_edges:
            _chk(rel)
            _chk(u)
            _chk(v)
            f.write(f"(edge-fwd {rel} {u} {v})\n")
            f.write(f"(edge-rev {rel} {v} {u})\n")
            f.write(f"(edge-tv {rel} {u} {v} {s_tok} {c_tok})\n")
            atom_count += 3

    if labels_path is not None:
        labels_path.write_text(json.dumps(labels, indent=2) + "\n", encoding="utf-8")

    return {"atoms_written": atom_count, "max_symbol_bytes": max_sym_bytes}


def main() -> None:
    ap = argparse.ArgumentParser(description="Preprocess Hetionet v1.0 into §10.1 PeTTa and PeTTaChainer files.")
    ap.add_argument("--input", type=Path, default=Path("data/hetionet/hetionet-v1.0.json.bz2"))
    ap.add_argument("--out-dir", type=Path, default=Path("data/hetionet/processed"))
    ap.add_argument(
        "--slice",
        choices=("pilot-6d", "clinical", "clinical-bridge", "bridge-all", "full"),
        default="clinical-bridge",
        help="Subgraph slice to extract (default: clinical-bridge; use pilot-6d for compact Option-1 pilot).",
    )
    ap.add_argument(
        "--seed-diseases",
        default=None,
        help="Comma-separated disease names for --slice pilot-6d (overrides the default 6-disease cluster).",
    )
    ap.add_argument(
        "--min-pathway-genes",
        type=int,
        default=5,
        help="Minimum bridge genes required to retain a shared Pathway node in --slice pilot-6d (default: 5).",
    )
    ap.add_argument(
        "--include-side-effects",
        action="store_true",
        help="Include Compound -causes-> Side Effect in pilot-6d/clinical/clinical-bridge slices.",
    )
    ap.add_argument("--strength", type=float, default=0.9, help="Uniform observation STV strength (default: 0.9).")
    ap.add_argument("--confidence", type=float, default=0.9, help="Uniform observation STV confidence (default: 0.9).")
    ap.add_argument(
        "--holdout-frac",
        type=float,
        default=0.0,
        help="Fraction of Treats edges to hold out into separate evaluation files (default: 0.0).",
    )
    ap.add_argument("--seed", type=int, default=42, help="Random seed for stratified Treats holdout.")
    ap.add_argument("--tag", default=None, help="Optional output filename prefix override.")
    ap.add_argument("--kb-name", default="hetionetKb", help="KB identifier for PeTTaChainer output.")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    pw_suffix = f"_pw{args.min_pathway_genes}" if (args.slice == "pilot-6d" and args.min_pathway_genes != 5) else ""
    base_tag = args.slice.replace("-", "_") + pw_suffix + (
        "_with_se" if args.include_side_effects and args.slice in ("pilot-6d", "clinical", "clinical-bridge") else ""
    )
    if args.tag:
        tag = args.tag
    elif args.holdout_frac > 0.0:
        train_pct = int(round((1.0 - args.holdout_frac) * 100))
        tag = f"{base_tag}_train{train_pct}_s{args.seed}"
    else:
        tag = base_tag
    semchem_path = args.out_dir / f"{tag}_semchem.metta"
    pc_path = args.out_dir / f"{tag}_pettachainer.metta"
    mork_path = args.out_dir / f"{tag}_mork.metta"
    labels_path = args.out_dir / f"{tag}_labels.json"
    manifest_path = args.out_dir / f"{tag}_manifest.json"
    manifest_path.touch()

    with bz2.open(args.input, "rt", encoding="utf-8") as f:
        data = json.load(f)

    verify_metaedge_map(data)
    node_by_key = {(n["kind"], n["identifier"]): n for n in data["nodes"]}

    seed_list = [s.strip() for s in args.seed_diseases.split(",") if s.strip()] if args.seed_diseases else None
    kept_edges, bridge_gene_count = select_edges(
        data["edges"],
        data["nodes"],
        args.slice,
        args.include_side_effects,
        seed_list,
        min_pathway_genes=args.min_pathway_genes,
    )
    train_edges, holdout_labeled = split_treats_holdout(kept_edges, args.holdout_frac, args.seed)

    # Collect all nodes (all 47,031 nodes for --slice full; edge-referenced nodes for sub-slices)
    if args.slice == "full":
        used_node_keys = set(node_by_key.keys())
    else:
        used_node_keys = set()
        for e in kept_edges:
            used_node_keys.add(tuple(e["source_id"]))
            used_node_keys.add(tuple(e["target_id"]))
    nodes_used = sorted(
        (node_by_key[k] for k in used_node_keys),
        key=lambda n: (n["kind"], str(n["identifier"])),
    )

    train_directed = expand_directed_edges(train_edges)

    write_semchem_metta(nodes_used, train_directed, semchem_path, args.strength, args.confidence)
    write_pettachainer_metta(train_directed, pc_path, args.kb_name, args.strength, args.confidence)
    mork_stats = write_mork_metta_and_labels(
        nodes_used, train_directed, mork_path, labels_path, args.strength, args.confidence
    )

    holdout_summary = {
        "count": 0,
        "obvious": 0,
        "non-obvious": 0,
        "tier1_obvious": 0,
        "tier2_direct_2hop": 0,
        "tier3_distant_creative": 0,
    }
    if holdout_labeled:
        holdout_edges = [e for e, _, _ in holdout_labeled]
        holdout_directed = expand_directed_edges(holdout_edges)
        holdout_metta_path = args.out_dir / f"{tag}_holdout_semchem.metta"
        holdout_mork_path = args.out_dir / f"{tag}_holdout_mork.metta"
        holdout_json_path = args.out_dir / f"{tag}_holdout.json"
        write_semchem_metta(
            [],
            holdout_directed,
            holdout_metta_path,
            args.strength,
            args.confidence,
            graph_id="G_hetionet_holdout",
            edge_prefix="EH",
            include_header_and_nodes=False,
        )
        write_mork_metta_and_labels(
            [],
            holdout_directed,
            holdout_mork_path,
            labels_path=None,
            strength=args.strength,
            confidence=args.confidence,
            include_nodes=False,
        )
        records = []
        for e, label, tier in holdout_labeled:
            s_node = node_by_key[tuple(e["source_id"])]
            t_node = node_by_key[tuple(e["target_id"])]
            records.append({
                "relation": "Treats",
                "src_sym": node_sym(*e["source_id"]),
                "src_label": s_node["name"],
                "dst_sym": node_sym(*e["target_id"]),
                "dst_label": t_node["name"],
                "difficulty": label,
                "tier": tier,
            })
        holdout_json_path.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
        holdout_summary = {
            "count": len(records),
            "obvious": sum(1 for r in records if r["difficulty"] == "obvious"),
            "non-obvious": sum(1 for r in records if r["difficulty"] == "non-obvious"),
            "tier1_obvious": sum(1 for r in records if r["tier"] == "tier1_obvious"),
            "tier2_direct_2hop": sum(1 for r in records if r["tier"] == "tier2_direct_2hop"),
            "tier3_distant_creative": sum(1 for r in records if r["tier"] == "tier3_distant_creative"),
            "metta_path": str(holdout_metta_path),
            "mork_metta_path": str(holdout_mork_path),
            "json_path": str(holdout_json_path),
        }

    manifest = {
        "source": str(args.input),
        "slice": args.slice,
        "seed_diseases": seed_list if seed_list is not None else (list(DEFAULT_PILOT_6D_DISEASES) if args.slice == "pilot-6d" else None),
        "min_pathway_genes": args.min_pathway_genes if args.slice == "pilot-6d" else None,
        "include_side_effects": args.include_side_effects,
        "bridge_gene_count": bridge_gene_count,
        "uniform_stv": [args.strength, args.confidence],
        "holdout_frac": args.holdout_frac,
        "seed": args.seed,
        "nodes_total": len(nodes_used),
        "nodes_by_kind": dict(Counter(n["kind"] for n in nodes_used).most_common()),
        "raw_kept_edges": len(kept_edges),
        "train_raw_edges": len(train_edges),
        "train_directed_edges": len(train_directed),
        "train_directed_by_rel": dict(Counter(r for r, _, _ in train_directed).most_common()),
        "holdout": holdout_summary,
        "mork_export": mork_stats,
        "outputs": {
            "semchem_metta": str(semchem_path),
            "pettachainer_metta": str(pc_path),
            "mork_metta": str(mork_path),
            "labels_json": str(labels_path),
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
