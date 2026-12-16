# Semantic Chemistry Pilot — Design Notes & Experimental Roadmap

Persistent reference capturing our agreed pilot architecture, zero-hidden-filter principles, scaling findings (Options 1 & 2 + MORK/PathMap), implemented Pass-1 modules, and the objective `PeTTaChainer` comparison design.

---

## 1. Datasets Inspected & Pilot Domain Selection

Four open structured KBs were downloaded and inspected under `data/`:

1. **Hetionet v1.0** (`data/hetionet/hetionet-v1.0.json.bz2` — 47,031 nodes / 11 ontologies, 2.25M edges / 24 metaedges):
   - **Chosen for Pilot 1.** Clean entity normalization, all 24 metaedges deterministically verified against official `metaedge_tuples` + `kind_to_abbrev`, and a natural `Compound -treats-> Disease` link-prediction benchmark with objective structural difficulty tiers.
   - *Structural note:* `Pathway` and GO terms connect to `Compound`/`Disease` exclusively through `Gene`, so `Gene` bridges must be retained to keep pathways connected.
2. **CauseNet-Precision** (`data/causenet/causenet-precision.jsonl.bz2` — 197,806 directed `causes` edges, 80,223 concepts):
   - Strong second candidate for multi-domain causal feedback loops; needs a stop-list for generic super-hubs (`problems`, `damage`, `symptoms`, `death`).
3. **ConceptNet 5.7.0 causal slice** (`data/conceptnet/conceptnet-assertions-5.7.0.csv.gz` — 11,817 `w>=2` causal edges):
   - Readable everyday loops, but noisy phrase normalization and mixed polarity.
4. **ATOMIC-2020** (`data/atomic2020/atomic2020_data.zip` — 1.18M rows):
   - Unsuitable without FUSE-NF normalization (only 1.3% head$\cap$tail overlap).

---

## 2. Scaling & Storage Options (Zero Hidden Rule Cutoffs)

**Core Principle:** Never hide silent rule cutoffs (`--min-strength`, `--top-k-per-lhs`, or property truncation) in the rule miner/exporter. Every rule with positive intensional overlap (`s_int > 0`) exists in the exported ruleset so low-strength creative bridges are never silently dropped before chemistry runs.

### Option 1 — Complete Sub-Domain Slice (`pilot-6d`, Current Pilot Baseline)
- Controlled via `--slice pilot-6d` in [build_hetionet_kb.py](semantic-chemistry/scripts/build_hetionet_kb.py):
  - **6 interconnected diseases across 3 physiological systems:** `migraine`, `epilepsy syndrome`, `hypertension`, `asthma`, `rheumatoid arthritis`, `psoriasis`.
  - Includes all treating/palliating `Compounds` (192), `PharmClasses` (69), direct `CompoundBindsGene` $\cap$ `DiseaseAssociatesGene` bridge `Genes` (182), shared `Pathways` ($\ge 5$ bridge genes, 162), shared `Symptoms` ($\ge 2$ diseases, 53), and shared `Anatomies` ($\ge 2$ diseases, 58) $\to$ **722 nodes, 4,067 directed edges (173 `Treats`)**.
- 100% unfiltered rule counts on full `pilot-6d`:
  - `unweighted, min-ext=1`: **524,950 Shape-A + 31 Shape-C** (171 MB `.metta`, mined in 3.2s).
  - `pln, min-ext=1`: **444,976 Shape-A + 31 Shape-C** (145 MB `.metta`, mined in 3.6s).
  - `pln, min-ext=3`: **133,334 Shape-A + 31 Shape-C** (44 MB `.metta`, mined in 1.0s; verified 55s cold load in PeTTa).

### Option 2 — Full `clinical-bridge` + Virtual On-Demand Cold Reservoir
- On full `clinical-bridge` (9,180 nodes, 119,638 directed edges), 100% unfiltered `s_int > 0` Shape-A rules total **~8–10M** (`pln, min-ext=5`, ~3.5 GB `.metta`) and **~100M+** (`unweighted, min-ext=1`, ~34 GB `.metta`).
- Because an active edge `(Rel, u, v)` only triggers Shape-A rules under its two concrete LHS keys `(Rel, src, v)` and `(Rel, dst, u)`, a virtual cold reservoir can keep the **16 MB KB index** in RAM (0.3s load) and compute 100% of `s_int > 0` rules for any requested LHS key on the fly in ~1 ms, caching fetched keys into the hot pool.

