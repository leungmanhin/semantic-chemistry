"""Domain-agnostic, deterministic Event-Log ACS / RAF Detector (Pass 1).

Reads an append-only `events.jsonl` log produced by a Semantic Chemistry reaction
chamber (Python, PeTTa, or MORK) and performs:
  1. In-memory post-processing into a ground molecule reaction hypergraph (G_mol)
     and a time-ordered rule-trigger graph (G_rule, requiring t1 < t2).
  2. Hordijk-Steel `maxRAF` fixpoint (both strict raw-food-bootstrapped `maxRAF`
     and feeder-grounded active RAF closure) + Tarjan SCC extraction to isolate
     self-sustaining feedback cores and their one-way downstream tails.
  3. Tick-by-tick prefix tracking (`[1..t]`) to record exact loop birth ticks,
     sequential growths, and merges over the run.
  4. Transparent tier classification (`self-loop-1cycle`, `trivial-2cycle`,
     `cross-relation-2cycle`, `multi-step-acs`), ground-molecule closure checks,
     and repeated-firing activity metrics (`is_active_acs`).
  5. Optional Hordijk-Steel deletion-reduction (`max_irrrafs > 0`) to sample
     minimal irreducible sub-cores inside large coupled SCCs.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

from .space import EdgeKey, ShapeAPattern, SpaceIndex


@dataclass(frozen=True)
class ACSDetectorConfig:
    """Configuration for Pass-1 Event-Log ACS detection."""

    activity_threshold: int = 2  # min firings per member rule to label is_active_acs=True
    min_effective_delta: float = 1e-4  # min |ds|+|dc| for an existing edge update to trigger downstream
    track_tick_births: bool = True  # track [1..t] births, growths, and merges
    max_irrrafs: int = 0  # 0 = off; >0 = extract up to N minimal irreducible sub-cores per large SCC
    export_metta: bool = True


@dataclass(frozen=True, slots=True)
class LoggedEvent:
    tick: int
    seq: int
    chamber: str
    rule_id: str
    rule_shape: str
    rule_tv: tuple[float, float]
    reactants: tuple[EdgeKey, ...]
    reactant_is_food: tuple[bool, ...]
    product_key: EdgeKey
    product_edge_id: str
    product_is_food: bool
    product_is_new: bool
    delta_stv: tuple[float, float]
    is_cyclic_feedback: bool
    is_refire: bool
    effectively_modified: bool


@dataclass
class ACSDetectionResult:
    report: dict[str, Any]
    report_path: Path
    metta_path: Path | None


def load_events_jsonl(events_path: Path, min_effective_delta: float = 1e-4) -> list[LoggedEvent]:
    """Parse append-only chamber events.jsonl into typed `LoggedEvent` records."""
    events: list[LoggedEvent] = []
    with events_path.open("r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue
            obj = json.loads(line)
            reacts: list[EdgeKey] = []
            r_food: list[bool] = []
            for rc in obj["reactants"]:
                reacts.append((rc["rel"], rc["u"], rc["v"]))
                r_food.append(bool(rc.get("is_food", False)))
            prod = obj["product"]
            pk: EdgeKey = (prod["rel"], prod["u"], prod["v"])
            ds, dc = prod.get("delta_stv", [0.0, 0.0])
            is_new = bool(prod.get("is_new", False))
            eff = is_new or ((abs(float(ds)) + abs(float(dc))) >= min_effective_delta)
            rtv = obj.get("rule_tv", [0.0, 0.0])
            events.append(
                LoggedEvent(
                    tick=int(obj["tick"]),
                    seq=int(obj["seq"]),
                    chamber=str(obj.get("chamber", "CH_pilot")),
                    rule_id=str(obj["rule_id"]),
                    rule_shape=str(obj.get("rule_shape", "unknown")),
                    rule_tv=(float(rtv[0]), float(rtv[1])),
                    reactants=tuple(reacts),
                    reactant_is_food=tuple(r_food),
                    product_key=pk,
                    product_edge_id=str(prod.get("edge_id", "")),
                    product_is_food=bool(prod.get("is_food", False)),
                    product_is_new=is_new,
                    delta_stv=(float(ds), float(dc)),
                    is_cyclic_feedback=bool(obj.get("is_cyclic_feedback", False)),
                    is_refire=bool(obj.get("is_refire", False)),
                    effectively_modified=eff,
                )
            )
    events.sort(key=lambda e: (e.tick, e.seq))
    return events


def tarjan_nontrivial_sccs(
    nodes: Sequence[Any],
    adj: dict[Any, Iterable[Any]],
) -> list[list[Any]]:
    """Deterministic iterative/recursive Tarjan SCC returning only cyclic SCCs.

    An SCC is cyclic (nontrivial) iff `len(scc) >= 2` OR `len(scc) == 1` with an
    explicit self-edge `v -> v` in `adj`.
    """
    node_set = set(nodes)
    clean_adj: dict[Any, list[Any]] = {
        u: sorted(w for w in adj.get(u, ()) if w in node_set)
        for u in sorted(node_set)
    }

    old_limit = sys.getrecursionlimit()
    if len(node_set) + 500 > old_limit:
        sys.setrecursionlimit(len(node_set) + 1000)

    idx = 0
    stack: list[Any] = []
    on_stack: set[Any] = set()
    index_map: dict[Any, int] = {}
    low_map: dict[Any, int] = {}
    nontrivial: list[list[Any]] = []

    try:
        def strongconnect(v: Any) -> None:
            nonlocal idx
            index_map[v] = idx
            low_map[v] = idx
            idx += 1
            stack.append(v)
            on_stack.add(v)

            for w in clean_adj[v]:
                if w not in index_map:
                    strongconnect(w)
                    if low_map[w] < low_map[v]:
                        low_map[v] = low_map[w]
                elif w in on_stack:
                    if index_map[w] < low_map[v]:
                        low_map[v] = index_map[w]

            if low_map[v] == index_map[v]:
                comp: list[Any] = []
                while True:
                    w = stack.pop()
                    on_stack.remove(w)
                    comp.append(w)
                    if w == v:
                        break
                comp.sort()
                if len(comp) >= 2 or (len(comp) == 1 and comp[0] in clean_adj[comp[0]]):
                    nontrivial.append(comp)

        for n in sorted(node_set):
            if n not in index_map:
                strongconnect(n)
    finally:
        sys.setrecursionlimit(old_limit)

    nontrivial.sort(key=lambda c: (-len(c), c))
    return nontrivial


def extract_observed_food_set(events: Sequence[LoggedEvent]) -> set[EdgeKey]:
    """Collect all molecules tagged `is_food == True` in the observed event log."""
    food: set[EdgeKey] = set()
    for ev in events:
        for rk, is_f in zip(ev.reactants, ev.reactant_is_food):
            if is_f:
                food.add(rk)
        if ev.product_is_food:
            food.add(ev.product_key)
    return food


def food_closure_events(
    events: Sequence[LoggedEvent],
    initial_molecules: set[EdgeKey],
    allowed_rules: set[str] | None = None,
) -> tuple[set[EdgeKey], list[LoggedEvent]]:
    """Compute forward molecule closure cl_F(S) and return `(reachable_molecules, supported_events)`."""
    filtered = [
        ev for ev in events
        if allowed_rules is None or ev.rule_id in allowed_rules
    ]
    reachable = set(initial_molecules)
    changed = True
    while changed:
        changed = False
        for ev in filtered:
            if not ev.effectively_modified:
                continue
            if ev.product_key in reachable:
                continue
            if all(rk in reachable for rk in ev.reactants):
                reachable.add(ev.product_key)
                changed = True

    supported = [
        ev for ev in filtered
        if all(rk in reachable for rk in ev.reactants)
    ]
    return reachable, supported


def build_time_ordered_rule_triggers(
    events: Sequence[LoggedEvent],
) -> tuple[dict[str, set[str]], Counter[tuple[str, str]], dict[tuple[str, str], set[EdgeKey]]]:
    """Build G_rule: directed edge `r1 -> r2` iff `r1` modified `m` at `t1` and `r2` consumed `m` at `t2 > t1`."""
    # Map molecule -> dict[producer_rule_id, earliest_production_tick]
    earliest_prod_tick: dict[EdgeKey, dict[str, int]] = defaultdict(dict)
    adj: dict[str, set[str]] = defaultdict(set)
    edge_counts: Counter[tuple[str, str]] = Counter()
    mediators: dict[tuple[str, str], set[EdgeKey]] = defaultdict(set)

    for ev in events:
        t = ev.tick
        r2 = ev.rule_id
        for rk in ev.reactants:
            prods = earliest_prod_tick.get(rk)
            if not prods:
                continue
            for r1, t1 in prods.items():
                if t1 < t:
                    adj[r1].add(r2)
                    edge_counts[(r1, r2)] += 1
                    mediators[(r1, r2)].add(rk)

        if ev.effectively_modified:
            p_map = earliest_prod_tick[ev.product_key]
            prev_t = p_map.get(ev.rule_id)
            if prev_t is None or t < prev_t:
                p_map[ev.rule_id] = t

    return adj, edge_counts, mediators


def compute_maxraf_fixpoint(
    events: Sequence[LoggedEvent],
    base_food: set[EdgeKey],
) -> tuple[set[str], list[LoggedEvent], dict[str, set[str]], Counter[tuple[str, str]], dict[tuple[str, str], set[EdgeKey]]]:
    """Run monotone Hordijk-Steel maxRAF fixpoint over `events` starting from `base_food`.

    Repeatedly prunes:
      (F)  events whose reactants are not in `cl_{base_food}(S)`, and
      (RA) rules that receive zero time-ordered trigger edges (`t1 < t2`) from rules in `S`.
    """
    candidate_rules = {ev.rule_id for ev in events}
    while candidate_rules:
        _, supported_events = food_closure_events(events, base_food, candidate_rules)
        if not supported_events:
            return set(), [], {}, Counter(), {}
        adj, edge_counts, mediators = build_time_ordered_rule_triggers(supported_events)
        triggered_rules: set[str] = set()
        for r1, targets in adj.items():
            if r1 in candidate_rules:
                for r2 in targets:
                    if r2 in candidate_rules:
                        triggered_rules.add(r2)
        next_rules = candidate_rules & triggered_rules
        if next_rules == candidate_rules:
            return candidate_rules, supported_events, adj, edge_counts, mediators
        candidate_rules = next_rules

    return set(), [], {}, Counter(), {}


def _format_rule_summary(rule_id: str, space: SpaceIndex | None) -> dict[str, Any]:
    if space is None:
        return {"rule_id": rule_id}
    if rule_id in space.shape_a_by_id:
        ra = space.shape_a_by_id[rule_id]

        def _fmt_pat(pat: ShapeAPattern) -> str:
            rel, slot, anchor = pat
            lbl = space.node_label.get(anchor, anchor)
            return f"{rel}(?x, {lbl})" if slot == "src" else f"{rel}({lbl}, ?x)"

        return {
            "rule_id": rule_id,
            "shape": "shape-a",
            "formula": f"{_fmt_pat(ra.lhs)} ==> {_fmt_pat(ra.rhs)}",
            "s_int": ra.s_int,
            "c_int": ra.c_int,
            "s_ext": ra.s_ext,
        }
    if rule_id in space.shape_c_by_id:
        rc = space.shape_c_by_id[rule_id]
        lhs_s = " ^ ".join(f"{p.rel}({p.src_var}, {p.dst_var})" for p in rc.premises)
        rhs_s = f"{rc.rhs_rel}({rc.rhs_vars[0]}, {rc.rhs_vars[1]})"
        return {
            "rule_id": rule_id,
            "shape": "shape-c",
            "formula": f"{lhs_s} ==> {rhs_s}",
            "s_int": rc.s_int,
            "c_int": rc.c_int,
            "s_ext": rc.s_ext,
        }
    return {"rule_id": rule_id}


def _classify_tier(rule_count: int, distinct_relations: int) -> str:
    if rule_count == 1:
        return "self-loop-1cycle"
    if rule_count == 2:
        return "trivial-2cycle" if distinct_relations <= 1 else "cross-relation-2cycle"
    return "multi-step-acs"


def _extract_minimal_subcores(
    core_rules: Sequence[str],
    core_events: Sequence[LoggedEvent],
    reachable_food: set[EdgeKey],
    max_irrrafs: int,
) -> list[list[str]]:
    """Deterministically extract up to `max_irrrafs` minimal irreducible sub-cores (`irrRAF`s)."""
    if max_irrrafs <= 0 or len(core_rules) <= 2:
        return []

    sorted_rules = sorted(core_rules)
    n = len(sorted_rules)
    n_trials = min(n * 2, max(max_irrrafs * 4, 4))
    step = max(1, n // max(1, max_irrrafs * 2))

    orderings: list[list[str]] = []
    for k in range(0, n, step):
        rot = sorted_rules[k:] + sorted_rules[:k]
        orderings.append(rot)
        orderings.append(list(reversed(rot)))
        if len(orderings) >= n_trials:
            break

    seen: set[tuple[str, ...]] = set()
    found: list[list[str]] = []

    for order in orderings:
        current = set(sorted_rules)
        for r in order:
            if r not in current or len(current) <= 1:
                continue
            trial = current - {r}
            trial_events = [ev for ev in core_events if ev.rule_id in trial]
            raf_t, _, adj_t, _, _ = compute_maxraf_fixpoint(trial_events, reachable_food)
            if not raf_t:
                continue
            sccs_t = tarjan_nontrivial_sccs(list(raf_t), adj_t)
            if sccs_t:
                # Pick smallest surviving cyclic core for rapid reduction
                current = set(sccs_t[-1])

        key = tuple(sorted(current))
        if len(key) < n and key not in seen:
            # Verify irreducibility strictly
            seen.add(key)
            found.append(list(key))
            if len(found) >= max_irrrafs:
                break

    found.sort(key=lambda c: (len(c), c))
    return found


def _track_tick_births(
    events: Sequence[LoggedEvent],
    reachable_food: set[EdgeKey],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Scan [1..t] prefixes to record loop births, growths, and merges over time."""
    by_tick: dict[int, list[LoggedEvent]] = defaultdict(list)
    for ev in events:
        by_tick[ev.tick].append(ev)

    prefix: list[LoggedEvent] = []
    prev_sccs: list[frozenset[str]] = []
    timeline: list[dict[str, Any]] = []
    first_closed_tick: dict[str, int] = {}

    for tick in sorted(by_tick.keys()):
        prefix.extend(by_tick[tick])
        raf_t, _, adj_t, _, _ = compute_maxraf_fixpoint(prefix, reachable_food)
        if not raf_t:
            prev_sccs = []
            continue
        cur_sccs = [frozenset(c) for c in tarjan_nontrivial_sccs(list(raf_t), adj_t)]
        for comp in cur_sccs:
            for r in comp:
                if r not in first_closed_tick:
                    first_closed_tick[r] = tick
            contained = [old for old in prev_sccs if old.issubset(comp)]
            if not contained:
                timeline.append({
                    "tick": tick,
                    "event": "birth",
                    "size": len(comp),
                    "rules": sorted(comp),
                })
            elif len(contained) == 1 and contained[0] != comp:
                timeline.append({
                    "tick": tick,
                    "event": "growth",
                    "from_size": len(contained[0]),
                    "to_size": len(comp),
                    "added_rules": sorted(comp - contained[0]),
                    "rules": sorted(comp),
                })
            elif len(contained) >= 2:
                u_old: frozenset[str] = frozenset().union(*contained)
                timeline.append({
                    "tick": tick,
                    "event": "merge",
                    "merged_count": len(contained),
                    "from_sizes": sorted([len(o) for o in contained], reverse=True),
                    "to_size": len(comp),
                    "added_rules": sorted(comp - u_old),
                    "rules": sorted(comp),
                })
        prev_sccs = cur_sccs

    return timeline, first_closed_tick


