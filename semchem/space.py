"""Backend-neutral §10.1 knowledge-base and rule index for Semantic Chemistry.

Keeps storage, indexing, and pattern lookup behind a clean `SpaceIndex` boundary
so the chamber loop can later swap from pure Python dicts to PeTTa, MORK (.act),
or Option 2's virtual on-demand cold reservoir without changing chamber logic.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from .pln import STV, counts_to_stv, stv_to_counts

EdgeKey = tuple[str, str, str]  # (rel, src, dst)
ShapeAPattern = tuple[str, str, str]  # (rel, slot: "src"|"dst", anchor_node)

GRAPH_RE = re.compile(r"^\(sem-graph\s+([^\s)]+)\)$")
NODE_KIND_RE = re.compile(r"^\(sem-node-kind\s+([^\s)]+)\s+([^\s)]+)\)$")
NODE_LABEL_RE = re.compile(r'^\(sem-node-label\s+([^\s)]+)\s+"(.*)"\)$')
EDGE_RE = re.compile(r"^\(sem-edge\s+([^\s)]+)\s+([^\s)]+)\s+([^\s)]+)\s+([^\s)]+)\s+([^\s)]+)\)$")
EDGE_TV_RE = re.compile(r"^\(sem-edge-tv\s+([^\s)]+)\s+([^\s)]+)\s+stv\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\)$")

RULE_SHAPE_RE = re.compile(r"^\(rule-shape\s+([^\s)]+)\s+([^\s)]+)\)$")
RULE_LHS_RE = re.compile(r"^\(rule-lhs\s+([^\s)]+)\s+(.*)\)$")
RULE_RHS_RE = re.compile(r"^\(rule-rhs\s+([^\s)]+)\s+(.*)\)$")
RULE_TV_RE = re.compile(r"^\(rule-tv\s+([^\s)]+)\s+([^\s)]+)\s+([0-9eE.+\-]+)\s+([0-9eE.+\-]+)\)$")
INNER_EDGE_RE = re.compile(r"\(sem-edge\s+[^\s)]+\s+[^\s)]+\s+([^\s)]+)\s+([^\s)]+)\s+([^\s)]+)\)")


@dataclass(frozen=True, slots=True)
class ShapeARule:
    rule_id: str
    lhs: ShapeAPattern
    rhs: ShapeAPattern
    s_int: float
    c_int: float
    s_ext: float
    c_ext: float

    def tv(self, source: str = "intensional") -> STV:
        if source == "extensional":
            return (self.s_ext, self.c_ext)
        return (self.s_int, self.c_int)


@dataclass(frozen=True, slots=True)
class ShapeCPremise:
    rel: str
    src_var: str
    dst_var: str


@dataclass(frozen=True, slots=True)
class ShapeCRule:
    rule_id: str
    premises: tuple[ShapeCPremise, ...]
    rhs_rel: str
    rhs_vars: tuple[str, str]
    s_int: float
    c_int: float
    s_ext: float
    c_ext: float
    same_end_kind: bool = False

    def tv(self, source: str = "intensional") -> STV:
        if source == "extensional":
            return (self.s_ext, self.c_ext)
        return (self.s_int, self.c_int)


@dataclass
class MoleculeState:
    edge_id: str
    key: EdgeKey
    is_food: bool
    food_counts: tuple[float, float]
    stv: STV
    born_tick: int
    last_updated_tick: int
    derivations: dict[tuple[str, tuple[EdgeKey, ...]], tuple[float, float]] = field(default_factory=dict)
    ancestors: set[EdgeKey] = field(default_factory=set)

    def recompute_stv(self, k: float = 10.0, c_max: float = 0.99) -> STV:
        """Deterministically recompute STV from food counts + sorted per-derivation counts."""
        wp, wm = self.food_counts
        for deriv_key in sorted(self.derivations.keys()):
            d_wp, d_wm = self.derivations[deriv_key]
            wp += d_wp
            wm += d_wm
        self.stv = counts_to_stv(wp, wm, k=k, c_max=c_max)
        return self.stv


def _parse_shape_a_pattern(expr: str) -> ShapeAPattern:
    m = INNER_EDGE_RE.search(expr)
    if not m:
        raise ValueError(f"Cannot parse Shape-A pattern: {expr!r}")
    rel, a, b = m.groups()
    if a == "?x" and b != "?x":
        return (rel, "src", b)
    if b == "?x" and a != "?x":
        return (rel, "dst", a)
    raise ValueError(f"Expected single ?x variable in Shape-A pattern: {expr!r}")


def _parse_shape_c_premises(expr: str) -> tuple[ShapeCPremise, ...]:
    matches = INNER_EDGE_RE.findall(expr)
    if len(matches) < 2:
        raise ValueError(f"Expected >= 2 premise edges in Shape-C LHS: {expr!r}")
    return tuple(ShapeCPremise(rel=r, src_var=a, dst_var=b) for r, a, b in matches)


def _parse_shape_c_rhs(expr: str) -> tuple[str, tuple[str, str]]:
    m = INNER_EDGE_RE.search(expr)
    if not m:
        raise ValueError(f"Cannot parse Shape-C RHS: {expr!r}")
    rel, a, b = m.groups()
    return rel, (a, b)


class SpaceIndex:
    """In-memory indexed §10.1 graph & rule space with clean backend interface."""

    def __init__(self, k_lookahead: float = 10.0, c_max: float = 0.99) -> None:
        self.k_lookahead = k_lookahead
        self.c_max = c_max
        self.graph_id: str = "G_hetionet"
        self.node_kind: dict[str, str] = {}
        self.node_label: dict[str, str] = {}
        self.rel_sig: dict[str, tuple[str, str]] = {}
        self.sym_rels: set[str] = set()

        # Molecules M_t and food set F
        self.molecules: dict[EdgeKey, MoleculeState] = {}
        self.food_keys: list[EdgeKey] = []
        self.food_key_set: set[EdgeKey] = set()
        self._next_derived_id: int = 1

        # Directional adjacency over all active molecules in M_t:
        # adj_fwd[rel][src] -> sorted/set dsts; adj_bwd[rel][dst] -> set srcs
        self.adj_fwd: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        self.adj_bwd: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        self.incident_food: dict[str, list[EdgeKey]] = defaultdict(list)

        # Indexed rules
        self.shape_a_by_lhs: dict[ShapeAPattern, list[ShapeARule]] = defaultdict(list)
        self.shape_a_by_id: dict[str, ShapeARule] = {}
        self.shape_c_rules: list[ShapeCRule] = []
        self.shape_c_by_id: dict[str, ShapeCRule] = {}
        self.shape_c_by_rel: dict[str, list[tuple[ShapeCRule, int]]] = defaultdict(list)

        # Transparent loading stats
        self.load_stats: dict[str, int] = {
            "kb_nodes": 0,
            "kb_food_edges": 0,
            "shape_a_loaded": 0,
            "shape_c_loaded": 0,
            "rules_skipped_disabled": 0,
            "rules_skipped_zero_strength": 0,
        }

    def load_kb(self, kb_path: Path) -> None:
        """Load base §10.1 KB facts as Food Set F at tick 0."""
        raw_edges: list[tuple[str, str, str, str]] = []  # (edge_id, rel, u, v)
        edge_tvs: dict[str, STV] = {}

        with kb_path.open("r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith(";"):
                    continue
                if line.startswith("(sem-graph "):
                    m = GRAPH_RE.match(line)
                    if m:
                        self.graph_id = m.group(1)
                elif line.startswith("(sem-node-kind "):
                    m = NODE_KIND_RE.match(line)
                    if m:
                        self.node_kind[m.group(1)] = m.group(2)
                elif line.startswith("(sem-node-label "):
                    m = NODE_LABEL_RE.match(line)
                    if m:
                        lbl = m.group(2).replace('\\"', '"').replace("\\\\", "\\")
                        self.node_label[m.group(1)] = lbl
                elif line.startswith("(sem-edge "):
                    m = EDGE_RE.match(line)
                    if m:
                        self.graph_id = m.group(1)
                        raw_edges.append((m.group(2), m.group(3), m.group(4), m.group(5)))
                elif line.startswith("(sem-edge-tv "):
                    m = EDGE_TV_RE.match(line)
                    if m:
                        edge_tvs[m.group(2)] = (float(m.group(3)), float(m.group(4)))

        edge_key_set = {(rel, u, v) for _, rel, u, v in raw_edges}
        rels = sorted({rel for _, rel, _, _ in raw_edges})
        self.sym_rels = {
            r for r in rels
            if all((r, v, u) in edge_key_set for _, r2, u, v in raw_edges if r2 == r)
        }

        for _, rel, u, v in raw_edges:
            if rel not in self.rel_sig and u in self.node_kind and v in self.node_kind:
                self.rel_sig[rel] = (self.node_kind[u], self.node_kind[v])

        # Sort canonically by EdgeKey for deterministic iteration everywhere
        raw_edges.sort(key=lambda item: (item[1], item[2], item[3], item[0]))
        for eid, rel, u, v in raw_edges:
            key: EdgeKey = (rel, u, v)
            if key in self.molecules:
                continue
            stv = edge_tvs.get(eid, (0.9, 0.9))
            fcounts = stv_to_counts(stv[0], stv[1], k=self.k_lookahead, c_max=self.c_max)
            mol = MoleculeState(
                edge_id=eid,
                key=key,
                is_food=True,
                food_counts=fcounts,
                stv=stv,
                born_tick=0,
                last_updated_tick=0,
            )
            self.molecules[key] = mol
            self.food_keys.append(key)
            self.food_key_set.add(key)
            self.adj_fwd[rel][u].add(v)
            self.adj_bwd[rel][v].add(u)
            self.incident_food[u].append(key)
            if v != u:
                self.incident_food[v].append(key)

        for nid in self.incident_food:
            self.incident_food[nid].sort()

        self.load_stats["kb_nodes"] = len(self.node_kind)
        self.load_stats["kb_food_edges"] = len(self.food_keys)

    def load_rules(
        self,
        rules_path: Path,
        rule_tv_source: str = "intensional",
        disabled_rules: Iterable[str] | None = None,
        allow_zero_strength: bool = False,
    ) -> None:
        """Parse and index §10.1 Shape-A and Shape-C rules from a mined .metta file."""
        disabled = set(disabled_rules or ())
        shapes: dict[str, str] = {}
        lhs_raw: dict[str, str] = {}
        rhs_raw: dict[str, str] = {}
        tvs: dict[str, dict[str, STV]] = defaultdict(dict)

        with rules_path.open("r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith(";"):
                    continue
                if line.startswith("(rule-shape "):
                    m = RULE_SHAPE_RE.match(line)
                    if m:
                        shapes[m.group(1)] = m.group(2)
                elif line.startswith("(rule-lhs "):
                    m = RULE_LHS_RE.match(line)
                    if m:
                        lhs_raw[m.group(1)] = m.group(2)
                elif line.startswith("(rule-rhs "):
                    m = RULE_RHS_RE.match(line)
                    if m:
                        rhs_raw[m.group(1)] = m.group(2)
                elif line.startswith("(rule-tv "):
                    m = RULE_TV_RE.match(line)
                    if m:
                        tvs[m.group(1)][m.group(2)] = (float(m.group(3)), float(m.group(4)))

        skipped_disabled = 0
        skipped_zero = 0

        for rid in sorted(shapes.keys()):
            if rid in disabled:
                skipped_disabled += 1
                continue
            shape = shapes[rid]
            if rid not in lhs_raw or rid not in rhs_raw:
                continue
            r_tvs = tvs.get(rid, {})
            s_int, c_int = r_tvs.get("intensional-implication", (0.0, 0.0))
            s_ext, c_ext = r_tvs.get("extensional-implication", (0.0, 0.0))
            active_s = s_ext if rule_tv_source == "extensional" else s_int
            if not allow_zero_strength and active_s <= 0.0:
                skipped_zero += 1
                continue

            if shape == "shape-a":
                lhs_pat = _parse_shape_a_pattern(lhs_raw[rid])
                rhs_pat = _parse_shape_a_pattern(rhs_raw[rid])
                rule_a = ShapeARule(
                    rule_id=rid,
                    lhs=lhs_pat,
                    rhs=rhs_pat,
                    s_int=s_int,
                    c_int=c_int,
                    s_ext=s_ext,
                    c_ext=c_ext,
                )
                self.shape_a_by_lhs[lhs_pat].append(rule_a)
                self.shape_a_by_id[rid] = rule_a
            elif shape == "shape-c":
                premises = _parse_shape_c_premises(lhs_raw[rid])
                rhs_rel, rhs_vars = _parse_shape_c_rhs(rhs_raw[rid])
                sig = self.rel_sig.get(rhs_rel)
                same_end = (sig is not None and sig[0] == sig[1]) or (rhs_rel in self.sym_rels)
                rule_c = ShapeCRule(
                    rule_id=rid,
                    premises=premises,
                    rhs_rel=rhs_rel,
                    rhs_vars=rhs_vars,
                    s_int=s_int,
                    c_int=c_int,
                    s_ext=s_ext,
                    c_ext=c_ext,
                    same_end_kind=same_end,
                )
                self.shape_c_rules.append(rule_c)
                self.shape_c_by_id[rid] = rule_c
                for slot_idx, prem in enumerate(premises):
                    self.shape_c_by_rel[prem.rel].append((rule_c, slot_idx))

        for pat in self.shape_a_by_lhs:
            self.shape_a_by_lhs[pat].sort(key=lambda r: r.rule_id)
        self.shape_c_rules.sort(key=lambda r: r.rule_id)
        for rel in self.shape_c_by_rel:
            self.shape_c_by_rel[rel].sort(key=lambda item: (item[0].rule_id, item[1]))

        self.load_stats["shape_a_loaded"] = len(self.shape_a_by_id)
        self.load_stats["shape_c_loaded"] = len(self.shape_c_by_id)
        self.load_stats["rules_skipped_disabled"] = skipped_disabled
        self.load_stats["rules_skipped_zero_strength"] = skipped_zero

    def resolve_entity_id(self, query: str, kind_filter: str | None = None) -> str:
        """Resolve either a node ID (e.g. N_Disease_DOID_6364) or human label (e.g. migraine)."""
        if query in self.node_kind:
            if kind_filter is None or self.node_kind[query] == kind_filter:
                return query
        q_low = query.strip().lower()
        exact = [
            nid for nid, lbl in self.node_label.items()
            if lbl.lower() == q_low and (kind_filter is None or self.node_kind.get(nid) == kind_filter)
        ]
        if exact:
            return sorted(exact)[0]
        partial = [
            nid for nid, lbl in self.node_label.items()
            if q_low in lbl.lower() and (kind_filter is None or self.node_kind.get(nid) == kind_filter)
        ]
        if len(partial) == 1:
            return partial[0]
        if partial:
            names = [f"{nid} ({self.node_label[nid]})" for nid in sorted(partial)[:5]]
            raise ValueError(f"Ambiguous entity {query!r}; matches: {', '.join(names)}")
        raise ValueError(f"Entity not found in KB: {query!r} (kind_filter={kind_filter!r})")

    def neighborhood_food_edges(self, seed_node: str, hops: int = 1) -> list[EdgeKey]:
        """Collect all food edges within `hops` undirected hops of `seed_node`."""
        visited_nodes: set[str] = {seed_node}
        frontier_nodes: set[str] = {seed_node}
        collected_edges: set[EdgeKey] = set()
        for _ in range(max(1, hops)):
            next_nodes: set[str] = set()
            for nid in sorted(frontier_nodes):
                for ek in self.incident_food.get(nid, ()):
                    collected_edges.add(ek)
                    _, u, v = ek
                    if u not in visited_nodes:
                        next_nodes.add(u)
                    if v not in visited_nodes:
                        next_nodes.add(v)
            visited_nodes |= next_nodes
            frontier_nodes = next_nodes
            if not frontier_nodes:
                break
        return sorted(collected_edges)

    def get_molecule(self, key: EdgeKey) -> MoleculeState | None:
        return self.molecules.get(key)

    def create_derived_molecule(self, key: EdgeKey, stv: STV, tick: int) -> MoleculeState:
        """Insert a brand-new derived molecule into M_t and update adjacency indexes."""
        rel, u, v = key
        eid = f"E_D_{self._next_derived_id}"
        self._next_derived_id += 1
        mol = MoleculeState(
            edge_id=eid,
            key=key,
            is_food=False,
            food_counts=(0.0, 0.0),
            stv=stv,
            born_tick=tick,
            last_updated_tick=tick,
        )
        self.molecules[key] = mol
        self.adj_fwd[rel][u].add(v)
        self.adj_bwd[rel][v].add(u)
        return mol

    def lookup_shape_a(self, edge_key: EdgeKey) -> list[tuple[ShapeARule, EdgeKey]]:
        """Return all (ShapeARule, product_edge) matches triggered by `edge_key`."""
        rel, u, v = edge_key
        out: list[tuple[ShapeARule, EdgeKey]] = []

        # Slot "src": pattern (rel, ?x, v) binds ?x = u
        for rule in self.shape_a_by_lhs.get((rel, "src", v), ()):
            r_rel, r_slot, r_anchor = rule.rhs
            prod: EdgeKey = (r_rel, u, r_anchor) if r_slot == "src" else (r_rel, r_anchor, u)
            if prod == edge_key:
                continue
            if r_rel in self.sym_rels and prod[1] == prod[2]:
                continue
            out.append((rule, prod))

        # Slot "dst": pattern (rel, u, ?x) binds ?x = v (for asymmetric relations)
        if rel not in self.sym_rels:
            for rule in self.shape_a_by_lhs.get((rel, "dst", u), ()):
                r_rel, r_slot, r_anchor = rule.rhs
                prod = (r_rel, v, r_anchor) if r_slot == "src" else (r_rel, r_anchor, v)
                if prod == edge_key:
                    continue
                if r_rel in self.sym_rels and prod[1] == prod[2]:
                    continue
                out.append((rule, prod))

        return out

    def match_shape_c_semi_naive(
        self,
        frontier_keys: Sequence[EdgeKey],
    ) -> list[tuple[ShapeCRule, tuple[EdgeKey, ...], EdgeKey]]:
        """Semi-naive N-premise join (N >= 2) where >= 1 premise is in `frontier_keys`.

        To guarantee zero duplicate matches when multiple premises of the same rule
        grounding are in the frontier simultaneously, each grounding is anchored
        exclusively at the lowest premise index `anchor_slot` that belongs to
        `frontier_set` (any slot < anchor_slot must NOT be in `frontier_set`).
        """
        if not frontier_keys or not self.shape_c_rules:
            return []

        frontier_set = set(frontier_keys)
        frontier_by_rel: dict[str, list[EdgeKey]] = defaultdict(list)
        for ek in frontier_keys:
            frontier_by_rel[ek[0]].append(ek)
        for rel in frontier_by_rel:
            frontier_by_rel[rel].sort()

        results: list[tuple[ShapeCRule, tuple[EdgeKey, ...], EdgeKey]] = []

        for rule in self.shape_c_rules:
            n_prem = len(rule.premises)
            for anchor_slot, anchor_prem in enumerate(rule.premises):
                seed_edges = frontier_by_rel.get(anchor_prem.rel)
                if not seed_edges:
                    continue

                # Precompute a connected join order for the remaining slots starting from anchor_slot
                bound_vars = {anchor_prem.src_var, anchor_prem.dst_var}
                remaining = [i for i in range(n_prem) if i != anchor_slot]
                join_order: list[int] = []
                while remaining:
                    picked = None
                    for idx in remaining:
                        p = rule.premises[idx]
                        if p.src_var in bound_vars or p.dst_var in bound_vars:
                            picked = idx
                            break
                    if picked is None:
                        picked = remaining[0]
                    join_order.append(picked)
                    p = rule.premises[picked]
                    bound_vars.add(p.src_var)
                    bound_vars.add(p.dst_var)
                    remaining.remove(picked)

                for seed_edge in seed_edges:
                    _, su, sv = seed_edge
                    if anchor_prem.src_var == anchor_prem.dst_var and su != sv:
                        continue
                    init_env = {anchor_prem.src_var: su, anchor_prem.dst_var: sv}
                    matched_edges: list[EdgeKey | None] = [None] * n_prem
                    matched_edges[anchor_slot] = seed_edge

                    self._extend_shape_c_join(
                        rule=rule,
                        anchor_slot=anchor_slot,
                        join_order=join_order,
                        depth=0,
                        env=init_env,
                        matched_edges=matched_edges,
                        frontier_set=frontier_set,
                        out=results,
                    )

        return results

    def _extend_shape_c_join(
        self,
        rule: ShapeCRule,
        anchor_slot: int,
        join_order: list[int],
        depth: int,
        env: dict[str, str],
        matched_edges: list[EdgeKey | None],
        frontier_set: set[EdgeKey],
        out: list[tuple[ShapeCRule, tuple[EdgeKey, ...], EdgeKey]],
    ) -> None:
        if depth == len(join_order):
            x_val = env[rule.rhs_vars[0]]
            y_val = env[rule.rhs_vars[1]]
            if rule.same_end_kind and x_val == y_val:
                return
            prod: EdgeKey = (rule.rhs_rel, x_val, y_val)
            prem_tuple = tuple(e for e in matched_edges if e is not None)
            if prod in prem_tuple:
                return
            out.append((rule, prem_tuple, prod))
            return

        slot = join_order[depth]
        prem = rule.premises[slot]
        rel = prem.rel
        u_bound = prem.src_var in env
        v_bound = prem.dst_var in env

        if u_bound and v_bound:
            u = env[prem.src_var]
            v = env[prem.dst_var]
            ek: EdgeKey = (rel, u, v)
            if ek not in self.molecules:
                return
            if slot < anchor_slot and ek in frontier_set:
                return
            matched_edges[slot] = ek
            self._extend_shape_c_join(rule, anchor_slot, join_order, depth + 1, env, matched_edges, frontier_set, out)
            matched_edges[slot] = None
        elif u_bound:
            u = env[prem.src_var]
            neighbors = self.adj_fwd[rel].get(u)
            if not neighbors:
                return
            for v in sorted(neighbors):
                ek = (rel, u, v)
                if slot < anchor_slot and ek in frontier_set:
                    continue
                env[prem.dst_var] = v
                matched_edges[slot] = ek
                self._extend_shape_c_join(rule, anchor_slot, join_order, depth + 1, env, matched_edges, frontier_set, out)
                matched_edges[slot] = None
                del env[prem.dst_var]
        elif v_bound:
            v = env[prem.dst_var]
            neighbors = self.adj_bwd[rel].get(v)
            if not neighbors:
                return
            for u in sorted(neighbors):
                ek = (rel, u, v)
                if slot < anchor_slot and ek in frontier_set:
                    continue
                env[prem.src_var] = u
                matched_edges[slot] = ek
                self._extend_shape_c_join(rule, anchor_slot, join_order, depth + 1, env, matched_edges, frontier_set, out)
                matched_edges[slot] = None
                del env[prem.src_var]
        else:
            # Disconnected fallback (not expected for connected Shape-C rules)
            for u in sorted(self.adj_fwd[rel].keys()):
                for v in sorted(self.adj_fwd[rel][u]):
                    if prem.src_var == prem.dst_var and u != v:
                        continue
                    ek = (rel, u, v)
                    if slot < anchor_slot and ek in frontier_set:
                        continue
                    env[prem.src_var] = u
                    env[prem.dst_var] = v
                    matched_edges[slot] = ek
                    self._extend_shape_c_join(rule, anchor_slot, join_order, depth + 1, env, matched_edges, frontier_set, out)
                    matched_edges[slot] = None
                    del env[prem.src_var]
                    if prem.dst_var != prem.src_var:
                        del env[prem.dst_var]

    def format_edge_readable(self, key: EdgeKey) -> str:
        rel, u, v = key
        lu = self.node_label.get(u, u)
        lv = self.node_label.get(v, v)
        return f"{rel}({lu}, {lv})"

    def export_derived_metta(self, out_path: Path, include_revised_food: bool = False) -> int:
        """Write §10.1 (sem-edge ...) and (sem-edge-tv ...) atoms for derived molecules."""
        count = 0
        with out_path.open("w", encoding="utf-8") as f:
            f.write(";; Derived Semantic Chemistry (§10.1) molecules from reaction chamber\n")
            for key in sorted(self.molecules.keys()):
                mol = self.molecules[key]
                if mol.is_food and not (include_revised_food and mol.derivations):
                    continue
                rel, u, v = key
                s_r = round(mol.stv[0], 6)
                c_r = round(mol.stv[1], 6)
                f.write(f"(sem-edge {self.graph_id} {mol.edge_id} {rel} {u} {v})\n")
                f.write(f"(sem-edge-tv {self.graph_id} {mol.edge_id} stv {s_r} {c_r})\n")
                count += 1
        return count