### Option 3 — MORK + PathMap Prefix-Indexed `.act` Storage *(Benchmarked)*
- Full study and empirical benchmarks in [mork_research_report.md](semantic-chemistry/docs/mork_research_report.md):
  - **MORK cold load on `pilot-6d`:** `188 ms` (`9.01 MiB` mmap `.act`, 70.8 B/rule) for 133k PLN rules (~292× faster than PeTTa's 55s); `750 ms` (`24.94 MiB` `.act`, 49.8 B/rule) for 525k unweighted rules.
  - **Prefix-indexed `.act` query/firing speed:** 2–9 ms at 7–15 MiB RSS.
  - **Full `clinical-bridge` feasibility:** ~8–10M PLN rules fit in a **0.50–0.77 GB** mmap `.act` (15–50 MiB query RSS); ~100M+ unweighted rules fit on disk in a **5.7–6.7 GB** mmap `.act` via streaming `mork convert --xmx 2` (though not in 13 GiB RAM as a mutable `PathMap`).
  - **Key caveats:** Non-interned MORK truncates symbols $> 63$ bytes (keep long `sem-node-label` strings outside MORK and `interning` OFF); key-first index schemas are mandatory; `Tag::SymbolSize` breaks naive ASCII float `head`/`tail` top-K; PLN STV revision, provenance/cycle damping, softmax sampling, and ACS analytics belong in host Python/PeTTa rather than pure MM2.
- **Storage vs. Runtime Fan-Out:** Neither MORK nor Option 2 eliminates runtime branching fan-out; execution control must remain explicit and visible at runtime (`budget_per_tick`, softmax propensity, or future ECAN attention).

---

## 3. Atom Schema & Implemented Pass-1 Components

### §10.1 Schema & Rule Miner ([mine_hetionet_rules.py](semantic-chemistry/scripts/mine_hetionet_rules.py))
- **Base KB:** Single graph `G_hetionet`, sanitized IDs `N_<Kind>_<id>`, `(sem-node-kind N Kind)`, `(sem-node-label N "name")`, disambiguated relation names, uniform `(sem-edge-tv G E stv 0.9 0.9)`.
- **Rules:** Basic `G1 ==> G2` form (no artificial static context labels in Pass 1).
  - **Shape A:** 1-variable anchored `(sem-edge G ?e Rel ?x Const)` / `(sem-edge G ?e Rel Const ?x)`; OpenCog incoming-set intensional properties; `--min-ext` (default `1`), `--weighting` (`unweighted` default, `pln` attraction$\times$IDF toggleable), `--eps 1e-6`, `--k 10.0`, `c_int = c_ext = N/(N+k)`, `--extensional-tv / --no-extensional-tv`.
  - **Shape C:** Connected, closed 2–3 hop relational paths; ground full joined LHS to concrete `(x, y)` pairs before estimating intensional & extensional TVs.
- **PeTTa/Prolog variable-identity rule:** Always use symbolic `?x`/`?y`/`?z1` names in stored §10.1 `(rule-lhs ...)` / `(rule-rhs ...)` atoms (Prolog freshens `$x` across separate asserted clauses), while emitting `$x`/`$y`/`$z1` in `PeTTaChainer`'s single-clause `(Implication ...)` export.

### Deterministic Single-Soup Reaction Chamber ([semchem/](semantic-chemistry/semchem), [run_chamber.py](semantic-chemistry/scripts/run_chamber.py))
- **Decoupled modules:** `pln.py` (stateless PLN math + Gumbel-Top-K exact softmax sampling without replacement), `space.py` (`SpaceIndex` adapter with LHS-indexed Shape-A lookup + duplicate-free semi-naive $N$-premise Shape-C joins + `--disable-rules` hook), `chamber.py` (synchronous `activate -> match -> score -> select -> apply -> log` loop).
- **Propensity & Selection (`--select-mode {softmax, uniform, topk, all}`):**
  - Combines **SemChem §3.5** linear `Gate_C` available terms (`a_rule * safe_logit(s_R) + b_rule * c_R + a_prem * safe_logit(s_prem) + b_prem * c_prem`) with **Companion §E.5** Softmax at temperature $\tau$ (default $\tau = 2.0$).
- **Cycle-Safe PLN STV Dynamics:**
  - Per-derivation `(rule_id, premise_keys) -> (w+, w-)` replacement makes self-stutter double-counting impossible; cyclic feedback firings (`product in premise_ancestors`) scale evidence by `--cycle-damp` (default `0.25`) so loops contract smoothly to a fixed point.
  - Configurable `--food-feed-per-tick` (`0`, `N`, or `-1`/`all`) and `--revise-food / --no-revise-food` (default ON).
- **Strict Determinism:** Canonical sorting before all RNG draws and evidence sums + logical-only `(tick, seq)` records in `events.jsonl` $\to$ verified byte-for-byte identical SHA-256 across runs.

### Domain-Agnostic Event-Log ACS Detector ([acs.py](semantic-chemistry/semchem/acs.py), [detect_acs.py](semantic-chemistry/scripts/detect_acs.py))
- Reads `events.jsonl` standalone (100% relation/domain-agnostic; optional KB/rules loaded solely for human-readable formatting).
- Post-processes flat events into ground reaction hypergraph $G_{\text{mol}}$ and time-ordered rule-trigger graph $G_{\text{rule}}$ ($t_1 < t_2$).
- Runs monotone Hordijk–Steel **`maxRAF` fixpoint** (reporting both strict raw-food-bootstrapped `maxRAF` and feeder-grounded active `maxRAF`) + **raw Tarjan SCC cores** (with one-way downstream tails separated cleanly), **tick-by-tick `[1..t]` birth/growth/merge tracking**, transparent tier tags (`self-loop-1cycle`, `trivial-2cycle`, `cross-relation-2cycle`, `multi-step-acs`), ground-closure checks, and optional `--max-irrrafs` (default `0` = off).
- **Agreed metric scope:** Within a single run, repeated firing (`min_rule_firings >= activity_threshold`, default `2`) defines **Active** (`is_active_acs`, matching §3.4(3)); **Persistent** (§3.4(4)) is cross-task/cross-run survival (no artificial single-run sliding-window knob); untasked "Generativity" is skipped until a task/validity oracle is active.

---

## 4. Pilot Research Questions & `PeTTaChainer` Comparison Design

### Leak-Free 80/20 `Treats` Holdout Benchmark (`pilot-6d`)
- Hold out **20% of true `Treats` edges** into a hidden evaluation set (`--slice pilot-6d --holdout-frac 0.2 --seed 42`) and **mine all rules strictly on the 80% training KB** (zero data leakage).
- Evaluate **Held-Out Recall (`Hits@K`, total recovered)** and **STV Ranking Quality (`MRR`, `Precision@K`)** across all hidden true `Treats` targets.

### 3-Tier Objective Creativity Stratification (From 80% Training Graph)
Every held-out true `Treats(c, d)` target is objectively classified from the training graph alone:
1. **`tier1_obvious` (Same-Class / Direct Analogical):** $c$ shares `PharmClass` or `CompoundResembles` with a training drug $c'$ that already treats $d$ (or $d$ `DiseaseResembles` a training disease $d'$ treated by $c$). Solvable in 1 high-STV analogical hop.
2. **`tier2_direct_2hop` (Direct Cross-Class Mechanistic):** Not Tier 1, *and* $c$ directly binds/regulates a gene associated with $d$ in the training KB (`Compound*Gene` $\cap$ `Disease*Gene` $\neq \emptyset$). Solvable in 1 high-confidence 2-hop `R_C_5` join.
3. **`tier3_distant_creative` (Multi-Hop / Low-STV Cross-Class):** Neither Tier 1 nor Tier 2 — no same-class/resemblance shortcut *and* no direct 2-hop drug–gene–disease bridge in training; recovery requires chaining $\ge 3$ hops and/or weaker intensional bridges.
- **Path-level STV metric:** For each recovered held-out target, also record the **minimum rule STV used along its derivation** (`min_rule_stv`) to directly test whether ACSs productively combine weaker rules that greedy high-STV search skips.