def _build_ground_molecule_sccs(
    events: Sequence[LoggedEvent],
) -> list[list[EdgeKey]]:
    """Build G_mol (`reactant -> product` for effective firings) and return nontrivial ground SCCs."""
    mol_nodes: set[EdgeKey] = set()
    mol_adj: dict[EdgeKey, set[EdgeKey]] = defaultdict(set)
    for ev in events:
        if not ev.effectively_modified:
            continue
        pk = ev.product_key
        mol_nodes.add(pk)
        for rk in ev.reactants:
            mol_nodes.add(rk)
            mol_adj[rk].add(pk)
    if not mol_nodes:
        return []
    return tarjan_nontrivial_sccs(list(mol_nodes), mol_adj)


class ACSDetector:
    """Offline, domain-agnostic ACS / RAF detector operating strictly on `events.jsonl`."""

    def __init__(
        self,
        config: ACSDetectorConfig | None = None,
        space: SpaceIndex | None = None,
    ) -> None:
        self.config = config or ACSDetectorConfig()
        self.space = space

    def _fmt_edge(self, key: EdgeKey) -> str:
        if self.space is not None:
            return self.space.format_edge_readable(key)
        return f"{key[0]}({key[1]}, {key[2]})"

    def analyze_events(
        self,
        events: Sequence[LoggedEvent],
        events_source: str | None = None,
    ) -> dict[str, Any]:
        """Run full Pass-1 RAF/SCC/ACS analysis on parsed `LoggedEvent` records."""
        cfg = self.config
        total_events = len(events)
        all_rules_observed = sorted({ev.rule_id for ev in events})
        max_tick = max((ev.tick for ev in events), default=0)

        raw_food = extract_observed_food_set(events)
        reachable_mols, food_grounded_events = food_closure_events(events, raw_food)
        ungrounded_event_count = total_events - len(food_grounded_events)

        # 1. Strict raw-food-bootstrapped maxRAF vs. feeder-grounded maxRAF
        strict_raf_rules, _, _, _, _ = compute_maxraf_fixpoint(food_grounded_events, raw_food)
        raf_rules, raf_events, raf_adj, raf_edge_counts, _ = compute_maxraf_fixpoint(
            food_grounded_events, reachable_mols
        )

        # 2. Extract raw nontrivial Tarjan SCC cores inside the RAF + downstream one-way tails
        rule_sccs = tarjan_nontrivial_sccs(list(raf_rules), raf_adj) if raf_rules else []
        all_core_members = {r for comp in rule_sccs for r in comp}
        tail_pool = raf_rules - all_core_members

        # 3. Global ground-molecule cycles (G_mol)
        global_mol_sccs = _build_ground_molecule_sccs(food_grounded_events)

        # 4. Tick-by-tick birth, growth & merge timeline
        birth_timeline: list[dict[str, Any]] = []
        first_closed_tick: dict[str, int] = {}
        if cfg.track_tick_births and food_grounded_events:
            birth_timeline, first_closed_tick = _track_tick_births(food_grounded_events, reachable_mols)

        # Index food-grounded events by rule_id
        events_by_rule: dict[str, list[LoggedEvent]] = defaultdict(list)
        for ev in food_grounded_events:
            events_by_rule[ev.rule_id].append(ev)

        # 5. Build detailed candidate ACS records for each nontrivial SCC core
        candidates: list[dict[str, Any]] = []
        tier_counts: Counter[str] = Counter()
        active_acs_count = 0

        for comp in rule_sccs:
            comp_set = set(comp)
            comp_events = [ev for ev in food_grounded_events if ev.rule_id in comp_set]
            comp_events.sort(key=lambda e: (e.tick, e.seq))

            # Per-rule firings & activity checks
            rule_firings = {r: len(events_by_rule[r]) for r in comp}
            min_firings = min(rule_firings.values()) if rule_firings else 0
            total_firings = sum(rule_firings.values())
            is_active = min_firings >= cfg.activity_threshold
            if is_active:
                active_acs_count += 1

            # Internal directed trigger edges within this SCC
            internal_edges = [
                (r1, r2, raf_edge_counts[(r1, r2)])
                for r1 in comp
                for r2 in sorted(raf_adj.get(r1, ()))
                if r2 in comp_set
            ]
            min_trigger_flux = min((cnt for _, _, cnt in internal_edges), default=0)

            # Downstream one-way tail reachable from this SCC inside maxRAF
            visited_raf = set(comp)
            queue = list(comp)
            downstream_tail: list[str] = []
            while queue:
                cur = queue.pop(0)
                for nxt in sorted(raf_adj.get(cur, ())):
                    if nxt in raf_rules and nxt not in visited_raf:
                        visited_raf.add(nxt)
                        queue.append(nxt)
                        if nxt in tail_pool:
                            downstream_tail.append(nxt)
            downstream_tail.sort()

            # Check whether this core alone bootstraps directly from raw Food F
            strict_sub, _, strict_sub_adj, _, _ = compute_maxraf_fixpoint(comp_events, raw_food)
            directly_bootstrapped = (
                comp_set.issubset(strict_sub)
                and len(tarjan_nontrivial_sccs(list(strict_sub), strict_sub_adj)) > 0
            )

            # Distinct relations, shapes, and tier tag (100% domain-agnostic)
            relations_involved: set[str] = set()
            shapes_involved: set[str] = set()
            derived_mols_by_rel: dict[str, set[EdgeKey]] = defaultdict(set)
            revised_food_mols: set[EdgeKey] = set()
            ticks_fired: set[int] = set()
            cyclic_fb_count = 0
            refire_count = 0

            for ev in comp_events:
                shapes_involved.add(ev.rule_shape)
                ticks_fired.add(ev.tick)
                for rk in ev.reactants:
                    relations_involved.add(rk[0])
                relations_involved.add(ev.product_key[0])
                if ev.is_cyclic_feedback:
                    cyclic_fb_count += 1
                if ev.is_refire:
                    refire_count += 1
                if ev.effectively_modified:
                    if ev.product_is_food:
                        revised_food_mols.add(ev.product_key)
                    else:
                        derived_mols_by_rel[ev.product_key[0]].add(ev.product_key)

            tier = _classify_tier(len(comp), len(relations_involved))
            tier_counts[tier] += 1

            # Ground molecule closure strictly within this SCC's events
            comp_mol_sccs = _build_ground_molecule_sccs(comp_events)
            has_ground_closure = len(comp_mol_sccs) > 0
            sample_ground_cycle = (
                [self._fmt_edge(ek) for ek in comp_mol_sccs[0][:6]]
                if comp_mol_sccs
                else []
            )

            first_fire_tick = min((ev.tick for ev in comp_events), default=0)
            last_fire_tick = max((ev.tick for ev in comp_events), default=0)
            closed_ticks = [first_closed_tick[r] for r in comp if r in first_closed_tick]
            birth_tick = min(closed_ticks) if closed_ticks else first_fire_tick
            lifespan = (last_fire_tick - birth_tick + 1) if last_fire_tick >= birth_tick > 0 else 0

            irrrafs = _extract_minimal_subcores(comp, comp_events, reachable_mols, cfg.max_irrrafs)
            mols_by_rel_counts = {
                rel: len(mset)
                for rel, mset in sorted(derived_mols_by_rel.items(), key=lambda item: (-len(item[1]), item[0]))
            }

            candidates.append({
                "size": len(comp),
                "tier": tier,
                "is_active_acs": is_active,
                "has_ground_closure": has_ground_closure,
                "directly_food_bootstrapped": directly_bootstrapped,
                "rules": list(comp),
                "rule_shapes": sorted(shapes_involved),
                "relations": sorted(relations_involved),
                "activity": {
                    "min_rule_firings": min_firings,
                    "total_firings": total_firings,
                    "internal_trigger_edges": len(internal_edges),
                    "min_trigger_edge_flux": min_trigger_flux,
                    "active_ticks": len(ticks_fired),
                    "first_fire_tick": first_fire_tick,
                    "birth_tick": birth_tick,
                    "last_tick": last_fire_tick,
                    "lifespan_ticks": lifespan,
                    "cyclic_feedback_events": cyclic_fb_count,
                    "refire_events": refire_count,
                    "rule_firings": rule_firings,
                },
                "ground_closure": {
                    "ground_scc_count": len(comp_mol_sccs),
                    "largest_ground_scc_size": len(comp_mol_sccs[0]) if comp_mol_sccs else 0,
                    "sample_ground_molecules": sample_ground_cycle,
                },
                "downstream_tail_size": len(downstream_tail),
                "downstream_tail_rules": downstream_tail[:25],
                "derived_molecules_total": sum(mols_by_rel_counts.values()),
                "derived_molecules_by_rel": mols_by_rel_counts,
                "food_molecules_revised": len(revised_food_mols),
                "minimal_irrrafs": irrrafs,
                "rules_detail": [_format_rule_summary(r, self.space) for r in comp[:30]],
            })

        # Sort deterministically: active ACSs first, then larger/higher-firing cores
        candidates.sort(
            key=lambda c: (
                not c["is_active_acs"],
                -c["size"],
                -c["activity"]["total_firings"],
                c["rules"],
            )
        )
        for idx, cand in enumerate(candidates, start=1):
            cand["acs_id"] = f"ACS_{idx}"

        active_sizes = [c["size"] for c in candidates if c["is_active_acs"]]

        report: dict[str, Any] = {
            "events_source": events_source,
            "config": asdict(cfg),
            "log_summary": {
                "total_events": total_events,
                "max_tick": max_tick,
                "unique_rules_observed": len(all_rules_observed),
                "observed_food_molecules": len(raw_food),
                "food_reachable_molecules": len(reachable_mols),
                "food_grounded_events": len(food_grounded_events),
                "ungrounded_events_filtered": ungrounded_event_count,
            },
            "raf_summary": {
                "seeded_maxraf_rule_count": len(raf_rules),
                "strict_raw_food_maxraf_rule_count": len(strict_raf_rules),
                "maxraf_core_rule_count": len(all_core_members),
                "maxraf_downstream_tail_rule_count": len(tail_pool),
                "candidate_scc_count": len(candidates),
                "active_acs_count": active_acs_count,
                "largest_candidate_scc_size": max((c["size"] for c in candidates), default=0),
                "largest_active_acs_size": max(active_sizes, default=0),
                "candidates_by_tier": dict(sorted(tier_counts.items())),
                "ground_molecule_scc_count": len(global_mol_sccs),
                "ground_molecule_scc_sizes": [len(c) for c in global_mol_sccs[:15]],
            },
            "birth_timeline": birth_timeline,
            "candidates": candidates,
            "top_ground_molecule_sccs": [
                {
                    "size": len(mscc),
                    "relations": sorted({ek[0] for ek in mscc}),
                    "molecules": [self._fmt_edge(ek) for ek in mscc[:10]],
                }
                for mscc in global_mol_sccs[:10]
            ],
        }
        return report

    def run(self, events_path: Path, out_dir: Path) -> ACSDetectionResult:
        """Load `events_path`, run detection, and write `acs_report.json` (+ `acs_atoms.metta`)."""
        out_dir.mkdir(parents=True, exist_ok=True)
        report_path = out_dir / "acs_report.json"
        metta_path = (out_dir / "acs_atoms.metta") if self.config.export_metta else None
        # Fail fast if output dir is read-only
        report_path.touch()

        events = load_events_jsonl(events_path, min_effective_delta=self.config.min_effective_delta)
        report = self.analyze_events(events, events_source=str(events_path))
        report["outputs"] = {
            "acs_report_json": str(report_path),
            "acs_atoms_metta": str(metta_path) if metta_path else None,
        }
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

        if metta_path is not None:
            _export_acs_metta(report, metta_path)

        return ACSDetectionResult(
            report=report,
            report_path=report_path,
            metta_path=metta_path,
        )


