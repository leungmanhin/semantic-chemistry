#!/usr/bin/env python3
"""Mine PLN intensional implication rules (G1 ==> G2) from a §10.1 Hetionet MeTTa KB.

Supports two complementary variable-bearing graph-pattern rule families (basic §2.2
form `G1 ==> G2`, omitting artificial static context labels so contexts remain true
molecular graph fragments when added later):

  - Shape A (1-variable anchored patterns):
      (sem-edge G $e1 Rel1 $x Const1) ==> (sem-edge G $e2 Rel2 $x Const2)
      (and target-variable variants `(Rel Const $x)` for asymmetric relations).
      Intensional properties Pat(G) follow OpenCog's incoming-set view: all incident
      edge patterns touching the instances x in Ext(G).

  - Shape C (unanchored connected, closed 2- or 3-hop relational motifs):
      (, (sem-edge G $e1 ...) (sem-edge G $e2 ...)) ==> (sem-edge G $e3 Rel $x $y)
      Enforces both rule-safety constraints:
        1. Connected LHS (all LHS edges form one connected path linking $x and $y).
        2. Closed RHS (every variable in RHS is bound in LHS).
      Grounds the entire joined LHS first to obtain Ext(G1) as concrete (x, y) pairs,
      then estimates BOTH §2.3 intensional implication (over slot-tagged incoming sets
      plus pair-level co-occurring paths) and extensional conditional probability.

Key Tunable Flags
-----------------
  --rule-shapes {a,c,both}          Rule families to mine (default: both)
  --min-ext N                       Min |Ext(G)| per pattern (default: 1, unfiltered)
  --weighting {unweighted,pln}      Raw incoming-set union (default) vs. PLN attraction*IDF
  --max-lhs-edges {2,3}             Max conjoined LHS edges for Shape C (default: 2)
  --k LOOKAHEAD                     Confidence smoothing c = N/(N+k) (default: 10.0)
  --eps EPS                         Denominator smoothing epsilon (default: 1e-6)
  --extensional-tv/--no-extensional-tv  Toggle emitting extensional-implication TVs

No hidden `--min-strength`, `--top-k-per-lhs`, or property truncation cutoffs are
applied: every rule with positive intensional overlap (`s_int > 0`) is exported
faithfully. Scale is controlled transparently via the input KB slice (Option 1:
e.g. `pilot-6d`) or via an on-demand virtual cold reservoir (Option 2).
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

GRAPH_ID = "G_hetionet"

NODE_KIND_RE = re.compile(r'^\(sem-node-kind\s+(\S+)\s+(\S+)\)$')
NODE_LABEL_RE = re.compile(r'^\(sem-node-label\s+(\S+)\s+"(.*)"\)$')
EDGE_RE = re.compile(r'^\(sem-edge\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\)$')


def load_semchem_kb(kb_path: Path):
    """Parse §10.1 nodes and edges from a generated Hetionet .metta file."""
    graph_id = GRAPH_ID
    node_kind: dict[str, str] = {}
    node_label: dict[str, str] = {}
    edges: list[tuple[str, str, str]] = []  # (rel, src, dst)

    with kb_path.open("r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith(";"):
                continue
            if line.startswith("(sem-node-kind "):
                m = NODE_KIND_RE.match(line)
                if m:
                    node_kind[m.group(1)] = m.group(2)
            elif line.startswith("(sem-node-label "):
                m = NODE_LABEL_RE.match(line)
                if m:
                    node_label[m.group(1)] = m.group(2).replace('\\"', '"').replace("\\\\", "\\")
            elif line.startswith("(sem-edge "):
                m = EDGE_RE.match(line)
                if m:
                    graph_id = m.group(1)
                    edges.append((m.group(3), m.group(4), m.group(5)))

    edge_set = set(edges)
    rels = sorted({r for r, _, _ in edges})
    sym_rels = {
        r for r in rels
        if all((r, v, u) in edge_set for r2, u, v in edges if r2 == r)
    }

    rel_sig: dict[str, tuple[str, str]] = {}
    for r, u, v in edges:
        if r not in rel_sig:
            rel_sig[r] = (node_kind[u], node_kind[v])

    nodes_by_kind: dict[str, set[str]] = defaultdict(set)
    for n, k in node_kind.items():
        nodes_by_kind[k].add(n)

    return graph_id, node_kind, node_label, nodes_by_kind, edges, sym_rels, rel_sig


def build_shape_a_index(
    node_kind: dict[str, str],
    edges: list[tuple[str, str, str]],
    sym_rels: set[str],
):
    """Build Shape-A patterns (rel, slot, anchor) -> Ext(pat) and node incoming sets."""
    pats_by_kind: dict[str, dict[tuple[str, str, str], set[str]]] = defaultdict(lambda: defaultdict(set))
    incoming_by_node: dict[str, set[tuple[str, str, str]]] = defaultdict(set)

    for rel, u, v in edges:
        ku, kv = node_kind[u], node_kind[v]
        p_src = (rel, "src", v)
        pats_by_kind[ku][p_src].add(u)
        incoming_by_node[u].add(p_src)
        if rel not in sym_rels:
            p_dst = (rel, "dst", u)
            pats_by_kind[kv][p_dst].add(v)
            incoming_by_node[v].add(p_dst)

    return pats_by_kind, incoming_by_node


def shape_a_metta(graph_id: str, edge_var: str, x_var: str, pat: tuple[str, str, str]) -> str:
    rel, slot, anchor = pat
    if slot == "src":
        return f"(sem-edge {graph_id} {edge_var} {rel} {x_var} {anchor})"
    return f"(sem-edge {graph_id} {edge_var} {rel} {anchor} {x_var})"


def shape_a_pc(x_var: str, pat: tuple[str, str, str]) -> str:
    rel, slot, anchor = pat
    if slot == "src":
        return f"({rel} {x_var} {anchor})"
    return f"({rel} {anchor} {x_var})"


def shape_a_readable(pat: tuple[str, str, str], node_label: dict[str, str]) -> str:
    rel, slot, anchor = pat
    lbl = node_label.get(anchor, anchor)
    if slot == "src":
        return f"{rel}(?x, {lbl})"
    return f"{rel}({lbl}, ?x)"


def mine_shape_a(
    graph_id: str,
    nodes_by_kind: dict[str, set[str]],
    node_label: dict[str, str],
    pats_by_kind: dict[str, dict[tuple[str, str, str], set[str]]],
    incoming_by_node: dict[str, set[tuple[str, str, str]]],
    kinds_filter: set[str] | None,
    min_ext: int,
    weighting: str,
    k_lookahead: float,
    eps: float,
):
    """Mine ALL Shape-A intensional implication rules with s_int > 0 (no hidden cutoffs)."""
    rules: list[dict] = []
    kind_stats: dict[str, dict] = {}

    for kind in sorted(pats_by_kind.keys()):
        if kinds_filter is not None and kind not in kinds_filter:
            continue
        all_pmap = pats_by_kind[kind]
        n_kind_nodes = max(1, len(nodes_by_kind[kind]))

        all_props = sorted(all_pmap.keys())
        prop_to_idx = {p: i for i, p in enumerate(all_props)}
        prop_df = [len(all_pmap[p]) for p in all_props]

        cand_pats = [p for p in all_props if len(all_pmap[p]) >= min_ext]
        cand_exts = [all_pmap[p] for p in cand_pats]
        n_cand = len(cand_pats)
        if n_cand < 2:
            kind_stats[kind] = {"patterns_passing_min_ext": n_cand, "exported_rules": 0, "pure_intensional_zero_ext_overlap": 0}
            continue

        kept_for_kind: list[dict] = []

        if weighting == "unweighted":
            # Build exact Python-int bitsets of raw incoming-set unions
            bitsets: list[int] = []
            for ext in cand_exts:
                bs = 0
                for node in ext:
                    for p in incoming_by_node[node]:
                        bs |= 1 << prop_to_idx[p]
                bitsets.append(bs)

            bs_groups: dict[int, list[int]] = defaultdict(list)
            for idx, bs in enumerate(bitsets):
                bs_groups[bs].append(idx)

            uniq_bs = list(bs_groups.keys())
            uniq_pop = [b.bit_count() for b in uniq_bs]
            uniq_members = [bs_groups[b] for b in uniq_bs]
            n_uniq = len(uniq_bs)

            for gi in range(n_uniq):
                b1 = uniq_bs[gi]
                p1 = uniq_pop[gi]
                if p1 == 0:
                    continue
                members_i = uniq_members[gi]

                group_matches: list[tuple[float, int, int]] = []
                if len(members_i) > 1:
                    group_matches.append((p1 / (p1 + eps), p1, gi))

                for gj in range(n_uniq):
                    if gj == gi or uniq_pop[gj] == 0:
                        continue
                    inter = (b1 & uniq_bs[gj]).bit_count()
                    if inter > 0:
                        group_matches.append((inter / (p1 + eps), inter, gj))

                for lhs_idx in members_i:
                    lhs_pat = cand_pats[lhs_idx]
                    lhs_ext = cand_exts[lhs_idx]
                    n_lhs = len(lhs_ext)
                    c_val = n_lhs / (n_lhs + k_lookahead)
                    lhs_lbl = shape_a_readable(lhs_pat, node_label)
                    for s, inter, gj in group_matches:
                        for rhs_idx in uniq_members[gj]:
                            if rhs_idx == lhs_idx:
                                continue
                            rhs_pat = cand_pats[rhs_idx]
                            rhs_ext = cand_exts[rhs_idx]
                            ext_ov = len(lhs_ext & rhs_ext)
                            s_ext = ext_ov / (n_lhs + eps)
                            kept_for_kind.append({
                                "shape": "shape-a",
                                "kind": kind,
                                "lhs_pat": lhs_pat,
                                "rhs_pat": rhs_pat,
                                "lhs_ext_size": n_lhs,
                                "rhs_ext_size": len(rhs_ext),
                                "ext_overlap": ext_ov,
                                "shared_props": inter,
                                "lhs_props": p1,
                                "s_int": round(s, 6),
                                "c_int": round(c_val, 6),
                                "s_ext": round(s_ext, 6),
                                "c_ext": round(c_val, 6),
                                "lhs_readable": lhs_lbl,
                                "rhs_readable": shape_a_readable(rhs_pat, node_label),
                            })
        else:
            # PLN weighting: ALL positively associated properties P(p|G) > P(p),
            # c_G(p) >= 2 (if N_G >= 2), weighted by attraction * IDF (no property truncation).
            idf = [math.log((n_kind_nodes + 1.0) / (df + 1.0)) for df in prop_df]
            bg_p = [df / n_kind_nodes for df in prop_df]

            pat_weights: list[list[tuple[int, float]]] = []
            pat_wsum: list[float] = []
            inv_index: dict[int, list[tuple[int, float]]] = defaultdict(list)

            for idx, ext in enumerate(cand_exts):
                n_g = len(ext)
                min_co = 2 if n_g >= 2 else 1
                counts: Counter[int] = Counter()
                for node in ext:
                    for p in incoming_by_node[node]:
                        counts[prop_to_idx[p]] += 1
                items: list[tuple[int, float]] = []
                for pi, cnt in counts.items():
                    if cnt < min_co:
                        continue
                    attr = (cnt / n_g) - bg_p[pi]
                    if attr > 0.0:
                        w = attr * idf[pi]
                        if w > 0.0:
                            items.append((pi, w))
                wsum = sum(w for _, w in items)
                for pi, w in items:
                    inv_index[pi].append((idx, w))
                pat_weights.append(items)
                pat_wsum.append(wsum)

            for lhs_idx in range(n_cand):
                w1 = pat_weights[lhs_idx]
                denom = pat_wsum[lhs_idx]
                if not w1 or denom <= 0.0:
                    continue
                accum = [0.0] * n_cand
                touched: list[int] = []
                for pi, wi in w1:
                    for rhs_idx, wj in inv_index[pi]:
                        if rhs_idx == lhs_idx:
                            continue
                        prev = accum[rhs_idx]
                        if prev == 0.0:
                            touched.append(rhs_idx)
                        accum[rhs_idx] = prev + (wi if wi < wj else wj)

                lhs_pat = cand_pats[lhs_idx]
                lhs_ext = cand_exts[lhs_idx]
                n_lhs = len(lhs_ext)
                c_val = n_lhs / (n_lhs + k_lookahead)
                lhs_lbl = shape_a_readable(lhs_pat, node_label)
                for rhs_idx in touched:
                    num = accum[rhs_idx]
                    if num > 0.0:
                        s = num / (denom + eps)
                        rhs_pat = cand_pats[rhs_idx]
                        rhs_ext = cand_exts[rhs_idx]
                        ext_ov = len(lhs_ext & rhs_ext)
                        s_ext = ext_ov / (n_lhs + eps)
                        kept_for_kind.append({
                            "shape": "shape-a",
                            "kind": kind,
                            "lhs_pat": lhs_pat,
                            "rhs_pat": rhs_pat,
                            "lhs_ext_size": n_lhs,
                            "rhs_ext_size": len(rhs_ext),
                            "ext_overlap": ext_ov,
                            "shared_props": 0,
                            "lhs_props": len(w1),
                            "s_int": round(s, 6),
                            "c_int": round(c_val, 6),
                            "s_ext": round(s_ext, 6),
                            "c_ext": round(c_val, 6),
                            "lhs_readable": lhs_lbl,
                            "rhs_readable": shape_a_readable(rhs_pat, node_label),
                        })

        kind_stats[kind] = {
            "patterns_passing_min_ext": n_cand,
            "exported_rules": len(kept_for_kind),
            "pure_intensional_zero_ext_overlap": sum(1 for r in kept_for_kind if r["ext_overlap"] == 0),
        }
        rules.extend(kept_for_kind)

    return rules, kind_stats


def mine_shape_c(
    graph_id: str,
    nodes_by_kind: dict[str, set[str]],
    edges: list[tuple[str, str, str]],
    sym_rels: set[str],
    rel_sig: dict[str, tuple[str, str]],
    incoming_by_node: dict[str, set[tuple[str, str, str]]],
    pats_by_kind: dict[str, dict[tuple[str, str, str], set[str]]],
    max_lhs_edges: int,
    min_ext: int,
    weighting: str,
    k_lookahead: float,
    eps: float,
):
    """Enumerate connected, closed Shape-C path rules and score joined-LHS intensional & extensional TVs."""
    # Directed step adjacency: (rel, dir) -> dict[node, set[neighbor]]
    step_adj: dict[tuple[str, str], dict[str, set[str]]] = {}
    step_sig: dict[tuple[str, str], tuple[str, str]] = {}
    rel_pairs: dict[str, set[tuple[str, str]]] = defaultdict(set)

    for rel, u, v in edges:
        rel_pairs[rel].add((u, v))

    for rel, (ks, kt) in sorted(rel_sig.items()):
        fwd: dict[str, set[str]] = defaultdict(set)
        bwd: dict[str, set[str]] = defaultdict(set)
        for u, v in rel_pairs[rel]:
            fwd[u].add(v)
            bwd[v].add(u)
        step_adj[(rel, "fwd")] = fwd
        step_sig[(rel, "fwd")] = (ks, kt)
        if rel not in sym_rels:
            step_adj[(rel, "bwd")] = bwd
            step_sig[(rel, "bwd")] = (kt, ks)

    steps_from_kind: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for st, (k_in, _k_out) in step_sig.items():
        steps_from_kind[k_in].append(st)

    def inv_step(st: tuple[str, str]) -> tuple[str, str]:
        r, d = st
        if r in sym_rels:
            return (r, "fwd")
        return (r, "bwd" if d == "fwd" else "fwd")

    def canonical_path(path: tuple[tuple[str, str], ...], rhs_sym: bool) -> tuple[tuple[str, str], ...]:
        if not rhs_sym:
            return path
        rev = tuple(inv_step(st) for st in reversed(path))
        return min(path, rev)

    # Enumerate connected paths of length 2..max_lhs_edges whose endpoints match some RHS relation
    rels_by_sig: dict[tuple[str, str], list[str]] = defaultdict(list)
    for rel, sig in rel_sig.items():
        rels_by_sig[sig].append(rel)

    paths_by_sig: dict[tuple[str, str], list[tuple[tuple[str, str], ...]]] = defaultdict(list)
    seen_paths_for_sig: dict[tuple[str, str], set[tuple[tuple[str, str], ...]]] = defaultdict(set)

    def dfs_paths(cur_kind: str, start_kind: str, cur_path: list[tuple[str, str]]):
        depth = len(cur_path)
        if 2 <= depth <= max_lhs_edges:
            sig = (start_kind, cur_kind)
            if sig in rels_by_sig:
                p_tup = tuple(cur_path)
                if p_tup not in seen_paths_for_sig[sig]:
                    seen_paths_for_sig[sig].add(p_tup)
                    paths_by_sig[sig].append(p_tup)
        if depth >= max_lhs_edges:
            return
        for st in steps_from_kind[cur_kind]:
            # Avoid immediate trivial self-inversion at length 3+ unless length 2 co-neighbor
            if depth >= 2 and st == inv_step(cur_path[-1]):
                continue
            _, next_kind = step_sig[st]
            cur_path.append(st)
            dfs_paths(next_kind, start_kind, cur_path)
            cur_path.pop()

    for k in sorted(nodes_by_kind.keys()):
        dfs_paths(k, k, [])

    def ground_path(path: tuple[tuple[str, str], ...], same_end_kind: bool) -> set[tuple[str, str]]:
        """Ground the ENTIRE joined path to concrete (x, y) pairs."""
        adj0 = step_adj[path[0]]
        # Reachable set per start node x
        pairs: set[tuple[str, str]] = set()
        for x, frontier in adj0.items():
            cur = frontier
            for step in path[1:]:
                nxt_adj = step_adj[step]
                nxt: set[str] = set()
                for mid in cur:
                    if mid in nxt_adj:
                        nxt |= nxt_adj[mid]
                cur = nxt
                if not cur:
                    break
            for y in cur:
                if same_end_kind and x == y:
                    continue
                pairs.add((x, y))
        return pairs

    # Ground every 1-hop RHS and every enumerated path per (Kx, Ky) signature
    rules: list[dict] = []
    for sig in sorted(paths_by_sig.keys()):
        kx, ky = sig
        same_end = (kx == ky)
        n_kx = max(1, len(nodes_by_kind[kx]))
        n_ky = max(1, len(nodes_by_kind[ky]))
        total_possible_pairs = max(1, n_kx * (n_ky - 1) if same_end else n_kx * n_ky)

        # Ground all 1-hop relations and all candidate paths for this (Kx, Ky) signature
        feat_exts: dict[tuple, set[tuple[str, str]]] = {}
        for r in rels_by_sig[sig]:
            feat_exts[("rel", r)] = rel_pairs[r]

        cand_paths_grounded: dict[tuple[tuple[str, str], ...], set[tuple[str, str]]] = {}
        for path in paths_by_sig[sig]:
            ext = ground_path(path, same_end)
            if len(ext) >= min_ext:
                cand_paths_grounded[path] = ext
                feat_exts[("path", path)] = ext

        # Helper: build intensional property representation of a pair set Ext(G)
        # Combines (a) pair-level co-occurring relation/path features and
        #          (b) slot-tagged endpoint OpenCog incoming sets: ("s0", p) and ("s1", q).
        def build_pair_profile(ext: set[tuple[str, str]]):
            n_g = len(ext)
            if n_g == 0:
                return {}, 0.0
            x_mult: Counter[str] = Counter()
            y_mult: Counter[str] = Counter()
            for x, y in ext:
                x_mult[x] += 1
                y_mult[y] += 1

            prop_counts: dict[tuple, int] = {}
            # Slot-0 incoming properties
            s0_c: Counter = Counter()
            for x, mult in x_mult.items():
                for p in incoming_by_node[x]:
                    s0_c[p] += mult
            for p, cnt in s0_c.items():
                prop_counts[("s0", p)] = cnt
            # Slot-1 incoming properties
            s1_c: Counter = Counter()
            for y, mult in y_mult.items():
                for q in incoming_by_node[y]:
                    s1_c[q] += mult
            for q, cnt in s1_c.items():
                prop_counts[("s1", q)] = cnt
            # Pair-level relational features (other 1-hop rels & 2+ hop paths matching these (x, y) pairs)
            for fkey, fext in feat_exts.items():
                ov = len(ext & fext) if len(ext) <= len(fext) else len(fext & ext)
                if ov > 0:
                    prop_counts[("pair", fkey)] = ov

            if weighting == "unweighted":
                wmap = {k: 1.0 for k in prop_counts}
                return wmap, float(len(wmap))

            # PLN weighting: attraction * IDF
            min_co = 2 if n_g >= 2 else 1
            wmap = {}
            wsum = 0.0
            for k, cnt in prop_counts.items():
                if cnt < min_co:
                    continue
                tag, inner = k
                if tag == "s0":
                    df = len(pats_by_kind[kx][inner])
                    bg = df / n_kx
                    idf_v = math.log((n_kx + 1.0) / (df + 1.0))
                elif tag == "s1":
                    df = len(pats_by_kind[ky][inner])
                    bg = df / n_ky
                    idf_v = math.log((n_ky + 1.0) / (df + 1.0))
                else:
                    df = len(feat_exts[inner])
                    bg = df / total_possible_pairs
                    idf_v = math.log((total_possible_pairs + 1.0) / (df + 1.0))
                attr = (cnt / n_g) - bg
                if attr > 0.0:
                    w = attr * idf_v
                    if w > 0.0:
                        wmap[k] = w
                        wsum += w
            return wmap, wsum

        rhs_profiles = {r: build_pair_profile(rel_pairs[r]) for r in rels_by_sig[sig]}
        lhs_profiles = {p: build_pair_profile(ext) for p, ext in cand_paths_grounded.items()}

        for r_rhs in rels_by_sig[sig]:
            rhs_sym = r_rhs in sym_rels
            rhs_ext = rel_pairs[r_rhs]
            w_rhs, _ = rhs_profiles[r_rhs]
            seen_canon: set[tuple[tuple[str, str], ...]] = set()

            for path, lhs_ext in cand_paths_grounded.items():
                canon = canonical_path(path, rhs_sym)
                if canon in seen_canon:
                    continue
                seen_canon.add(canon)

                w_lhs, denom_lhs = lhs_profiles[path]
                n_lhs = len(lhs_ext)
                c_val = n_lhs / (n_lhs + k_lookahead)
                ext_ov = len(lhs_ext & rhs_ext)
                s_ext = ext_ov / (n_lhs + eps)

                if denom_lhs <= 0.0:
                    s_int = 0.0
                    sh_props = 0
                elif weighting == "unweighted":
                    sh_props = sum(1 for k in w_lhs if k in w_rhs)
                    s_int = sh_props / (denom_lhs + eps)
                else:
                    num = 0.0
                    sh_props = 0
                    for k, wi in w_lhs.items():
                        wj = w_rhs.get(k)
                        if wj is not None:
                            num += wi if wi < wj else wj
                            sh_props += 1
                    s_int = num / (denom_lhs + eps)

                rules.append({
                    "shape": "shape-c",
                    "sig": f"{kx}->{ky}",
                    "lhs_path": path,
                    "rhs_rel": r_rhs,
                    "lhs_ext_size": n_lhs,
                    "rhs_ext_size": len(rhs_ext),
                    "ext_overlap": ext_ov,
                    "shared_props": sh_props,
                    "lhs_props": len(w_lhs),
                    "s_int": round(s_int, 6),
                    "c_int": round(c_val, 6),
                    "s_ext": round(s_ext, 6),
                    "c_ext": round(c_val, 6),
                    "lhs_readable": shape_c_readable(path),
                    "rhs_readable": f"{r_rhs}(?x, ?y)",
                })

    rules.sort(key=lambda r: (-r["s_int"], -r["s_ext"], r["rhs_rel"], r["lhs_readable"]))
    return rules


def shape_c_vars(path: tuple[tuple[str, str], ...], prefix: str = "$") -> list[tuple[str, str, str]]:
    """Return list of (rel, v_src, v_dst) along a connected path from x to y."""
    L = len(path)
    nodes = [f"{prefix}x"] + [f"{prefix}z{i}" for i in range(1, L)] + [f"{prefix}y"]
    triples = []
    for i, (rel, d) in enumerate(path):
        a, b = nodes[i], nodes[i + 1]
        if d == "fwd":
            triples.append((rel, a, b))
        else:
            triples.append((rel, b, a))
    return triples


def shape_c_readable(path: tuple[tuple[str, str], ...]) -> str:
    return " ^ ".join(f"{r}({a}, {b})" for r, a, b in shape_c_vars(path, prefix="?"))


def write_rules(
    graph_id: str,
    rules_a: list[dict],
    rules_c: list[dict],
    semchem_out: Path,
    pc_out: Path,
    kb_name: str,
    pc_tv_source: str,
    emit_extensional: bool = True,
    pc_ext_out: Path | None = None,
    mork_out: Path | None = None,
) -> dict[str, int]:
    """Write §10.1 SemChem rules, PeTTaChainer rules, and prefix-first MORK rules (identical rule IDs)."""
    pc_written = 0
    pc_ext_written = 0
    mork_written = 0
    mork_max_sym_bytes = 0
    fp_ext = pc_ext_out.open("w", encoding="utf-8") if pc_ext_out is not None else None
    fm = mork_out.open("w", encoding="utf-8") if mork_out is not None else None

    def _mchk(tok: str) -> str:
        nonlocal mork_max_sym_bytes
        blen = len(tok.encode("utf-8"))
        if blen > 63:
            raise ValueError(f"MORK rule token exceeds 63-byte inline limit ({blen} B): {tok!r}")
        if blen > mork_max_sym_bytes:
            mork_max_sym_bytes = blen
        return tok

    try:
        if fp_ext is not None:
            fp_ext.write(
                f";; Auto-generated PeTTaChainer extensional-only baseline rules ({kb_name}, s_ext > 0)\n"
            )
        if fm is not None:
            fm.write(
                ";; Auto-generated prefix-first MORK intensional implication rules (<=63B inline-safe symbols)\n"
                ";; Shape-A: (rule-a Rel1 Slot1 Anchor1 Rel2 Slot2 Anchor2 s_int c_int s_ext c_ext RuleId)\n"
                ";; Shape-C: (rule-c RuleId ((Prem1 ...) ...) (RhsRel ?x ?y) s_int c_int s_ext c_ext)\n"
            )
        with semchem_out.open("w", encoding="utf-8") as fs, pc_out.open("w", encoding="utf-8") as fp:
            fs.write(";; Auto-generated Semantic Chemistry (§10.1) mined intensional implication rules\n")
            fs.write(";; Pattern variables use symbolic ?-names (as in §4.3/§6.3) so variable identity\n")
            fs.write(";; is preserved across separate rule-lhs / rule-rhs atoms in PeTTa/Prolog.\n")
            fp.write(f";; Auto-generated PeTTaChainer baseline rules ({kb_name}, tv={pc_tv_source})\n")

            for idx, r in enumerate(rules_a, start=1):
                rid = f"R_A_{idx}"
                lhs_m = shape_a_metta(graph_id, "?e1", "?x", r["lhs_pat"])
                rhs_m = shape_a_metta(graph_id, "?e2", "?x", r["rhs_pat"])
                fs.write(f"(sem-rule {rid})\n")
                fs.write(f"(rule-shape {rid} shape-a)\n")
                fs.write(f"(rule-lhs {rid} {lhs_m})\n")
                fs.write(f"(rule-rhs {rid} {rhs_m})\n")
                fs.write(f"(rule-tv {rid} intensional-implication {r['s_int']} {r['c_int']})\n")
                if emit_extensional:
                    fs.write(f"(rule-tv {rid} extensional-implication {r['s_ext']} {r['c_ext']})\n")

                if fm is not None:
                    rel1, slot1, anc1 = r["lhs_pat"]
                    rel2, slot2, anc2 = r["rhs_pat"]
                    si, ci = str(r["s_int"]), str(r["c_int"])
                    se = str(r["s_ext"]) if emit_extensional else "na"
                    ce = str(r["c_ext"]) if emit_extensional else "na"
                    for t in (rel1, slot1, anc1, rel2, slot2, anc2, si, ci, se, ce, rid):
                        _mchk(t)
                    fm.write(f"(rule-a {rel1} {slot1} {anc1} {rel2} {slot2} {anc2} {si} {ci} {se} {ce} {rid})\n")
                    mork_written += 1

                lhs_p = shape_a_pc("$x", r["lhs_pat"])
                rhs_p = shape_a_pc("$x", r["rhs_pat"])
                s_pc, c_pc = (r["s_int"], r["c_int"]) if pc_tv_source == "intensional" else (r["s_ext"], r["c_ext"])
                if s_pc > 0.0:
                    fp.write(f"!(compileadd {kb_name} (: {rid} (Implication {lhs_p} {rhs_p}) (STV {s_pc} {c_pc})))\n")
                    pc_written += 1
                if fp_ext is not None and r["s_ext"] > 0.0:
                    fp_ext.write(
                        f"!(compileadd {kb_name} (: {rid} (Implication {lhs_p} {rhs_p}) (STV {r['s_ext']} {r['c_ext']})))\n"
                    )
                    pc_ext_written += 1

            for idx, r in enumerate(rules_c, start=1):
                rid = f"R_C_{idx}"
                triples_q = shape_c_vars(r["lhs_path"], prefix="?")
                lhs_edges = " ".join(
                    f"(sem-edge {graph_id} ?e{i} {rel} {a} {b})"
                    for i, (rel, a, b) in enumerate(triples_q, start=1)
                )
                lhs_m = f"(, {lhs_edges})"
                rhs_m = f"(sem-edge {graph_id} ?e{len(triples_q) + 1} {r['rhs_rel']} ?x ?y)"
                fs.write(f"(sem-rule {rid})\n")
                fs.write(f"(rule-shape {rid} shape-c)\n")
                fs.write(f"(rule-lhs {rid} {lhs_m})\n")
                fs.write(f"(rule-rhs {rid} {rhs_m})\n")
                fs.write(f"(rule-tv {rid} intensional-implication {r['s_int']} {r['c_int']})\n")
                if emit_extensional:
                    fs.write(f"(rule-tv {rid} extensional-implication {r['s_ext']} {r['c_ext']})\n")

                if fm is not None:
                    prems_mork = " ".join(
                        f"({_mchk(rel)} {_mchk(a)} {_mchk(b)})" for rel, a, b in triples_q
                    )
                    rhs_rel_tok = _mchk(r["rhs_rel"])
                    si, ci = _mchk(str(r["s_int"])), _mchk(str(r["c_int"]))
                    se = _mchk(str(r["s_ext"]) if emit_extensional else "na")
                    ce = _mchk(str(r["c_ext"]) if emit_extensional else "na")
                    _mchk(rid)
                    fm.write(f"(rule-c {rid} ({prems_mork}) ({rhs_rel_tok} ?x ?y) {si} {ci} {se} {ce})\n")
                    mork_written += 1

                triples_d = shape_c_vars(r["lhs_path"], prefix="$")
                lhs_p = "(And " + " ".join(f"({rel} {a} {b})" for rel, a, b in triples_d) + ")"
                rhs_p = f"({r['rhs_rel']} $x $y)"
                s_pc, c_pc = (r["s_int"], r["c_int"]) if pc_tv_source == "intensional" else (r["s_ext"], r["c_ext"])
                if s_pc > 0.0:
                    fp.write(f"!(compileadd {kb_name} (: {rid} (Implication {lhs_p} {rhs_p}) (STV {s_pc} {c_pc})))\n")
                    pc_written += 1
                if fp_ext is not None and r["s_ext"] > 0.0:
                    fp_ext.write(
                        f"!(compileadd {kb_name} (: {rid} (Implication {lhs_p} {rhs_p}) (STV {r['s_ext']} {r['c_ext']})))\n"
                    )
                    pc_ext_written += 1
    finally:
        if fp_ext is not None:
            fp_ext.close()
        if fm is not None:
            fm.close()
    return {
        "pettachainer_rules_exported": pc_written,
        "pettachainer_ext_rules_exported": pc_ext_written,
        "mork_rules_exported": mork_written,
        "mork_max_symbol_bytes": mork_max_sym_bytes,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Mine ALL Shape-A and Shape-C PLN intensional rules (s_int > 0) from a §10.1 KB.")
    ap.add_argument("--kb", type=Path, default=Path("data/hetionet/processed/pilot_6d_semchem.metta"))
    ap.add_argument("--out-dir", type=Path, default=Path("data/hetionet/rules"))
    ap.add_argument("--tag", default=None, help="Output filename prefix (auto-generated from KB stem + params if omitted).")
    ap.add_argument("--rule-shapes", choices=("a", "c", "both"), default="both")
    ap.add_argument("--shape-a-kinds", default="all", help="Comma-separated kinds for Shape A, or 'all'.")
    ap.add_argument("--min-ext", type=int, default=1, help="Min |Ext(G)| per pattern (default: 1, unfiltered).")
    ap.add_argument("--weighting", choices=("unweighted", "pln"), default="unweighted")
    ap.add_argument("--max-lhs-edges", type=int, choices=(2, 3), default=2, help="Max LHS edges for Shape C (default: 2).")
    ap.add_argument("--k", type=float, default=10.0, help="Confidence lookahead parameter c = N/(N+k).")
    ap.add_argument("--eps", type=float, default=1e-6, help="Denominator smoothing epsilon.")
    ap.add_argument("--kb-name", default="hetionetKb")
    ap.add_argument("--pc-tv-source", choices=("intensional", "extensional"), default="intensional")
    ap.add_argument(
        "--extensional-tv",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Emit (rule-tv R extensional-implication ...) atoms alongside intensional TVs (use --no-extensional-tv to disable).",
    )
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    kb_prefix = args.kb.stem.replace("_semchem", "")
    tag = args.tag or f"{kb_prefix}_{args.weighting}_minext{args.min_ext}_L{args.max_lhs_edges}"
    semchem_out = args.out_dir / f"{tag}_semchem_rules.metta"
    pc_out = args.out_dir / f"{tag}_pettachainer_rules.metta"
    pc_ext_out = (args.out_dir / f"{tag}_pettachainer_ext_rules.metta") if args.extensional_tv else None
    mork_out = args.out_dir / f"{tag}_mork_rules.metta"
    summary_out = args.out_dir / f"{tag}_summary.json"
    # Fail fast before mining if output directory is read-only
    summary_out.touch()

    t0 = time.time()
    graph_id, node_kind, node_label, nodes_by_kind, edges, sym_rels, rel_sig = load_semchem_kb(args.kb)
    pats_by_kind, incoming_by_node = build_shape_a_index(node_kind, edges, sym_rels)

    kinds_filter = None if args.shape_a_kinds == "all" else {k.strip() for k in args.shape_a_kinds.split(",") if k.strip()}

    rules_a: list[dict] = []
    kind_stats: dict[str, dict] = {}
    if args.rule_shapes in ("a", "both"):
        rules_a, kind_stats = mine_shape_a(
            graph_id, nodes_by_kind, node_label, pats_by_kind, incoming_by_node,
            kinds_filter, args.min_ext, args.weighting, args.k, args.eps,
        )

    rules_c: list[dict] = []
    if args.rule_shapes in ("c", "both"):
        rules_c = mine_shape_c(
            graph_id, nodes_by_kind, edges, sym_rels, rel_sig,
            incoming_by_node, pats_by_kind, args.max_lhs_edges,
            args.min_ext, args.weighting, args.k, args.eps,
        )

    export_counts = write_rules(
        graph_id,
        rules_a,
        rules_c,
        semchem_out,
        pc_out,
        args.kb_name,
        args.pc_tv_source,
        args.extensional_tv,
        pc_ext_out=pc_ext_out,
        mork_out=mork_out,
    )

    # Highlight informative samples for quick human review
    def top_samples(rlist: list[dict], pred, n: int = 8):
        sub = [r for r in rlist if pred(r)]
        sub.sort(key=lambda r: (-(r["s_int"] * r["c_int"]), -r["s_int"], -r["lhs_ext_size"]))
        return [
            {
                "lhs": r["lhs_readable"],
                "rhs": r["rhs_readable"],
                "s_int": r["s_int"],
                "c_int": r["c_int"],
                "s_ext": r["s_ext"],
                "lhs_ext": r["lhs_ext_size"],
                "ext_ov": r["ext_overlap"],
            }
            for r in sub[:n]
        ]

    summary = {
        "kb": str(args.kb),
        "elapsed_sec": round(time.time() - t0, 2),
        "params": {
            "rule_shapes": args.rule_shapes,
            "min_ext": args.min_ext,
            "weighting": args.weighting,
            "max_lhs_edges": args.max_lhs_edges,
            "k": args.k,
            "eps": args.eps,
            "extensional_tv": args.extensional_tv,
        },
        "shape_a_total_exported": len(rules_a),
        "shape_a_by_kind": kind_stats,
        "shape_c_total": len(rules_c),
        "pettachainer_exports": {
            "pettachainer_rules_exported": export_counts["pettachainer_rules_exported"],
            "pettachainer_ext_rules_exported": export_counts["pettachainer_ext_rules_exported"],
        },
        "mork_exports": {
            "mork_rules_exported": export_counts["mork_rules_exported"],
            "mork_max_symbol_bytes": export_counts["mork_max_symbol_bytes"],
        },
        "samples": {
            "shape_a_top_overall": top_samples(rules_a, lambda r: True, 8),
            "shape_a_treats_rhs": top_samples(rules_a, lambda r: r["rhs_pat"][0] == "Treats", 8),
            "shape_a_pure_intensional_treats": top_samples(
                rules_a, lambda r: r["rhs_pat"][0] == "Treats" and r["ext_overlap"] == 0, 8
            ),
            "shape_c_treats_rhs": top_samples(rules_c, lambda r: r["rhs_rel"] == "Treats", 12),
            "shape_c_other_rhs": top_samples(rules_c, lambda r: r["rhs_rel"] != "Treats", 12),
        },
        "outputs": {
            "semchem_rules": str(semchem_out),
            "pettachainer_rules": str(pc_out),
            "pettachainer_ext_rules": str(pc_ext_out) if pc_ext_out else None,
            "mork_rules": str(mork_out),
        },
    }
    summary_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