### Three Pilot Research Questions (3-Way Ladder)
1. **RQ1 — Value of Intensional Rules (`Extensional Chainer` vs. `Intensional Chainer`):**
   - Because the raw base KB has zero `(Implication ...)` rules (where `PeTTaChainer` recovers 0 novel `Treats`), compare `PeTTaChainer` given **extensional-only rules (`s_ext > 0`)** vs. **intensional rules (`s_int > 0`)** under matched evaluation budget.
2. **RQ2 — Chemistry vs. `PeTTaChainer` Under Matched Budget & Resources:**
   - Given the *exact same* 80% training KB + intensional rules:
     - **Open-ended / forward pairing:** Untasked whole-soup chemistry (`--seed-mode all`) vs. `PeTTaChainer` `(forward-chain $units ...)`.
     - **Query-focused pairing:** Disease-seeded chemistry (`--seed-mode disease:<d>`) vs. `PeTTaChainer` multi-root backward `(query-many-refs $steps ...)`.
   - Sweep propensity regimes in the chamber (`softmax` across $\tau$, `uniform`, and greedy `topk`) and compare Tier 1 / Tier 2 / Tier 3 recovery, STV ranking, compile/load overhead, and active inference cost.
3. **RQ3 — Non-Confounded Causal Role of ACSs:**
   - **Never ablate `==> Treats` conclusion rules** (which would trivially collapse all `Treats` predictions). Instead use two clean controls:
     1. **Upstream Feedback Ablation:** Keep all `==> Treats` output rules intact; disable *only* upstream non-`Treats` feedback/bridge rules inside detected ACS cores vs. disabling an equal number of equally-active non-`Treats` rules *outside* ACS cores, testing whether Tier-3 creative targets drop disproportionately more than Tier-1/2 targets.
     2. **Acyclic Chamber Control:** Run the exact same chamber, rules, seed, and softmax propensity while blocking cyclic feedback updates (`is_cyclic_feedback`) from re-entering the frontier or boosting STVs.