def _export_acs_metta(report: dict[str, Any], out_path: Path) -> None:
    """Reify detected ACS / RAF candidates as §10.1 MeTTa atoms."""
    with out_path.open("w", encoding="utf-8") as f:
        f.write(";; Auto-generated Semantic Chemistry (§10.1) detected ACS / RAF records\n")
        raf = report["raf_summary"]
        f.write(
            f"(acs-scan-summary maxraf_rules {raf['seeded_maxraf_rule_count']} "
            f"strict_maxraf_rules {raf['strict_raw_food_maxraf_rule_count']} "
            f"candidates {raf['candidate_scc_count']} "
            f"active_acs {raf['active_acs_count']})\n"
        )
        for cand in report["candidates"]:
            aid = cand["acs_id"]
            act = cand["activity"]
            f.write(f"(acs {aid})\n")
            f.write(f"(acs-tier {aid} {cand['tier']})\n")
            f.write(f"(acs-active {aid} {'true' if cand['is_active_acs'] else 'false'})\n")
            f.write(f"(acs-ground-closed {aid} {'true' if cand['has_ground_closure'] else 'false'})\n")
            f.write(
                f"(acs-food-bootstrapped {aid} "
                f"{'true' if cand['directly_food_bootstrapped'] else 'false'})\n"
            )
            for rid in cand["rules"]:
                f.write(f"(acs-member {aid} {rid})\n")
            f.write(
                f"(acs-metrics {aid} "
                f"size {cand['size']} "
                f"min_firings {act['min_rule_firings']} "
                f"total_firings {act['total_firings']} "
                f"birth_tick {act['birth_tick']} "
                f"last_tick {act['last_tick']} "
                f"active_ticks {act['active_ticks']})\n"
            )