### Verified `PeTTaChainer` Parity & Execution Rules
- **Fundamentally different rule selection (no self-fooling):**
  - `PeTTaChainer` is **100% deterministic greedy best-first** (`owner_score * rule_expected_confidence / open_premises` backward; largest Beta KL divergence + `forward_min_evidence = 1.0` floor + 64k$\to$1k heap pruning forward) with **strict transitive self-support cycle cutting**.
  - Semantic Chemistry uses **stochastic Boltzmann/softmax (or uniform) exploration** + **cyclic ACS feedback**.
- **Exact Budget Parity (`row-computes` & active inference seconds, NOT raw `$steps`):**
  - In `PeTTaChainer` backward queries, `$steps` allocates `10 × $steps` row creations, `2 × $steps` evaluations, *plus* `8` free near-root evaluations per item within depth $\le 2$ (empirically ~10–14 `row-computes` per `$step` on `pilot-6d`).
  - Always enable `(set-backward-query-metrics true)` and align chamber `total_firings` (`ticks × budget_per_tick`) against **`PeTTaChainer`'s measured `row-computes`** *and* **active inference wall-clock seconds** (reporting one-time `compileadd` / load time and peak RSS separately).
- **Environment & PLN Parameter Parity:**
  - Run `PeTTaChainer` with `PETTA_PATH=/home/manhin/Dev/PeTTa` (required for SWI-Prolog 11 compatibility) and explicitly set `!(set-evidence-confidence-k 10.0)` (overriding `PeTTaChainer`'s default `k = 800.0` to match our `k = 10.0`).
  - Batch `(compileadd ...)` ingestion in chunks of ~2,000 inside `!(let $_ (collapse (superpose (...))) ())` so PeTTa does not accumulate tens of thousands of compiled rule terms in top-level `ResultsList`.

---

## 5. Two-Stage Execution Roadmap (Local A1 + A2 $\to$ High-RAM Colab)

### `PeTTaChainer` Compilation Findings on Full `pilot_6d_train80_s42` (132,325 PLN Rules)
1. **Upstream UTF-16 Surrogate Crash at Entry `#55,296` (`0xD800`):**
   - In `PeTTaChainer`'s `prolog/runtime_state.pl` (`ev_entry_id` / `ev_intern`, lines 566–590), every stored fact, rule, and query-time `given-ev` / `rule-excluded` evidence entry receives a sequential integer ID `1, 2, ...` packed into SWI-Prolog strings via `string_codes(Order, Ids)`.
   - At entry `#55,296` (`0xD800`, start of UTF-16 surrogates `0xD800..0xDFFF` = `55296..57343`), SWI-Prolog 11 throws `string_codes/2: Type error: 'character_code' expected, found '55296'`.
2. **Compilation RAM Footprint (~142 KB / rule):**
   - Because each `(compileadd ...)` rule compiles 4–6 bidirectional / Bayesian-inversion / antecedent-completion Prolog schemas, compiling `4,032` facts + `51,233` rules took **3m44s** and **7.85 GB RSS** (~19–20 GB RSS extrapolated for all `132,325` PLN rules, exceeding this machine's 13 GiB physical RAM—whereas our Python chamber runs all `132,325` rules in ~8s / ~250 MB and MORK `.act` loads them in 0.19s / <15 MB).

### Stage 1 — Local Matched-Ruleset Head-to-Head Runs (Unpatched `PeTTaChainer`, 13 GiB RAM)
To run 100% unfiltered matched rulesets safely below `PeTTaChainer`'s `55,296`-entry ceiling (with generous ID headroom for query-time `ev_entry` allocations) and under ~5.5 GB RAM locally, we evaluate **both** complementary slices:
1. **Option A1 — All 6 Diseases & All 35 Holdout Targets (`pilot-6d`, `pathways >= 20` bridge genes [12 shared pathways], `pln, min-ext=4`, `seed=42`):**
   - **572 nodes**, **2,891 train directed edges**, **33,638 Shape-A + 31 Shape-C = 33,669 rules** $\to$ **`36,560` total entries** (`18,736` ID headroom below `55,296`, **~5.2 GB RAM**).
   - Preserves **all 6 diseases**, **all 35 held-out `Treats` targets** (`24` Tier 1, `7` Tier 2, **all `4` Tier-3 distant creative targets**), 12 shared multi-disease pathways, and **153 `Treats(?x, migraine)` rules (114 pure-intensional)** (since `migraine` has `|Ext(Treats)| = 4` in `train80_s42`).
2. **Option A2 — 3-Disease Neurological/Cardiovascular Sub-Slice (`pilot-3d`: `migraine`, `epilepsy syndrome`, `hypertension`; `pathways >= 15` bridge genes [17 shared pathways], `pln, min-ext=3`):**
   - *(Note: untrimmed `pilot-3d` with `pathways >= 5` at `min-ext=3` has `56,500` entries, barely exceeding `55,296`; `--min-pathway-genes 15` brings it cleanly into safe headroom while keeping `min-ext=3`.)*
   - **375 nodes**, **1,874 train directed edges**, **27,816 Shape-A + 29 Shape-C = 27,845 rules** $\to$ **`29,719` total entries** (`25,577` ID headroom below `55,296`, **~4.2 GB RAM**), with 20 held-out `Treats` targets.

### Stage 2 — High-RAM (~51 GB) Colab Scaling + UTF-16 Surrogate Fix (+ Future MORK Integration)
After validating the full RQ1–RQ3 pipeline and metrics locally on Option A1 and Option A2:
1. Apply a clean 4-line bijective surrogate-skip fix in `PeTTaChainer`'s `prolog/runtime_state.pl` (`Code is (Id >= 55296 -> Id + 2048 ; Id)` before `string_codes/2`, `Id is (Code > 57343 -> Code - 2048 ; Code)` on unpack), raising `ev_intern`'s limit from `55,295` to `1,112,063` entries.
2. Package a self-contained **Google Colab notebook (~51 GB RAM runtime)** that installs SWI-Prolog + `PeTTa` + patched `PeTTaChainer` + `semantic-chemistry`, runs the full `132,325`-rule `pilot-6d` (`pathways >= 5`, `min-ext=3`) head-to-head benchmark (estimated ~19–20 GB RSS for `PeTTaChainer`), and outputs full RQ1–RQ3 tables—paving the way for larger slices and MORK-backed execution.
