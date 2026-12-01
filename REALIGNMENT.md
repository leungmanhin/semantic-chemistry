# Realignment work list — SC-PDF walk-through

Working list from the joint walk-through (started 2026-08-25) of the build against
`docs/Semantic Chemistry: Algorithmic Chemistry on Semantic Graphs as a Creative
Inference Control Strategy.pdf`, section by section. Maintained progressively:
substantive items accumulate here; trivial fixes (stale comments etc.) are applied
on the spot and recorded under "Fixed on the spot". Nothing is scheduled or ordered
yet — prioritization comes after the walk-through completes.

**Progress:** Abstract + §1 ✓ · §2 ✓ · §3 ✓ · §4 ✓ · §5 ✓ · §6 ✓ · §7 ✓ ·
§8–§11 ✓ — **SC-doc walk-through COMPLETE (2026-08-26).** Next: prioritize
this list into a build order (jointly).

Scope note: the walk-through reads PURE SC (mortality/typed fuel are the MSC doc's
layer). Where the build substitutes an MSC mechanism for a pure-SC one (e.g. typed
fuel in ECAN's energy-economy role), that is a sanctioned substitution by the later
doc and is marked as such, not counted as drift.

## Build items (the doc's critical path)

1. **[Abstract, §1] Corpus-scale molecule atomspace (main work 1).** Parse and
   normalize a lot of text into variable-bearing semantic graphs. Exists only in
   miniature: the HITL parser produced the 5 encoded Exp-1 vignettes; the Aelmere
   corpus (1013 sentences) is authored but unparsed.
   **Exp-2 ingestion decisions (2026-09-07, agreed):** the lore gate run
   showed that every `sk_*` witness is per sentence (identical names across
   sentences are accidents of independent parsing — `sk_group_1` recurs in 87
   lore sentences) and that "the Council" / "the Watch" / "the village" are
   definite witnesses BY PARSER SPEC (a capitalized common noun used as the
   only label is a common noun), never constants. So the adapter that lands
   the `{id, rule, texts, stmts}` records (`ir/to_semgraph.py` reads only the
   Exp-1 format today) must (a) SCOPE every witness to its sentence, (b)
   apply the registry ALIAS table (`night_moth`→`nightmoth`,
   `vesh`→`old_vesh`, `seawater`→`sea_water`), (c) resolve a witness typed
   with a registry SINGLETON kind (council, watch, village, feather bin,
   feather store, central pool, Cove Stair) to its constant — name-derived
   constants (`sunken_cove`, `meren_tallowhand`, the kinds) already corefer
   by construction — and (d) land sealed propositions as NESTED molecules.
   Events are parsed PER ENTRY as a passage (narrative coreference from the
   parser itself). A fixed REGISTRY CONTEXT block passed identically to every
   parse is the parser-side upgrade (handoff; needs a ~110-sentence re-parse),
   not needed now. **Events (2026-09-12):** `(Day n)` in the Aelmere
   records is the day of the corpus calendar (day 0 = the Year-1 autumn
   equinox), not a day of the month; (e) undated past events inside a passage
   inherit the passage's opening `(Year n)` + `(Day n)`; (f) a witness typed
   with a per-year singleton kind and a `(Year n)` term (the autumn equinox of
   Year 1) resolves as a keyed singleton. Passage records are scoped per
   passage, not per sentence. **From the events firing test (2026-09-13):**
   (g) singleton kinds resolve to the REGISTRY constant when one exists
   (tide_pool → `salt_bloom_tide_pools`, village → `aelmere`, sea →
   `cold_sea`), so a law's premise witness and an event's named constant
   meet; (h) a per-member property rule over a group `(Implication (PartOf
   $x g) (Member $x P))` also asserts `(Member g P)` (the eleven unprepared
   lanterns); (i) `GroupOf g K` ⇒ `Member g K` (group-as-member); (j) a
   kind-constant filler in a premise matches a witness typed with that kind;
   (k) `Patient` and `Theme` are one object slot for premise matching; (l)
   the alias table also normalizes CardinalityPhrase strings ("a handful" =
   "handful"). The unifier of the 2026-09-13 firing test is the adapter's
   acceptance test: with (g)–(l) every Cycle A/B/C law with a literal
   instance must fire on at least one episode.
   **From run 3 (2026-09-14, proposed — confirm):** (m) a `(Past X)` ground
   statement asserts X, the tense staying a marker on the unit (past copular
   states — "was large", "was lit", "was warded" — are otherwise invisible to
   a tenseless premise); (n) the mirror of (j): a bare kind constant in a
   fact's role slot (`(Object e salt_bloom)` for a mass noun) counts as an
   anonymous witness of its own kind, so `(Theme $e $s) (Member $s
   salt_bloom)` matches it; (o) a state witness with an experiencer asserts
   the property of the experiencer, `(Member s P) (Experiencer s x)` ⇒
   `(Member x P)` (the parser emits both shapes for one adjective; R11's own
   premise mixes them); (h) generalized: a per-member rule `(Implication
   (PartOf $x g) C)` asserts C with $x := g for the group as a whole, Skolem
   terms over g becoming fresh witnesses of the unit (the eleven unprepared
   lanterns arrive as one state witness per member); alias `winter_gloss` →
   `wintergloss`. `firing_test.py` implements (a)–(o): run 3 fires 55/89
   with them, 49 without the relax family (j, k, n).
   **2026-09-19 (agreed):** the adapter also emits the TASK stream —
   `(qa-task T)` + `(task-graph T G)` per question; an N premise rides as a
   second task graph (supported by `posed-graphs` / `copy-molecules`, never
   yet used); a C item is a `(task-intervention T P)` honoured when the
   task's pool is copied: remove the pattern's instances by root (entity /
   event / fact / rule) and cut the laws whose consequent would regenerate
   it, the answer being the derivation diff of the paired factual run
   (the paper lists rule ablation, edge masking and do-style perturbation
   as causal-influence estimators; using them as a question's semantics is
   our extension). The plain-SC baseline runs under an explicit
   `(mortal-computation off)` atom: one reader plus three one-line wrappers
   on `afford?`, `debit-all`, `expressed?` (absent atom = today's
   behaviour; nothing deleted), with answer-reward denominated in
   achievements when off. Caveat found: `rule-token-cost` undeclared is
   FREE by the schema, so the per-rule economy is already off by omission;
   the explicit switch is the honest form.
   **From the QA gate (2026-09-20, implemented in `firing_test.py` /
   `qa_gate.py`, to confirm):** (e) is now built (an undated past event
   inherits its passage's opening day and year); (p) PLACE ATTACHMENT —
   LocatedIn / PartOf / Possession / Of / On / At to a registry place are
   one slot (the parser writes "the water of the Sunken Cove" as
   possession in a statement and containment in a question); (q) a place
   that HOLDS things attaches them (the corpus's containment idiom: "The
   Watch holds the feather store", "Cauldron Hall holds three copper
   cauldrons"); aliases `turn_away` → `turn`, `bring_down` → `bring`.
   Task-layer conventions (the adapter's task side): (t1) all texts of a
   task share ONE scope, and a question parsed with its premise in CONTEXT
   names the premise's witnesses directly; (t2) a `To` slot on an
   open-verb focus ("What happens to X?") is any participant role, and so
   is any role the parser guessed for the participant of an open verb —
   the parser has no form for it and guesses; (t3) an open `(Time e $t)` is
   any temporal head, and a season on Time also matches Through / During;
   (t4) a sealed Theme in a question matches a sealed fact whose event
   kinds cover the question's; (t5) Member is closed under Inheritance
   (a superkind in a question matches a witness of a subkind); (t6) a
   kind-level relation atom `(Attract mist_light nightmoth)` — the
   parser's generic form — expands to its event frame; (t7) a task's
   premise is run ONE HOP forward: the consequents of the laws it fires
   are instantiated into the task's pool before the question grounds
   (what the chamber does in one epoch), and the answer grounds in the
   derived atoms; (t8) a law-level question grounds against ONE rule's
   atoms plus global typing facts (`ok-law`) — it is answered by the rule,
   not by a fact.
   **CONVERTER LANDED (2026-09-30, step 1 of the adapter package):**
   `experiments/expt2-fiction-world/exp2_adapter.py` reads the three accepted records and writes
   `experiments/expt2-fiction-world/molecules.metta` (one doc `aelmere`, one graph per
   parse unit — 785 graphs; rule clauses carry one graph variable each and a firing's
   products form a graph named by the firing, `(R4_1 e1 … en)` — the sem-doc landing of 2026-09-30;
   11,487 edges: 8,722 parser + i 455, h 655, e 1,179, p 181, n 121, o 105,
   m 58, q 11, each adapter edge tagged `sem-edge-source`) and
   `rules.metta` (90 world laws in context `aelmere`, 196 lore laws in
   `aelmere-lore`, 21 episode generics in `aelmere-events`, per-match lhs/rhs with typed variables for kind
   fillers (j), place attachment (p), rule-scoped Skolem constructors,
   `rule-tv authored`). Decisions taken in the landing: a registry
   singleton is an INSTANCE constant typed by its kind (`the_council`,
   `the_cauldron`; never `(Member council council)`); n MINTS a witness
   for a bare kind in a ground role slot and j types the law's variable —
   no self-membership anywhere; a negated / low-strength And-bundle stays
   one nested edge; per-member rules are consumed by h; lore Implications
   land as rules too (their own context, so a chamber can leave them out);
   rules keep Patient/Theme as one `Object` slot. ACCEPTANCE:
   `exp2_check.py` (same directory) re-fires under EXACT matching (no relaxation) the
   same 64 world laws `firing_test.py` fires with every convention on —
   64/64, none extra, none missing; 208/307 with the lore and event rules. Rule (f)
   is now exercised (`autumn_equinox_y1`). Next: step 2, the task layer
   (`tasks.metta`: skeletons, premise graphs, `task-intervention`), then
   the switch + driver, then the PeTTa-side acceptance (the grounder over
   the loaded space must reproduce the same 64 and the gate's 99).
   **TASK LAYER LANDED (2026-10-01, step 2 of the adapter package):**
   `exp2_tasks.py` -> `tasks.metta` (99 tasks: 30 F, 33 W, 21 N, 15 C; 362
   skeletons; 234 premise edges; 8 intervention patterns, 11 withheld rules,
   3 task rules, 52 addition edges) and `exp2_task_check.py`, a Python
   preview that executes the three landed files the way the chamber does
   (exact matching; admit, fire to a fixpoint, ground). Decisions built
   (the user's go, 2026-10-01): SCOPE BY ADMISSION — the doc `aelmere` =
   world rules + lore (702 graphs, 4,292 edges); the 83 passages are graphs
   outside it, admitted by the tasks citing their Part; a task has its own
   graph (question-type marker from the QA category, N premise); C = pattern
   interventions by root (entity / event / fact) held out at admission and
   after every epoch + `task-ablate` rules (the corpus sentence restated
   word for word, else the positive rules concluding what a stated generic
   or a kind-level relation concludes) + `task-addition` / `task-rule` for
   the intervened twin only; the engine consumer comes with the driver
   (step 3). Materialized on the way: t2 any-role = one skeleton per role
   head (9); t3 open time = one per temporal head (8), season = 4; t6
   frames; a variable a pattern names is the named individual; a law's
   CONSEQUENT takes the fact-side conventions i / o / p (a derived edge was
   shaped unlike a given one: N1); every DENIED statement lands as one
   nested And edge (34 low-strength edges had landed loose — single atoms,
   lifted per-member statements, their tense / date edges — which the crisp
   engine would read as true; the adapter now asserts none).
   WHAT THE PREVIEW SHOWS (the gate's 99/99 is groundability of the parse,
   not an answer rate): the standing knowledge fires 156 of 307 rules 4,125
   times, 17,649 derived edges, settled in 4 epochs; N 21/21 ground in
   derived edges; F focus 17/30 on instances (9 law-level, 4 none); W focus
   15/33 (13 law-level, 5 none) and 0/33 with the `ReasonFor` conjunct (no
   rule derives it); C 14/15 touch the pool, 7 change what is derived.
   Against the gate: 80 agree, 11 differ only by scope (the gate grounded
   in a passage the task does not cite), 8 otherwise. OPEN, for decision:
   (A) LAW-LEVEL questions — 22 F/W pass the gate only by unifying with a
   rule (t8); nothing in the engine answers from a rule, and laws withheld
   or added by C suppositions mostly never fire on world + lore alone;
   options: give generic tasks a typical episode to react on, land laws as
   queryable molecules, or leave them unanswered in v0. (B) `ReasonFor` —
   every W skeleton carries it and nothing derives it; a switchable product
   convention (`r`: a firing explains its product, 89 rules) grounds 2/33,
   with or without a routine night admitted, because the questions' focus
   events are GIVEN and a reason attaches only to a derived twin.
   (C) minting a witness for a bare kind in a law's product (`n`) makes
   derived participants visible to typed patterns, but the cyclic laws then
   never settle — it is off; a per-task step budget is the real bound, and
   the pooled corpus (every passage admitted) did not finish six epochs in
   ten minutes. (D) engine: 109 given edges, 16 rule products and six
   tasks' conjuncts take more than three relation arguments, which the
   fixed-arity patterns never copy or match; F28 pins a truth value nothing
   reads; N4's two alternative readings (`Interpretation`) are not landed.
   (E) authoring: C13's restated event matches no admitted passage; C5's
   added generic ranges over `lantern_row` while the corpus types its rows
   `row`; the `roots` of C3 / C8 / C10 say event / fact where the parse is
   a generic. The gate itself is weaker than it read: its intervention
   check adds the entry's own atoms to the pool first, so most patterns
   matched themselves, and its `ok-law` accepts any rule sharing the
   focus's vocabulary.
   **PARSE CORRECTIONS + ReasonFor DROPPED (2026-10-05, the user's go):**
   `parse_corrections.json` + `parse_corrections.py` — hand corrections
   applied when a record is loaded (every tool here reads records through
   it; the records stay as parsed; an unmatched target fails the load; a
   landed edge from a corrected statement carries `sem-edge-source x`).
   12 entries: F20 Inheritance→Member, F8 Experiencer→Agent (roost), W11
   location onto the burning, W18 LocatedIn for the harvest, N4's two
   readings landed as facts, E5-05's dim burning given its night, and six
   law sentences the parser read as ONE SITUATION restored to generics
   (R23.3, R24.4, R26.1, R27.5, R29.2, R30.3 — they had planted phantom
   individuals: a keeper with a family, an apprentice, a full moon …).
   Two conventions of mine fixed: (e) an undated past event now inherits
   the passage's FORWARD-MOVING 'now' — a date mention sets it unless it
   is earlier, a flashback — not the passage's opening (F30: day 260, not
   259; E5-06's wraith keeps day 120 despite the flashback to day 111); the alias `watch → the_watch` no longer rewrites kind
   slots (no more `Member the_watch the_watch`). W17 given its missing
   `events Part V` cite (qa.json; qa_pairs.md regenerated). `ReasonFor` /
   `PurposeOf` dropped from Exp-2 skeletons by the generator (the parser's
   why-query slot; nothing here derives it); the dormant product convention
   `r` deleted; a why-question's grounding finds the event asked about,
   not its reason — W is NOT counted as answered in v0 (reading the
   derivation id as the reason was retracted: in every case the deriving
   law was the regularity asked about). Convention t3 (an open time
   accepts any temporal relation) KEPT as is (user undecided).
   Results: firing reference 69 laws (the 5 new generics fire on real
   episodes: R26.1 / R26.2 now on E2-06's full moon, not on R26.1's phantom),
   `exp2_check.py` 69/69 exact, 212/313 with lore; preview N 21/21, F 20/30
   (18 given + 2 derived; 8 law-level, 2 none: F3's 240 lanterns live only in
   world_premise.md, F28 negation), W 18/33 (16 + 2; 10 law-level, 5 none),
   C 15/15 touch, 7 non-empty diffs; W 19/33 after the date fix (17 + 2;
   10 law-level, 4 none). Remaining ungrounded = generic
   questions (open decision A) + 9 wording mismatches (F6/F18 'used for',
   W9 'reserves', W13 compound tide, W22/W32 'need', W25/W34 quoted content).
   FOUND, not fixed: 58 group or indefinite witnesses typed `keeper` in world
   + lore (18 'the Keepers' groups, 40 'a Keeper' instances from generic
   sentences) — phantom keepers that 'each Keeper' laws fire on and that
   inflate counts; a candidate for a collective singleton (`the_keepers`) or
   a parser pass over lore generics.
   **NORMALIZERS + QUOTATIONS + THE KEEPERS (2026-10-05, the user's go):**
   `normalizers.metta` — two hand-written rules beside the generated laws:
   N_use (an instrument of an event is used, by its agent, for that event:
   the instrument alternation, F18 now grounds on a derived use event) and
   N_keepers (every `Member x keeper` ⇒ `PartOf x the_keepers`). The overlay
   gained two quotation corrections (W25, W34: the question's quoted content
   takes the passage's own rendering — witnesses typed inside the quotation,
   Patient not Theme inside it) and an `identify` operation: seven mentions
   of the Keepers as a body (R9.3's constant, R21.3, R21.4, R27.5, L2-01.1's
   forty-three, L6-03.5, L7-02.5) become the one constant `the_keepers`
   (COLLECTIVE in the adapter; exempt from convention i, so the body is not
   a keeper). Of the 44 keeper-group witnesses 38 remain — subsets ('a few
   Keepers', 'nine Keepers tend the Hollows') and the episodes' plural
   'Keepers' — and the 40 indefinite 'a Keeper' instances from generic lore
   sentences stand (the R23.3 class). Preview: F 21/30 (18 given + 3
   derived, 7 law-level, 2 none), W 21/33 (19 + 2, 8 law-level, 4 none), N
   21/21, C 15/15 touch; firing reference 69, check 69/69. Of the nine
   'wording mismatches' re-examined: F18 was a frame paraphrase (bridged);
   W9 was never wording — lore L3-04 says 'mire-essence reserves' word for
   word and the miss is the bare kind in the law's product (decision C);
   W25 / W34 were two renderings of one quotation (corrected); F6 asks a
   purpose the corpus gives as a law, W13 is composite, W22 / W32 ('need')
   are conclusions — no bridge is honest for those four.
   **NEGATION LANDING (2026-09-30, agreed):** polarity lives in the truth
   value — no reified `Not` (two homes for one fact that revision could
   never reconcile). A denied event description keeps its confident
   strength 0 on the CONJUNCTION edge (the parts are not individually
   false; the witness is a fiction) while its operands are EXPOSED edges
   referenced by id, carrying conjunction-ELIMINATION values (strength
   lower bound, confidence discounted); the same shape for a negative law's
   product. Exp-1's reference-based decomposition, with values on the
   operands. Interim while the engine is crisp: negated bundles and
   negative-law products stay ONE nested edge; a declared adapter
   convention flips to the exposed form when the value readers (item 10)
   land. Open: the elimination confidence discount (fixed fraction vs
   near-zero) — agree before building; the formula lives ONCE in lib_pln,
   mirrored in the adapter with a round-trip test.
   **From QA run 2 (2026-09-20):** (t9) a property the laws read as a state
   asserts the state witness back ((Member moon full) ⇒ (Member moon:full
   full) (Experiencer moon:full moon); the state kinds are those a law
   premise reads through an Experiencer — full, untended, lit, potent …);
   (t7) extended: the task premise runs forward over the WORLD AND LORE
   rules to a small fixpoint (three hops), a per-member rule in the premise
   lifting to its group first; (t10) a what-next answer must be a DERIVED
   atom — grounding in a pre-existing fact, in the premise itself or in a
   rule is `ok-stale`, not an answer — and the task's own scope is searched
   first so the derived answer is the one found.

2. **[§2.3] Intensional-implication rule mining (main work 2).** Estimate rule
   strengths `s_C(G1,G2)` from the corpus — `Pat_C` footprints mined over match
   neighborhoods, background-corrected association weights (clipped lift), fuzzy-
   subsethood overlap — and confidence `N/(N+k)`; populate `rule-tv` (the schema
   row exists; the genome has zero instances). The formula details (weight choice,
   intersection semantics, thresholds) to be agreed together before building.
   Downstream: wakes the gate's dormant `a·logit(s_R) + b·c_R` terms.
   **2026-09-19 (agreed for the authored laws; the mining walk-through is
   still to come):** a match binds every variable of the pattern; its
   FOOTPRINT is the one-hop set of atoms touching a bound witness, the
   pattern's own atoms excluded, abstracted (bound witnesses → the pattern's
   variables, other witnesses → their kinds), PLUS the co-active event kinds
   of the same unit as ordinary properties (§5's "contextual coactivation";
   the passage is the context in the calibration run). Pat(G) = a weighted
   set whose membership is the CLIPPED LIFT, lift = P(p | matches of G) /
   P(p | all units), weight 0 at lift ≤ 1 and 1 − 1/lift above — the weight
   function SWAPPABLE in code; s = fuzzy subsethood Σ min(μ1, μ2) / (Σ μ1 +
   ε) (the min is our reading of ∩ on weighted sets); c = N/(N+k), N =
   distinct premise groundings, k = 1; an extensional column as a
   diagnostic only (the doc prescribes intensional). Both TVs sit on one
   law as two `rule-tv` axes (§5): the authored value as human seed
   knowledge, the mined one beside it — recovering the frequency dial is
   the calibration result. MINING NEW RULES (the doc scores a given pair
   and gives no candidate-generation procedure; our extension, details to
   be agreed before building): (1) pattern inventory = every event frame
   abstracted from the corpus, identical shapes merged, generalized by
   dropping conjuncts, kept at support ≥ m; (2) candidates = pattern pairs
   co-occurring in a unit with support ≥ m, direction from the cue heads /
   temporal order where present, else both directions scored; (3) the same
   s and c with thresholds, the register as context; (4) evaluation =
   the authored laws as the answer key (paraphrase twins expected to
   merge) and the cycle map's expected ACS on the mined soup. The
   prototype's machinery rules (QA projection, role completion) stay
   hand-seeded, as in §10.2.

3. **[§1] The discovery study proper.** Run the chemistry over a MINED rule soup so
   ACSs can emerge rather than be engineered. The certification machinery already
   built is the recognition side of this study; the soup is what's missing.

4. **[§2.4, §3.11 step 4] Control-wrapper emergence experiment.** Test whether a
   successful-answer-template catalyst (what `ctrl_scaffold.metta` hand-generates)
   can EMERGE from the chemistry: needs a variation source at the control level
   (structural rule evolution / mining) plus the economy as selection. The
   generator becomes the experiment's oracle/control arm — we know what a working
   wrapper looks like and what it buys. If emergence works, REMOVE the explicit
   scaffold generator (user-stated intent, 2026-08-25). Downstream of item 2 and
   of structural evolution (P3).

## Mechanism gaps (smaller / later)

5. **[§2.4, §6.5] ACS macro-atom reification.** A certified ACS as a
   first-class atom that can itself act as molecule/catalyst (the doc's
   compositional-creativity device). §6.5 nuance: the FACT-LEVEL naming
   already exists in our build — the scan mints ids (`A_*`), `acs-member` +
   the per-condition certificate describe the named set, and two consumers
   already reason WITH the name (the gate's `established-acs?`, the
   ctrl-scaffold's `(strat A)`). What's missing: the name as a PARTICIPATING
   atom (molecule / catalyst / module / mutation unit), and §6.5's
   human-readable name + usefulness gloss, which §6.6 projects into the
   research-program output (packer territory).

6. **[§2.6] The economic damping half.** Of the six soft pressures: provenance
   trails ✓ (event log) and ACS ablation penalties ✓ are built; contextual pool
   limits partial (context admission yes, attention bound no); attention rent ✗,
   TV-confidence decay ✗ (needs TVs first), duplicate-rule merging/taxing ✗ (the
   scan's `rule-redundancy` boolean has no consumer). We built "log" and "ablate";
   "tax" and "damp" are absent.

7. **[§3.5] Extend the rule causal record toward the doc's.** Ours vs the doc's
   rows: `rule-do-influence` ✓ but with the answer-reward target only, and fields
   `(window, delta)` vs the doc's `(delta, conf)` — our window is an
   evidence-amount proxy; `rule-redundancy` is a boolean verdict vs the doc's
   scalar ρ; `rule-clarity q` ✗; `rule-causal-module M` ✗; the gate is computed on
   read rather than stored as `rule-causal-gate R C g` (fine until it has more
   consumers). Of the remaining do-influence targets: prediction-error and
   novelty-yield await their machinery; acs-yield was explicitly deprioritized
   (the generative-reading decision). Fold in §5's multi-axis scores: the same
   `(rule-tv R AXIS s c)` predicate carries `causal-support` /
   `paraphrase-support` / `qa-utility` / `novelty-yield` … and the doc's
   instruction is NOT to collapse the views — each consumer (gate,
   scheduling, dividends, ablation) reads its own axis (schema row
   generalized 2026-08-26). Reconcile at build time: `novelty-yield` appears
   both as a rule-tv axis (§5) and a do-influence target (§3.5) — pick one
   home, alias the other; our typed `rule-token-cost` is the MSC upgrade of
   §5's scalar `(rule-cost R cpu-ms-expected)`. Also fold in §3.11's
   intervention MENU: we implement rule-ablation + ACS-ablation; edge-masking,
   do-style graph (world-fact) perturbation (§7.7's `do(destroy oath
   archive)`), and chamber-level intervention are unbuilt — Aelmere's
   counterfactual QA (C1–C15) is the ready-made consumer for the world-fact
   kind. §10.1 additions: ACS-level QUANTITATIVE test records —
   `(acs-causal-test A ablation reward-drop δ c)` including the ACTIVATION
   variant, plus `acs-clarity`/`acs-redundancy` scalars (ours are booleans,
   under the newer ACS-notes vocabulary); and molecule-level, our
   `(sem-edge-tv G E tv)` lacks the doc's edge-tv AXIS slot
   (`(sem-edge-tv G17 E9 causal 0.72 0.48)`). Semantics still to settle before building the
   b-term — the `c_R` evidence is SPLIT: SC §3.5's letters point at the rule-tv
   CONFIDENCE (the tv row carries s and c; clarity has its own letter q), but
   MSC — newer and explicit — glosses eq 24 as "strong (logit(s_R)), clear
   (c_R)" and introduces clarity as a causal-coding quantity right before the
   equation. Current lean: CLARITY (doc precedence + explicitness). Practical
   consequence: clarity is measurable from path-comparison over our causal
   machinery, so b·c_R would NOT wait on rule-tv mining. Confirm together —
   also a clean one-line question for Ben.

8. **[§3.5] Widen the gate's consumers.** The doc lists five — rule sampling
   probability, ECAN wage and rent, mutation prior, ACS dividends, worker
   scheduling priority — we have two (queue priority + admission). The missing
   ones arrive with their machinery (attention economy, evolution, dividends);
   same economics thread as item 6.

9. **[§3.3, §3.4, §3.10] Causal modules + the commutator diagnostic.** Entirely
   absent — and honestly premature today: nothing yet updates rule weights across
   tasks (no TVs, no learning), so cross-context interference cannot occur and
   every pair of contexts commutes trivially. Becomes load-bearing exactly when
   item 2's mining / continual updating lands. `rule-context` + chambers already
   give the Route-A scaffolding a module system would formalize. §10.1
   reifies the whole layer as first-class records — `(causal-module M)` +
   kind/member/support-context, `(context-update U)` + `(update-context …)` +
   `(update-commutator U1 U2 δ)` — the schema target when this is built.

10. **[§4.1] Softness.** Our engine is CRISP end-to-end (exact structural match
    in compiler/grounder); §4.1 makes paraphrase-family softness a substrate,
    not a nuisance ("soft-edged molecules can react softly"). Four layers, by
    invasiveness: (i) consolidation pre-pass — meta-nodes harden families
    before the chemistry; (ii) similarity-as-DATA — paraphrase/similarity
    edges as facts plus bridge rules licensed to hop them (the doc's
    CH_paraphrase_bridge chamber; keeps matching crisp and deterministic) —
    the near-term recommendation; (iii) TV-weighted softness — weak rules
    fire as weighted licenses, products carry discounted TVs, soft paths
    combine by revision (needs item 2); (iv) soft unification proper in the
    engine (similarity oracle + thresholds + TV discounting + canonical
    match enumeration to keep replays paired) — invasive, likely unnecessary
    at Exp-1/Exp-2 scale if (i)–(iii) do their jobs. Crisp is fine at
    authored-corpus scale; softness is needed at real-corpus scale.
    **2026-09-30 — the minimal value readers Exp-2 needs NOW (it has
    negative laws and why-not questions Exp-1 never had), no thresholds
    anywhere: (a) firing computes product TVs by PLN deduction from the
    premise TVs and the rule's strength instead of copying; (b) projection
    out of a conjunction uses conjunction elimination; (c) the grounder
    returns each solution WITH a value combined from the cited edges and
    matches a pinned / open skeleton TV by similarity; (d) the evaluator
    mints in proportion (eq-17 Match graded); (e) a second derivation of
    the same edge REVISES it instead of being refused as a duplicate (also
    the hook for §2.6 confidence decay). Scheduled with the adapter
    package's step 4.**

11. **[§4.5] Reify answers + `(Support …)` facts.** The doc's candidate answer
    carries `(Support A1 LOG123)`; our grounder already returns each solution
    as a cited conjunct list whose derivation ids encode the full provenance
    tree — richer than a log pointer, but never reified as answer/support
    FACTS in the space. Cheap to add when answers become emitted objects;
    consumers: compression reward / explanation packing, provenance queries.
    §10.1 gives the schema: `(candidate-answer Q A)` / `(answer-graph A G)` /
    `(answer-reward A r)` — answers as first-class ids with per-answer
    reward.

12. **[§4.5] Broaden the reward facets.** The doc lists six (task, semantic,
    PLN, causal, compression, novelty) and warns that optimizing any single
    facet degenerates. Ours today: semantic ✓ (sm = skeleton satisfaction; the
    causal facet rides along implicitly, since the skeleton queries a causal
    relation — trivially satisfied in Exp-1, discriminating once question
    types diversify) and tr ≈ the PLN/path facet rendered structurally
    (chain-DERIVED support read off provenance ids, standing in for
    "supported by implication paths" until TVs exist); task-reward is
    gold-free BY DESIGN (an evaluator-judgement variant is possible later);
    PLN-reward proper needs TVs (item 2), compression needs the explanation
    packer, novelty needs novelty machinery. §6.4 addendum: rewards are
    BAND-shaped — "penalizes both empty abstraction and overreach", a narrow
    useful zone, not a max; and several §6.4 criteria have graph-STRUCTURAL
    proxies (falsifiability ≈ the answer graph carries marker facts and
    trial-design constraints — checkable without quantifying "usefulness").

13. **[§2.2, §2.4, §4.4] Contexts as GRAPHS, not tags.** The doc's `C` is a
    context GRAPH (domain/question/discourse frame) that is also a MOLECULE —
    "a context graph can be a molecule when reasoned about and a catalyst
    when used to gate other rules" — while ours are bare symbols
    (`causal-qa`). Faithful form: a context is a sem-graph; `rule-context` /
    `chamber-context` point at graph ids; admission becomes graph
    SUBSUMPTION; rules can then PRODUCE contexts (§4.6's question-type
    detector) and chambers assemble from a question's parsed contexts (§3
    step 1). Migration is gradual — a bare tag is a degenerate one-node
    context graph. Consumer-gated: build alongside question-typed chambers
    (Exp 2).

14. **[§4.5] Multi-chamber tasks.** "The semantic chemistry runs in ONE OR
    MORE contextual chambers until candidate answer graphs appear" — our
    `run-task` drives exactly one chamber per task. Multi-chamber execution
    (several context mixes working one question, each a worker, attention
    contested across them) becomes real at Exp 2.

15. **[§10.2, §4.1] Controlled-language Aelmere re-skin (proposed
    2026-08-26).** Rewrite the corpus SENTENCES (world unchanged: entities,
    cycles, QA, cycle_map all keep their identities) into a controlled
    language defined as the PARSER'S COMPETENCE ENVELOPE — the construction
    families `semantic-parsing-hitl/prompt.txt` handles robustly (core
    role/event patterns, copulars, plain causal connectives), excluding or
    templating the treadmill families (measures, partitives, comparatives,
    clefts, embedded attitudes, time arithmetic). NOT fully canonical:
    controlled core + BOUNDED variation — each relation/cue keeps a small
    enumerated set of surface variants (the corpus already paraphrases each
    world rule 2–4 ways by design; make that variation closed instead of
    literary), recorded in an expected-consolidation map beside cycle_map so
    consolidation mining gets calibration targets exactly as ACS detection
    does. Admission is parse-GATED: every sentence must round-trip through
    the parser cleanly before entering the corpus — the maintenance burden
    inverts from "patch prompt holes forever" to "author inside the
    envelope, reject at the gate"; also unlocks the standing 10k scale-up
    (LLM generation under the style guide + gate). Knowingly DEFERS: full
    fuzziness (item 10) and wild-NL robustness — owned by the parallel
    FUSE-NF project; optional "wild annex" (held-out free paraphrases of
    known sentences) as its future stress-test set. **PILOT DELIVERED
    2026-08-26:** `style_guide.md` (registers, templates, banned list,
    registry, authored-TV dial, 4-check parse-gate protocol),
    `world_rules.md` re-skinned (30 rules, ~105 sentences, cycle notes moved
    to `>` annotations, thresholds/durations → design values), and
    `expected_consolidation_map.md` (18 Tier-1 synonym merges, 5 Tier-2
    argument-structure alternations, 4 Tier-3 negative controls, the episodic
    cue family, the frequency dial). Authored TO the envelope but UNVERIFIED
    until the first real parse-gate run (the user's parser) — expect a
    bounce-and-fix pass; QA-pairs compatibility with the qualitative
    threshold policy still to check. Same-day additions: the corpus dir
    renamed `experiments/fiction-world-v0` → `experiments/expt2-fiction-world`
    (git mv; the one repo reference in ir/schema.md + memory pointers
    updated), and `world_rules.json` created as the MACHINE-FACING parse
    input — a top-level array of `{id, rule, texts}` entries (30 rules, 108
    sentences, verified valid + verbatim-matching the .md) so the parser
    consumes exactly the `texts` arrays and nothing else; the .md stays the
    annotated authoring view, and the JSON is the natural home of
    gate-admitted sentences. JSON twins for lore/events after the pilot.
    **PILOT GATE RUN (user, 2026-08-29 — `world_rules_parses.json`):** 108
    sentences → 60 good / 25 mixed / 23 bad, plus a mechanical FIREABILITY
    census catching 11 dead rules (Skolem-function or unasserted-constant in
    a premise — verified by hand on R10; adopted as gate check #5). Six
    systematic authoring patterns identified (agreed): bare-plural or
    participial/nominalized ANTECEDENTS parse into unmatchable premise
    terms; "the Keepers" (definite-plural agent) mints a private group
    witness per sentence; singular-indefinite generics read as episodes
    (bare plurals required); dangling "that N"; many/few as determiners in
    antecedents (proportion words are the strength dial); When ≠ If
    empirically (If-variants produced the worst failures) → the structural
    pair becomes {When, Whenever} and the consolidation map's "identical by
    construction" claim is RETRACTED. Three judge suggestions declined
    (correlative comparative, partitive "Most of the", or-antecedent) —
    treadmill constructions; drop/split instead. Titles are display-only,
    not parse targets. **v2 PASS DONE (2026-08-29):** style guide v2
    (antecedent-discipline box, {When, Whenever} pair, fireability = gate
    check #5, judge-as-advisor layer, titles excluded); world_rules .md +
    .json v2 (109 sentences — every flagged sentence rewritten per the
    agreed patterns, three judge fixes replaced by drops/splits, all
    If-variants converted, validated: JSON parses, md↔json verbatim sync, no
    If remains); consolidation map v2 ({When,Whenever} + retraction note,
    die↔go-out / approach↔near / scatter↔spread added, 4 new Tier-2
    alternations, retired-content log, watch list — R21's unstable Keepers
    parse, R25's tolerated object-'many', R22 s1's kept bare-plural).
    NEXT: re-run the gate over v2 (expect a much smaller bounce), then
    lore/events re-skin under guide v2. **RUN 2 (user, 2026-09-01, titles
    correctly excluded):** census deaths 11 → 3 (R21 s2, R25 s1/s2 — all in
    watch-listed territory); judge verdicts 66/20/23 good/mixed/bad — BUT
    decomposition against git (v1 = HEAD) shows **15 of 43 complaints are
    FLIPS on kept-verbatim sentences run 1 judged good**, and ~8 more reject
    the judge's own run-1 prescriptions (one loops back to the v1 wording).
    The judge is a NON-CONVERGING oracle (~35% flip noise); the mechanical
    gate converged 73%. Genuine convergent findings — five coherent patterns
    for guide v3: (1) per-OCCASION attachment: When-rules key consequents to
    a participant so repeated occasions collapse — prefer Whenever/Every-time
    for ALL event antecedents (deepens the run-1 When/If finding, same
    direction); (2) unregistered noun-noun compounds invent links (cliff
    base, cove water) — of-phrases or registry-fused; (3) adjectives on
    bare-plural OBJECTS mis-attach (dim lanterns, cold winds) — singular
    indefinite or condition clause; (4) participial/state modifiers on
    mass/plural trigger participants are unstable (ground feathers, stored
    mire-essence) — separate finite clause or registry-fuse; (5)
    stative/position triggers name no happening (rests on, a night is cold).
    Plus one NEW check class: cross-sentence JOINT contradiction (R20's two
    exceptionless laws put every spring tide at both moons — fix: one
    disjunctive GENERIC, allowed since 'or' is only banned in antecedents).
    **CONVERGENCE PROTOCOL (user-blessed): admission = mechanical checks
    only; judge complaints count ONLY if reproduced across ≥2 independent
    judge runs (k-stability applied to the judge itself). v3 MICRO-PASS DONE
    (2026-09-01): 20 sentences changed / 108 total (R20's two contradictory
    laws merged into one disjunctive generic) — the 3 census deaths fixed
    (R21 s2 → Whenever; R25 s1 → the twice-proven "solo count is large"
    T-COND-STATE; R25 s2 → of-phrase trigger), the five stable patterns
    applied ONLY where flagged on rewritten sentences (the 15 kept-verbatim
    flips untouched per protocol), guide v3 = discipline rules 7–11 +
    generic-disjunction allowance + registry compounds-only rule + the
    protocol codified, map v3 = keeps-potency pair RETIRED
    (tested-and-failed alternation) + retired-in-v3 log + rebuilt watch
    list. Validated: JSON ok, md↔json sync, 108 sentences, exactly 20
    changed vs committed v2. **RUN 3 (user, 2026-09-01): census 11→3→1 (the
    1 = R22 s2, whose IDENTICAL text was fireable in run 2 — parse variance
    reaches even the mechanical check, so fireability must hold over k
    parses); judge 70/22/16. Reproducibility split over the 88 unchanged
    sentences: 49 stable-good · 15 REPRODUCED complaints (3 of them
    translator-side no-ops → 12 actionable, ~11% of corpus) · 16 new flips
    down + 8 healed up = 27% verdict churn on identical text (the noise floor
    confirmed, now measured symmetric). v3 rewrites: 13/20 good first look;
    the 4 bads instantiate already-reproduced patterns (occasion-keying ×2,
    bare-plural consequent agent, an all-definite When that flattened).
    Second full judge reversal on record: R20 split→merge→split — kept as
    the disjunctive generic (opacity < joint contradiction; a decided
    representation tradeoff, not rewrite fuel). Newly REPRODUCED pattern:
    capital-K "the Keepers" parses as a proper name (identical diagnosis
    both runs) → "a Keeper"/"Each Keeper". v4 = the ADMISSION pass: the 12
    reproduced fixes + 4 pattern-level first-looks (R29 s2 dropped — its
    slot failed in two wordings) ≈ 16 edits, then world_rules is ADMITTED
    on census-0-over-k-parses regardless of residual judge remarks.** **v4
    DONE (2026-09-01): exactly the 16 closed-list edits applied to the JSON
    (source of truth) and the md regenerated from it (annotations preserved,
    no hyphen-split compounds) — 107 sentences, md↔json sync, 0 If. Guide
    v4 (rule 3 extended to consequents on the reproduced capital-K finding;
    census text = the user's exact exporter semantics incl. sealed-rule
    nuance + k-parse requirement + parser-workaround note on rules 1/8/9),
    map v4 (shield↔shelter added; active↔passive + safe-tending alternations
    RETIRED as tested-and-failed; retired-in-v4 log; Keepers watch entry).
    ADMISSION CRITERION for the next run: census `ok` on all k parses ⇒
    world_rules admitted; judge remarks → advisory backlog; a reproduced
    complaint on an untouched sentence gets ONE targeted fix, nothing else
    reopens. Then: sealed-rule tagging/exemption for the episodic register
    → lore/events re-skin under guide v4.** **RUN 4 (user, 2026-09-03; the
    pipeline now carries an ADJUDICATOR that confirms/denies reviewer
    claims):** census 1 dead — R22 s2 again but for a NEW cause: the
    definite-plural consequent "the lanterns in that cove" mints a lantern
    GROUP and hangs a NESTED implication off it whose premise no fact
    asserts → fix = singular/each consequent (R8 s1's proven "each nightmoth
    that…" shape). Judge 70/21/16 — good count IDENTICAL to run 3 despite 16
    targeted fixes; churn on untouched text 24% (14 flips + 8 healed / 92);
    the v4 rewrites scored 6/15 good first-look, WORSE than v3's 13/20,
    with judge reversals #3 ("quickly" now an episode) and #4 ("whose
    lanterns are drained" now unfireable) — following judge suggestions has
    hit diminishing returns: the judge metric is AT ITS NOISE FLOOR. Of 14
    reproduced complaints, ~8 are translator-side/info-loss no-ops; the real
    reproduced class is capital-K "The Keepers" in the kept habit sentences
    (R4 s3, R10 s4, R20 s2, R29 s1 — now 3 runs). Rule-7 caveat: Whenever
    does NOT reliably cure occasion-keying (R22 s1 kept the complaint under
    Whenever) — demoted to a preference with partial evidence. v5 = FINAL
    micro-pass, 9 edits: R22 s1/s2 (each-consequents), the 4 Keepers
    habits → "Each Keeper", R8 s2 (each-form, adjudicator-confirmed
    group-claim), R30 s1 (concrete event trigger "a wraith drains a lantern
    at the Sunken Cove"), R30 s4 (event form "When a station reports a
    drained lantern, the Council prioritizes that station" — 3 wordings
    failed). After run 5: census clean ⇒ ADMIT, no v6; suggest counting
    only ADJUDICATOR-CONFIRMED complaints as "reproduced" from here on.**
    **v5 APPLIED + INCREMENTAL ADMISSION (2026-09-03, user's request):**
    the 9 edits applied (107 sentences, md regenerated from JSON, synced);
    the 98 untouched sentences are FROZEN as accepted; only the 9 edited
    sentences go back to the parser via `world_rules_pending.json` (same
    schema, 7 rules); `assemble_parses.py` (`--check` dry-run supported)
    merges the returned `world_rules_pending_parses.json` into the accepted
    record by exact sentence match and reports the census. Next: user parses
    the pending file → assemble → census clean ⇒ ADMITTED.** **RUN 5 →
    ADMITTED (2026-09-03): all 9 pending sentences census `ok`; assembled
    record = 107/107 fireable (judge on the 9: 5 good / 2 mixed / 2 bad →
    advisory backlog in the map). `world_rules` is the first ADMITTED Aelmere
    file. Next: sealed-rule tagging/exemption → lore/events re-skin (episodic
    register, guide v5) → the PRIORITIZATION talk.** **SEALED-RULE PLAN
    (elaborated 2026-09-03):** the census flags EVERY Implication's premise
    uniformly, but the episodic register will carry Implications nested
    inside SEALING heads (an attitude's `Theme` — believe/say/think that…;
    `Counterfactual`; `Whether`/`Question`; `Directive`/`Forbid`) that are
    inert BY DESIGN, so their flags would be false positives for admission.
    Preferred = exporter-side TAGGING: while walking a parse for
    Implications, track whether the path passed through a sealing head and
    emit `sealed-rule: <head>` (premise health as an informational suffix)
    instead of `unfireable-rule: …`; admission reads top-level flags only.
    Fallback = gate-side EXEMPTION in `assemble_parses.py`: re-parse the
    S-expressions of a flagged sentence and exempt it iff every flagged
    Implication sits under a sealing head (brittle: duplicates the
    exporter's structural knowledge; hides a mistranslated belief). Corpus
    side: the guide's EPISODIC section enumerates the sanctioned sealing
    constructions (attitude verbs + that-clause; subjunctive "had…, would
    have…" for counterfactuals; note "unless"/"if not" antecedents are
    unsupported) and forbids sealing anywhere else. Revised 2026-09-03 (user): proceed with the re-skin, parse as-is, and
    inspect the sealing representation on the first batch (include a couple
    of sealed sentences early) — decide tagging vs exemption only if it is
    NOT fine. Authoring policy agreed: linguistic coverage is not the goal;
    problematic sentences are simplified/rewritten while preserving the
    measured structure (cycles, instance counts, QA-supporting facts,
    bounded variation) — recorded in the guide.
    Downstream note: the IR adapter must land sealed propositions as NESTED
    molecules, never lift them into rule-lhs/rhs.** **LORE RE-SKIN DELIVERED
    (2026-09-03): `lore.json` (source of truth, 105 paragraph entries, 607
    sentences — simple-sentence splitting grew the count from ~456) +
    `lore.md` regenerated by `regen_lore_md.py` from `lore.json` +
    `lore_notes.json` (design annotations: demoted superlatives, ranges,
    ages, durations, 'only'). QA-critical facts preserved in sanctioned
    forms (counts: 43 Keepers, 3 cauldrons, row lantern counts; relative
    time: 63 / 26 / 112 years ago, six generations ago); four deliberate
    sealed sentences (L2-20 say-that, L5-02 believe-that, L5-07 worry-that +
    believe-that, L10-05 confirms-that) for the sealing check; known
    limitation: QA F21's verbatim saying cannot survive parsing. Assembler
    generalized for a first parse (missing full record → empty). Parse in
    SECTION BATCHES for cost (§V–§VI first, ~70 sentences).** **LORE RUN 1
    (received 2026-09-06, `lore_parsed.json`, all 607): census 607/607 `ok`
    — the mechanical bar met on run 1; judge 353 good / 140 mixed / 114 bad
    (advisory; 72 complaints self-attributed to the translator, several
    contradicting admitted world_rules forms); the four sealed sentences all
    census-ok (`Theme`-nested content is not scanned as a top-level rule —
    no tagging/exemption needed); every QA-critical count/time template
    landed. Two judge-blind defects found MECHANICALLY: 36 indefinite-verbal
    generics parsed as one-off witnesses (the parser's rule: "a/an" is
    generic only in copular/modal predications) — the judge passed 21 of
    them as good — and registry linking: "The Keepers" = a members-less
    named body (23/25, by spec for a capitalized plural label), "The Council
    of Keepers" a separate body from "the Council", `nightmoth`/`night_moth`
    split in BOTH files, per-sentence witnesses for the Council/Watch/village
    (→ item 1's ingestion decisions). One EMPTY parse (deliberate: "eat
    nothing else" has no declarative carrier) passed the census. BATCH 1
    BUILT (2026-09-07, user's go — mechanical classes only, judge-only
    classes deferred): indefinite-verbal generics → bare plural / Each /
    Every; the plural label → "Keepers …" / "Each Keeper …" / "Every Keeper
    … that …"; the station's registry name "Stilllight Station" (+ a
    bridging copular to the Sunken Cove); "The Council" throughout; the
    banned "other" (6) and the empty sentence out; four QA-critical laws
    (thirty solo nights, the wraith-drain harvest law, the low-moth-count
    coupling, the re-staffing law). `lore.json` = 610 sentences;
    `lore_pending.json` = 87 sentences / 50 entries awaiting the incremental
    re-parse; `lint_corpus.py` added (the silent-mis-parse shapes, run
    before every parse; a link-back check was dropped because twenty
    admitted laws refer back with "the N"); `assemble_parses.py` lists EMPTY
    parses and admission requires none. Batch 2 = compounds/container
    of-phrases, coordinated lists (8), no-carrier words, frequency adverbs
    on the Council (5), anonymous "the village" (19, or the singleton
    resolution); batch 3 = judge-only complaints that reproduce. Next: user
    parses `lore_pending.json` → `python3 assemble_parses.py
    lore_pending_parses.json lore_parsed.json lore.json`.**
    **LORE RUN 2 → ADMITTED on the mechanical bar (2026-09-07): the 87
    pending sentences returned census `ok`, none empty; assembled record
    610/610 `ok` (`lore_parsed.json`). Batch 1 verified MECHANICALLY: 57 of
    62 kind-subject rewrites now yield rules (the 5 others are the correct
    modal / collective / episodic forms); the `keepers` named body, the
    `council_of_keepers` body and the bare `stilllight` symbol are gone from
    the record; `stilllight_station` is one Name constant across all 7
    mentions with the bridging `(Member stilllight_station lantern_station)`
    + `(LocatedIn … sunken_cove)`; the thirty-solo-nights law carries
    `(Cardinality $g 30)` in a fireable premise; the wraith-drain and
    low-moth-count laws are fireable rules. Judge on the 87: 57 good / 20
    mixed / 10 bad, vs 37 / 24 / 23 on the 84 originals they replaced; whole
    record now 373 / 137 / 100. Residuals: two content regressions ("Keepers
    cannot count/explain …" — a bare-plural kind inability drops its object;
    fix = definite lowercase "The keepers …"), three "When"-keyed event laws
    (L9-02 ×2, L4-09 — the occasion-keying complaint the judge also raised on
    R26 s1; the When/Whenever pair is designed variation, so no lint), two
    judge self-reversals ("Every sky-cat has broad feathered wings" and "a
    single vessel" were its own run-1 prescriptions), the rest = batch-2
    classes (container/contents of-phrases, "full of" on per-day batches →
    "fill N vessels with mire-essence", "for generations" spans, the
    lantern-keeper compound). NEW AUDIT (census-blind dormancy): a rule whose
    PREMISE holds a definite witness only matches its own sentence's witness
    under per-sentence scoping — world_rules has 10 such laws (the cauldron,
    the tide-pools, the Council, the feather store, the sea, the moon) and
    lore 9 (the coast ×2, the Council, the Watch, the moth-count, …), plus
    the parser's per-member rules over definite plurals (wr 5, lore 97,
    dormant until a member is named). All ten world_rules cases are registry
    SINGLETONS → item 1's singleton resolution is what makes them fire;
    add sea, moon, tide-pools, cauldron(-in-use) to the singleton list, and a
    third ingestion rule: a bare definite plural of a registry KIND ("the
    villagers", "the cliff-spires") denotes the kind → its per-member rule's
    `(PartOf $x sk_g)` premise becomes `(Member $x K)`. Lore's L6-08 s4
    moth-count witness (not a singleton) → rewrite with an indefinite in
    batch 2. `lore_parsed.json.bak` = the run-1 record (user's to delete).**
    **BATCH 2 BUILT (2026-09-07, user's go):** scoped to the protocol-licensed
    classes — the run-2 residuals (reproduced by two runs), the QA-relevant
    singles, and the pattern-level classes with a spec-confirmed cause (mass /
    process nouns as verbal subjects, recurring-occasion phrases → Whenever
    laws + one sentence per season, part-whole and proper-noun-premodifier
    compounds on cycle entities ("the lanterns at the Hollows", "feathers of
    sky-cats", "the base of the cliff"), frequency adverbs on the Council,
    bare-plural specifics, containers of mire-essence, the moth-count
    indefinite antecedent, the iron-bands duplicate) — 82 edits, 1 removal, 4
    split additions; `lore.json` = 613 sentences; `lore_pending.json` = 86
    sentences / 50 entries awaiting re-parse. The ~50 single-instance flavor
    remarks (titles, coordinated lists, membership idioms, comparatives,
    postural verbs, dropped adverbs, possessives in kind claims) are recorded
    with worked rewrites in the map's lore advisory backlog, applied only if
    they reproduce. Guide: the LORE-register silent-shape block added.**
    **LORE RUN 3 (2026-09-07): the 86 batch-2 sentences census `ok`, none
    empty; assembled 613/613. Batch 2 VERIFIED mechanically: all 7
    occasion-keyed laws and all 6 season splits are rules; the fused
    `hollows_lantern` kind is gone (the Hollows lanterns are now lanterns
    LocatedIn hollows); "Ground feathers of sky-cats" carries the
    part-whole link to the species; the moth-count law binds a variable;
    Cardinality 4 + BeforeBy 63 on the four wraiths; `(Again …)` +
    `(Because …)` on the Stilllight's cause. Judge on the 86: 58 / 24 / 4
    vs 12 / 32 / 39 on the 83 originals; whole record 419 / 129 / 65 (bad
    rate 19% → 16% → 11% over the three runs). Residuals = flavor +
    translator-side + judge self-reversals (now five on record, incl. three
    different prescriptions for the Sunken Cove's lantern count) — no batch
    3; a PIGGYBACK list of 8 reproduced/premise-witness items (in the map)
    rides with the next parse round. Premise-witness audit now: 293 rules,
    100 per-member group rules, 12 law-like definite witnesses — moon ×3,
    council, watch, coast ×2 (singletons; coast added to the list), two
    definite plurals of a kind (rule 3), and three corpus items on the
    piggyback list. LORE IS DONE for now; next = `events.md` re-skin.**
    **EVENTS RE-SKIN DELIVERED (2026-09-07):** `events.json` (74 episodes /
    537 sentences, source of truth) + `events.md` regenerated by the
    generalized `regen_md.py` (replaces `regen_lore_md.py`) +
    `events_notes.json` (50 annotations naming the rule instances per
    episode). EPISODIC register rules recorded in the guide: one episode =
    one PASSAGE (parser reuses one symbol within a passage — coreference from
    the parser, not from us); dates "On day N of Year Y" (`(Year n)` +
    `(Day n)`; day 0 = the Year-1 autumn equinox, Year 2 from day 365 —
    QA-consistent for W8/W15/W30/C13); past tense, one happening per
    sentence; laws' vocabulary reused verbatim for instances; cues ONLY
    because/so/as-a-result between two happenings; sealing only for reports
    whose content is the point (the substitute Keeper is named Halden so
    later episodes can refer to him; the junior Keeper "Wynn" renamed Tam
    Harrow to avoid the Council member Wynne Coombe). New registry names:
    East/Middle/West Row, Harbor Row, Harbor Station. `lint_corpus.py` gained
    an `episodic` class (quotes, question marks, then/later/meanwhile,
    "between N and M", "when a/an"); events are clean on every class after
    15 fixes (7 comparatives, 8 capitalized "the Keepers of …" → lowercase
    definite groups). `assemble_parses.py` now keys on (entry id, text)
    because instance sentences legitimately recur across episodes. The lore
    PIGGYBACK batch (8) is applied and waits in `lore_pending.json` for the
    same parse round. FLAG: QA F30 says "spring of Year 2" for Coraline's
    investiture; the corpus calendar puts it on day 260 of Year 1 — fix the
    QA line. Next: user parses `events.json` (per entry as a passage) +
    `lore_pending.json` → assess events run 1 (census + EMPTY first).**
    **LORE RUN 4 — the piggyback batch (2026-09-11): 8/8 census `ok`, none
    empty; assembled 613/613 clean; judge 6 good / 2 mixed / 0 bad; whole
    record 424 / 125 / 64. Every targeted check hit: L1-03's law has NO
    premise witness (fires on any reflection at any harbor lantern); L5-07
    carries `(WithinLast … 26 year)`; L6-05 = one joint keeping + a
    per-lantern productive rule; L6-08 binds `(LocatedIn $x sunken_cove)` in
    the premise; L8-04 and L10-05 fire per occurrence. The two "throughout"
    sentences landed as `(During e <season>)` — recorded either way; the
    judge's "in deep winter" is reversal six (its run-3 prescription was
    "throughout"). LORE COMPLETE. QA F30 fixed to "spring of Year 1, day
    260". Next: events run 1.**
    **EVENTS RUN 1, PARTIAL (2026-09-12, Parts I–III = 23 of 74 passages):
    PASSAGE MODE WORKS. Record shape = `stmts.passage` + `census.passage` per
    entry, `review.texts` per sentence (the assembler now merges both shapes;
    dry run 23/74 passages, 51 pending). Census 23/23 `ok`, none empty. Passage
    coreference is real: one symbol per participant across an episode (the
    crowd, the three sky-cats, "the hunt" bound by the R8 instance, the cold
    wind across five sentences, the harvest party ×9); dates land as `(Time e
    (Year 1)) (Time e (Day 16))`; "the next morning" propagates day 17→18;
    `(Because …)` with both clauses reified; 8 sealed reports; E1-01's row and
    station declarations give constants typed `lantern_row` /
    `lantern_station`. Judge per sentence 99 good / 27 mixed / 24 bad.
    Systematic corpus-side classes (all in the guide's new EPISODIC block):
    negative content inside reports dropped (3); comparatives inside reports
    dropped (3, my slip); "the moth-count at X was N" has no carrier (3+ —
    write a counting event); the opening date reaches only its sentence and
    the pre-equinox episodes have no absolute date (5 episodes); "Day 0 of
    Year 1 fell on" mints names; "for the coming month" read as the issuing
    time; cargo "with"; "through the night"; definites that need a definite
    antecedent instead of a per-member rule ("in each cauldron", bare
    "salt-bloom"); "each step" over an unnamed kind. Decisions: keep `(Day n)`
    as the corpus-day convention (ingestion reads it so; the parser has no
    day-of-year slot) and add two INGESTION rules to item 1 — undated past
    events in a passage inherit the passage's opening date, and the Year-1
    autumn equinox witness resolves as a keyed singleton (kind + `(Year 1)`).
    Next: a class-level authoring pass over ALL 74 episodes BEFORE Parts IV–X
    are parsed, then re-parse only the changed Part I–III episodes as whole
    entries.**
    **EVENTS CLASS PASS APPLIED (2026-09-12, user's go): 111 edits, 1 removal,
    7 split additions across all 74 episodes → 543 sentences. Classes: negated
    content inside reports → positive ("lacked", "remained free of wraiths",
    "always keeps … lit"); comparatives (Pell's and Coraline's chains restated
    in the laws' vocabulary — R14/R3, R2/R6/R10/R15 — so the QA W25 chain
    survives as sealed law instances); every "moth-count at X was N" →
    a counting event; pre-equinox episodes opened with "In the late summer of
    Year 1, … before the autumn equinox"; "took place on day 0"; bare "few"
    → "a handful of"; "for the coming month" dropped, "extra feather ration";
    cargo "and carried"; "from dusk until dawn"; definite antecedents ("in
    the three cauldrons"); "the cold wind was a north wind" (R22 vocabulary);
    E2-01's negative-because split into two plain clauses; "consecutive" →
    explicit dates; "Coraline Ash completed thirty solo nights" added as the
    lore-law instance. Lint's `episodic` class extended (bare comparatives,
    day-part spans, moth-count copulars, negation inside a that-report) and
    scoped to the events corpus; events clean on every class.
    `events_pending.json` = 73 episodes (51 unparsed + 22 changed of Parts
    I–III; E3-01 untouched). Next: user parses the pending file per entry as
    a passage → `python3 assemble_parses.py events_pending_parses.json
    events_parsed.json events.json` → assess.**
    **ROUTINE-NIGHT EPISODES (2026-09-12, user's go — answers the user's
    question "do lore and events contribute to ACS formation if the rules
    already close the cycles?"): structurally the cycles close on the rules
    alone BY DESIGN (calibration regime); an ACS needs the cycle to TURN —
    recurrence (loop turns), metabolic surplus (organisms fed by firings on
    tasks), causal usefulness (do-influence against QA) and §2.3 rule TVs all
    come only from the fact stream; in the discovery regime the rules are the
    answer key and lore+events are the whole input. The instance count
    exposed a real gap: only two episodes carried Cycle A's front half and
    one its back half. Added nine episodes (E1-12, E5-11, E6-03, E7-09,
    E7-10, E8-06, E9-10, E10-12, E10-13; 119 sentences → 83 episodes / 662
    sentences), each closing a full loop turn inside ONE passage so the turn
    shares its witnesses (stored essence lighting the next night), day-after
    steps dated explicitly; three also carry a full Cycle-B turn and two a
    Cycle-C molt→warding turn across a day pair. New `instance_coverage.py`
    (per-step episode counts; complete-turn lists): Cycle A now 7 complete
    turns (5 in one passage), Cycle B 3 complete in one passage, R1/R2 15,
    R5 16. `events_pending.json` = 82 episodes (60 unparsed + 22 changed;
    E3-01 kept).**
    **EVENTS RUN 2 (2026-09-13, all 83 passages): assembled 83/83; census 81
    `ok` + 2 flagged (E7-08, E8-05) — both flags come ONLY from rules nested
    inside sealed reports (a per-member rule under "proposed that", an
    sk-function premise under "wrote that hunting sky-cats molt"), so the
    assembler now exempts a passage whose top-level rules are all fireable
    (`ok (sealed)`) ⇒ EVENTS ADMITTED on the mechanical bar. Judge per
    sentence 402 / 161 / 99; the 22 re-parsed Part I–III episodes moved only
    95/26/24 → 93/36/20 (the class pass fixed real content; the judge's
    residual is translator-side + our date convention). Routine episodes
    79 / 31 / 9. FIRST REAL "DOES THE CORPUS TURN THE CYCLE" TEST — a
    unifier matching every world_rules premise against the pooled ground
    atoms (events + lore + world_rules, witnesses scoped per passage): naive
    per-passage matching fires 23 of 89 laws; the pooled atomspace with the
    group-as-member convention fires 30; kind-filler-matches-typed-witness
    31. The atom-level diagnostic of the silent core laws gives three
    buckets. (1) INSTANCE VOCABULARY GAPS (corpus, batch 3): R2's antecedent
    is "shows mist-light at night" while instances say "produced
    mist-light" (produce↔show is a consolidation target, but the
    calibration run needs the literal antecedent) — likewise R5 s3 "tends a
    lantern", R8 "survives the hunt" (the instance became a rule, not
    facts), R8 s3 "reaches the Hollows", R15 needs the warded lantern typed
    `lit`, R16 s2 `unprepared` (asserted only via a dormant per-member
    rule), R17 s1 "adds salt-bloom … in winter", R17 s3 a "salt-bloomed
    lantern" struck by the wind, R18 a KEEPER harvesting "at the new moon"
    (Coraline was an apprentice), R21 a LANTERN burning wintergloss (the
    instance had Bevin burning it), R25 "solo count is large", R4 needs
    `(Member hesper keeper)` (Hesper is only a warden in lore). (2) PARSER
    VARIANCE (ingestion): Patient vs Theme on the same object slot (R7's
    hunted moths), `night_moth` vs `nightmoth` in R6's own parse,
    `"handful"` vs `"a handful"` in CardinalityPhrase strings, a witness in
    a law premise (R19's tide-pools, R5's cauldron). (3) INGESTION
    CONVENTIONS, now specified in item 1 — the unifier is the adapter's
    acceptance test. Next: batch 3 (routine-episode re-mentions as
    definites + "together" + the law-vocabulary instances + "Hesper is a
    Keeper" in lore) on the user's go.**
    **BATCH 3 APPLIED (2026-09-13, user's go): 72 edits, 9 removals, 34 split
    additions over 24 episodes → 687 sentences; lore +1 ("Hesper is a
    Keeper.", 614). The law-vocabulary instances: "showed mist-light at
    night" (R2) beside every "produced mist-light"; "tended the lantern" (R5
    s3); "Some nightmoths survived the hunt. The surviving nightmoths fled to
    the Hollows. The surviving nightmoths reached the Hollows." (R8 s1/s3);
    "The Stilllight Lantern was lit." before each warding (R15); "added
    salt-bloom … in winter", "was salt-bloomed", "struck the salt-bloomed
    lanterns" (R17); "Mira was a Keeper. Mira harvested salt-bloom at the
    new moon." (R18); "The Stilllight Lantern burned wintergloss alongside
    mire-essence." (R21); "Coraline Ash's solo count was large." (R25).
    Routine-episode shapes: re-mentions as definites ("the keepers of the
    East Row", "The nightmoths", "Many of the nightmoths"), "together" on
    joint acts, "contained salt-bloom", "in sea-water" alone for the boil
    with "Mire-essence formed in a cauldron", Cauldron One/Two/Three as
    names in the water experiment, E8-05's participle removed. Derived
    consequents dropped where the cap of 14 bit (feathers fell; stored).
    `events_pending.json` = 24 episodes; `lore_pending.json` = 1. Next: user
    parses both → assemble → re-run the firing test (target: every Cycle
    A/B/C law with a literal instance fires under rules g–l).**
    **`firing_test.py` SAVED (2026-09-13)** — the unifier is now a repo tool
    (conventions a–l switchable; `--diagnose` for the per-conjunct gap list);
    baseline on the run-2 record with every convention on: 38 of 89 laws
    fire (R19 joins once tide_pool resolves to `salt_bloom_tide_pools`, R6
    s3 once "a handful" normalizes). Re-run after batch 3's parses land.**
    **RUN 3 ASSESSED (2026-09-14): both parses ADMITTED** — events 83/83
    passages census ok (E7-08's sealed-only flag stays, exempted), none
    empty; lore 614/614 ok. Judge on the 24 re-parsed passages 200/43/35
    (advisory; the pattern-level residual is the translator's missing
    per-member distribution over unmarked definite plurals (22), our
    day-of-year convention (6), "the mist-light" as a definite mass
    re-mention (4 — the parser itself varies: E6-03 corefers, E9-10 mints a
    new witness), "about N" (4, against the parser's own ParticleFromNormal
    form)). FIRING TEST: 45/89 as assembled; then three defects fixed in
    `firing_test.py` — the candidate pre-filter narrowed on constant
    arguments literally, defeating rule (j) for every non-Member conjunct
    (R4.1/R4.2/R5.1/R7.2/R7.3); `(Past …)` wrappers hid state atoms (R25.1);
    `winter_gloss` split (R21.1/R21.2); a bare mass noun as object (R18.1 →
    rule n); per-member state witnesses (R16.2 → rules h/o) → 55/89 (49 with
    `--no-relax`). By cycle: A fires entirely except R1.4 (negative) and R3.2
    (the "rest" twin of R3.1); B except R6.2 (the "settle" twin); C = R10 +
    R15.4, with R15.1/R15.2/R15.3/R29 waiting on authoring; D = R13.1/R13.3/
    R14.1–3, while R11/R12 have no literal instance BY STORY DESIGN (no
    lantern at the Sunken Cove is left untended or dies; the day-120
    emergence is stated with a because-link to the dim burning) — a design
    note, not a gap. The 34 silent: 8 authoring gaps; 1 parser variance
    (R16.1: "blew off the sea" with the wind as Object in the instance, as
    Agent in the law); the rest paraphrase twins, negative laws, social laws
    without an instance, and R30.1 (the drained lanterns are NEAR the cove,
    not AT it, by story). **BATCH 4 PROPOSED (user's go pending):** lore +2
    ("Bevin Coombe is a Keeper." in L2-10; "Thirty lanterns stand in the
    Northcove." in L1-10) → what-if 58/89 (+R15.1, R22.1, R22.2) with NO
    events re-parse; events +9 sentences / 1 edit over 9 passages ("in
    summer" on the E7-09/E10-12 hunts; "The feather store was large." E3-05;
    "The feather store was small." E5-10; "The stations of the West Row
    reported the drained lanterns to the Council." E5-08; E9-01 s5 → "The
    lantern was away from the Sunken Cove."; "The Stilllight Lantern was
    warded." in E7-10/E10-13/E5-06; optionally drop E5-06 s10 "The wraith
    approached the Stilllight Lantern.", a counter-instance of R15.3) →
    what-if 65/89 (+R12.3, R15.3, R28.2, R28.3, R29.1, R29.3, R30.4). The
    what-ifs mock the proposed sentences' statements from the parser's
    perspective in a scratch copy of the records and run the tool there —
    the payoff is predicted before a parse is paid for.**
    **BATCH 4 APPLIED (2026-09-14, user's go):** lore — "Bevin Coombe is a
    Keeper." (L2-10 s1) and "Thirty lanterns stand in the Northcove."
    replacing "The Northcove holds thirty lanterns." (L1-10; "stands at/in"
    parses straight to `LocatedIn`, as the Stilllight sentences show) →
    `lore_pending.json` = 2 sentences; events — "in summer" on the
    E7-09/E10-12 hunts, "The feather store was large." (E3-05), "The feather
    store was small." (E5-10), "The stations of the West Row reported six
    drained lanterns to the Council." (E5-08), "The lantern was away from
    the Sunken Cove." (E9-01), "The Stilllight Lantern was warded." with the
    wraith's approach dropped (E5-06; E7-10/E10-13 untouched at the 14
    cap) → `events_pending.json` = 7 passages / 76 sentences; events now 690
    sentences, lore 615. Next: user parses both → assemble → re-run
    `firing_test.py` (predicted 65/89).**
    **RUN 4 ASSESSED (2026-09-14): both ADMITTED** — events 83/83 passages
    census ok, none empty; lore 615/615 ok. Judge on the 7 re-parsed
    passages 47/19/10 (advisory). The batch-4 shapes themselves: "in
    summer", "was large" / "was small", "reported six drained lanterns",
    "was away from" all parsed as intended; "The Stilllight Lantern was
    warded." was rendered as a SECOND ward event, not a `warded` state
    (the judge's objection, reproduced by the firing test). FIRING: 64/89
    (57 with `--no-relax`) — nine of the ten predicted laws fire (R12.3,
    R15.1, R22.1, R22.2, R28.2, R28.3, R29.1, R29.3, R30.4); R15.3 misses
    on the participle. Silent = the 24 by-design laws + R15.3. Queued fix
    for the next parse round (not worth a parse alone): E5-06 drops "was
    warded" and reads "The wraith turned away from the warded Stilllight
    Lantern." — attributive participles land as Member states ("the
    drained lantern" did). New judge pattern across runs 3–4 (3 sentences):
    "recorded / logged X as Y" classifications have no carrier (a
    batch-5 class if ever needed: split into a record plus a sealed
    judgment). The corpus workstream is at its floor for the cycles:
    every Cycle A/B/C law with a literal instance fires.**
    **QA TWIN BUILT (2026-09-19):** `qa.json` = the task stream's source of
    truth (105 questions: 30 F, 35 W, 25 N, 15 C; 133 parse-facing texts —
    90 queries, 31 statements, 12 interventions), lossless with
    `qa_pairs.md` via `regen_md.py qa` (diff empty). Per entry: `texts` +
    `modes` (query / statement / intervention) + `roots` (entity / event /
    fact / rule); F/W = one query; N = premise statement + query (the
    query parsed with the premise atoms as CONTEXT); C = the intervention
    statement(s) only — its "Suppose … not" premise restated POSITIVELY
    (C1 "The cliff-spires rise above the eastern cliff." entity; C2
    "Mist-light attracts nightmoths." event; C3 the full-moon residue law;
    C4 the storm-surge; C6 Coraline's apprentice fact; C7 wintergloss
    repels; C8 ground feathers ward; C9 the thirty-night lore rule removed +
    a ten-night rule added; C10 potency three years removed + six months
    added; C12 the Northcove entity; C13 the day-111 dim burning; C15 the
    forty-three Keepers removed + three apprentices added; C5/C11/C14 are
    ADDITIONS, parsed as statements), the question answered by derivation
    diff, not parsed. `lint_qa.py`: 0 structure, 9 banned, 1 list, 5
    quotes/parentheses, 1 cross-item (N7 "The same lantern"), 3 hedges, 11
    comparatives, 35 off-corpus focus words (F9's "threshold" — the sky-cat
    threshold of twenty left the corpus in the re-skin, so F9/N8/W4's
    answers drifted; C10's potency lifetime is in no corpus file), 2
    unanswerable-by-design (W30, C6). `qa_gate.py` (query-side admission:
    symbols exist, focus grounds / rules-only / not grounded; N premise
    fires a law; C intervention matches and names the laws it cuts) works
    on mocked records (F11 grounds in L2-10; C2 matches E1-06 and cuts
    R2.1/R14.3; C12 removes 1 entity / 54 atoms). `qa_pending.json` is
    written (105 entries) but parsing waits: QA BATCH 1 first, on the
    user's go — N premises in the laws' antecedent vocabulary (the same
    lesson as the events batches), F/W focus words in corpus vocabulary,
    comparatives / quotes / hedges out, drift items re-answered or retired
    (F9, N8, W4's twenty; C10), N7 self-contained.**
    **QA BATCH 1 APPLIED (2026-09-19, user's go):** 19 F and 33 W questions
    rewritten in corpus vocabulary (a law's or an episode's own words:
    "Why did eleven lanterns on the Middle Row go out before dawn on day 16
    of Year 1?", "Why does a Keeper harvest salt-bloom at the new moon?");
    all 21 surviving N items rewritten as premise(s) carrying a law's
    ANTECEDENT literally + a question naming the consequent's focus ("A
    cold wind strikes the Cliff Path at night. A lantern on the Cliff Path
    is unprepared. What happens to the unprepared lantern?"); 4 N items
    RETIRED with reasons kept in the record (N16 missed harvest, N21
    six-month rule absent from lore, N23/N24 magnitude/narrative
    predictions); drift re-targeted (F9/W4 → the crowd, F10 → thirty solo
    nights, F14 → four wraiths sixty-three years ago, F21 → when the phrase
    is repeated, F22 → the graveyard's bones, F28 → stale feathers, F30 →
    the investiture, W35 → boiling threads in sea-water); C10 now removes
    lore's own "Stored mire-essence stays good for years."; 36 answers
    restated in the same vocabulary. `lint_qa.py` is CLEAN (0 in every
    class; C6 stays flagged unanswerable-by-design). `qa_pending.json` =
    101 entries / 130 texts (86 queries, 32 statements, 12 interventions),
    READY TO PARSE: F/W in query mode; N statement(s) then the query with
    the premise atoms as CONTEXT; C statements only. Then
    `python3 assemble_parses.py qa_pending_parses.json qa_parsed.json qa.json`
    and `python3 qa_gate.py`. The QUERY register is in the style guide.**
    **QA RUN 1 ASSESSED (2026-09-20):** census 129/130 ok (C9's thirty-night
    rule: sk-function-in-premise — parser VARIANCE, the same sentence is
    admitted in lore L2-16 and its ten-night twin parsed clean), no EMPTY;
    judge 82/24/24 over 130 texts (F 22/5/3, W 23/7/5, N 24/10/13, C
    13/2/3). `qa_gate.py` v1 crashed on C9 (tuple/str sort) and was
    rewritten: entry-wide scope, two-way unification against the rules
    pool, an index by head/position/value (a 6-minute run), conventions
    (p)–(q) and (t1)–(t8) above → 43 → 84/101 entries ok: 45 questions
    ground in facts, 24 in a law, 22 premises fire a law, 6 add a rule, 4
    are scene-setting, 12 interventions match (C13 after date inheritance;
    C2/C7 after relation expansion; C9 by rule kinds). 17 NOT ok → QA
    BATCH 2 PROPOSED (user's go pending): F2 drop "of Aelmere"; F5 "What
    hunts nightmoths at a lantern-row?"; F20 "How many Keepers are
    active?"; F22 "What lies under the water in the Sunken Cove?"; F29
    "Where does the cold-threshold wind come from?"; W1 "Why do the
    lanterns of Aelmere burn every night?"; W3 "Why does a Keeper store
    the mire-essence that forms in the cauldron?"; W9 "Why does the
    Council redistribute mire-essence reserves?"; W31 "Why does the
    Council meet at the Watch?" (the laws say "whenever the moon is full",
    a condition, not a time); W17 "Why did the thread harvest at the West
    Row fall in Year 1?"; W18 "Why did the thread harvest at the Middle
    Row fall on day 17 of Year 1?"; W19 "Why does a surviving nightmoth
    flee to a dim lantern in the Hollows?"; W23 "Why did the Council
    discuss the sky-cat drought in Year 1?"; W33 "Why does Old Vesh
    remember two bad winters?"; N19 premise "The moon is full." + "What
    does the Council do?"; RETIRE W10 ("rarely" has no query carrier;
    L3-08's rarely-sentence is one STV-0.1 And-bundle) and W24 (the
    late-summer peak is a generalization with no rule or episode). Judge
    patterns (advisory, parser-side): "What happens to X?" has no
    supported form (13 N questions; the gate reads the guessed `To` slot as
    any role and the one-hop derivation grounds them — handoff: emit role
    alternatives); "of PLACE" possession vs containment (our place slot);
    "through winter" vs a time stamp; a question minting its own witness
    ("the present generation", F20); C9's rule variance.**
    **QA BATCH 2 APPLIED (2026-09-20, user's go):** the 15 rewordings above
    and the two retirements (W10, W24) are in `qa.json` (105 entries, 6
    retired, 128 parse-facing texts); `lint_qa.py` clean; `qa_pending.json`
    = the 15 changed entries / 16 texts (F/W queries + N19's new premise
    "The moon is full." with its question). C9's flagged thirty-night rule
    is left as parsed (the intervention matches by rule kinds; a re-parse
    would be variance for variance). Next: user parses the 15 →
    `python3 assemble_parses.py qa_pending_parses.json qa_parsed.json qa.json`
    → `python3 qa_gate.py` (target: every non-retired entry ok).**
    **QA RUN 2 ASSESSED (2026-09-20):** the 16 re-parsed texts census ok,
    none empty, judge 13/2/1 (the "bad" is the judge misreading W18's
    "fall" — the query's falling event is exactly the focus wanted). All 15
    reworded entries pass the gate except W33, whose "two bad winters" the
    parser wrote as a per-member rule inside the question — now read as the
    group's property (convention h) and grounded in lore. The gate's task
    semantics were tightened (t7/t9/t10 above): N19's "The moon is full."
    now fires the full-moon laws through the state witness; derivation
    runs over world + lore rules for three hops (N7 is answered by lore's
    salt-bloomed-lanterns-survive rule, N15 by lore's re-staffing rule);
    and a what-next answer must be derived. Result: F, W and C all pass
    (54 questions ground in facts, 27 in a law, 12 interventions match);
    91/99 on the strict count — 8 N tasks are answered by a rule, the
    premise or an old fact instead of a derived atom, because the QUESTION
    does not reach the derived consequent: QA BATCH 3 PROPOSED (user's go
    pending): N2 "What emerges from the water of the Sunken Cove?" (R12's
    consequent is the cove's water, not the cove); N3 and N22 "What does
    the wintergloss do?" (the derived repel has the wintergloss as agent,
    no nightmoth group); N10 "What does each Keeper do in winter?" (R29
    tends the lanterns, no location); N17 "What happens to the lanterns of
    those stations?" (R1 acts on the lanterns, not at the stations); N11
    premise + "The drained lanterns attract a handful of nightmoths." and
    question "What happens to the thread harvest?" (R14.4 needs the
    handful and the lantern as attractor; the harvest is located at the
    lantern); N25 premise "A Keeper dims a lantern on the Cliff Path. The
    dim lantern attracts a handful of nightmoths." + the same question;
    N12 premise "A lantern on the Middle Row is untended through the
    night." (R11.2's own words; "leaves … untended overnight" hangs the
    night on the leaving). Lesson: a what-next premise must carry the
    law's antecedent AND the question must name the consequent's focus in
    the law's own role — an agent-side question for an agent-side law.**
    **QA BATCH 3 APPLIED (2026-09-20, user's go):** the 8 what-next tasks
    above are reworded in `qa.json` (105 entries, 6 retired, 129 texts);
    lint clean; `qa_pending.json` = 8 entries / 18 texts — each entry's
    premise(s) ride along with the question so the question is parsed
    with its own premise in CONTEXT. Next: user parses → assemble →
    `python3 qa_gate.py` (target: 99/99 on the strict count).**
    **QA RUN 3 ASSESSED (2026-09-21):** 18/18 census ok, none empty; judge
    9/5/4 (advisory: it repeats that "what happens to X" has no parser
    form, and that "alongside mire-essence" records no second burning —
    both known). Gate **98/99 strict**: 61 questions ground in facts, 22
    in a law, 27 premises fire a law, 12 interventions match; N2, N3,
    N10, N11, N12, N22, N25 now ground in DERIVED atoms (N11 and N25 via
    R14.4, N12 via R11.2, N2 via R12.1). N17 was the last miss: its
    premise fires R1.1/R1.2 but the parser wrote the question's lanterns as
    a PATIENT, while the derived events have them as AGENT — the parser
    guesses a role for the participant of an open verb, so (t2) is
    extended: any role the parser guessed for a participant of an
    open-verb question is read as any role. With that N17 grounds in the
    derived R1.1 atoms without a re-parse: **99/99 strict**. The QA
    stream is at its floor: F, W, N and C complete; 6 retired.**

## Settled during the walk-through (no build action)

- **[§2.4] No chainer in the pipeline** (2026-08-25). Forward/backward chaining is
  the doc's contrasted alternative; the chamber IS the inference engine and PLN is
  the truth-value calculus, not a prover. PeTTaChainer remains an optional
  interop/second-compile-target experiment only.
- **[§2.2] Representation check passes.** `ir/schema.md` carries all five doc rows
  (`sem-rule`/`rule-lhs`/`rule-rhs`/`rule-context`/`rule-tv`) — `rule-tv` reserved
  but uninstantiated (item 2). Extras beyond the doc: `rule-priority` (determinism
  tiebreak), `rule-token-cost` (MSC).
- **[§2.4] The control scaffold's concept is pure-SC-legitimate** — "a successful
  answer template becomes a catalyst the next time a similar question arrives"; the
  non-doc part is only that the wrapper is GENERATED rather than emergent.
- **[§2.4/§2.6] Collect-then-fire is not drift** — the epoch queue assembled
  against epoch-start state is a deterministic simulation of the doc's parallel
  firing; the concurrent MM2/worker version is the scale-up path.
- **[§3.5/§3.11] Measurement-vs-actuation resolved.** Causal coding is BOTH a
  separate measuring process (paired replay + scans; §3.11 steps 5–6, episodic)
  AND part of the chemistry (the gate wires the verdicts into firing; §3.5's
  "operating dynamics carry its causal accountability"). Our
  scan-emits-verdict-facts + gate-reads-them build has exactly this shape.
- **[§3.5] Paired replay is faithful.** The doc's A/B protocol — same snapshot,
  seed, budget, and task; rule enabled vs disabled; measure the reward delta — is
  precisely our `work-task-ablate` + snapshot + budget pairing (deterministic
  variant of "same seed").
- **[§3.9] Certificate delta noted, not drift.** SC's causal-ACS tests include an
  ACTIVATION test (positive intervention) and update-localization-to-a-module,
  which our five-condition certificate (per the newer ACS notes, which win
  precedence) does not carry. Recorded as a known delta, revisit with modules.
- **[§4.5] Question graph: skip for now (decision 2026-08-26).** The parser
  emits the answer skeleton + `question-focus` (≈ the doc's TargetEvent) and
  the Answers link; the full question graph (`Question` / `QuestionType` /
  descriptive constraints) has no consumer yet. Add it when
  question-type-conditioned chambers arrive (Exp 2's multi-type QA) or when
  rules premise on question structure (§4.6's "question-type detector").
- **[§4.2] Background PLN inference is molecule ENRICHMENT, not a rule source.**
  FUSE-NF stage 5 injects KB-derived entailments into the GRAPH as nodes/edges;
  rewrite rules come from §5's blended sources. The stage was already deferred
  in the FUSE-NF v0 scope (2026-05-15: no KB available), and the LLM-emits-PLN
  parser absorbs part of it at parse time. No short-term commonsense-KB
  dependency anywhere on the critical path. Refinement (2026-08-26): enrichment
  still reaches rules INDIRECTLY — mining over the enriched corpus lifts the
  injected vocabulary (e.g. `MaybeWet`) into intensional footprints and hence
  into rule RHSs; enrichment shapes the rule source's data, it isn't the
  source.
- **[§2.4 + FUSE-NF] Consolidation lives in BOTH places, by rule maturity
  (resolved 2026-08-26).** FUSE-NF pre-applies consolidation per sentence at
  ingestion; SC also lists paraphrase consolidation as a REACTION, paraphrase
  meta-nodes as MOLECULES, paraphrase-collapse as a rule family, and a whole
  `CH_paraphrase_bridge` chamber. Not a contradiction: per-sentence
  normalization cannot consolidate ACROSS molecules (that needs both in one
  space — chamber work); the mined rule-set lags newly-arriving variants
  (dynamic bridging happens in-chamber); and an in-chamber collapse is
  context-gated, weighted, and PAYS its way, where a pre-applied rewrite is
  context-blind and free. For the crisp confluent core, pre- vs in-chamber
  application reach the same fixpoint (ENF confluence), so the stable core
  gets promoted into the ingestion normalizer while the fuzzy tail stays in
  the chemistry as rules. Our two-layer shape (parser NF pre-applied; genome
  normalizers in-chamber) already matches.
- **[§5] The rule supply is an 8-source BLEND; the hand genome = the "human
  seed knowledge" row.** "No single source is sufficient; in practice a
  deployed system blends them." Division of labor: the sources propose rule
  STRUCTURE (paraphrase pairs, entailment data, QA traces, PLN mining, causal
  data, analogy, FUSE-NF consolidation — meta-nodes become rule ATOMS — and
  human seed, which also supplies "contexts, reward hints, and safety
  constraints"); §2.3-style estimation supplies the WEIGHTS; the chemistry +
  causal coding select. Nearest reachable non-hand sources: QA TRACES —
  "credit transformations that led to rewarded answer graphs" — for which our
  event log + `producer-of` credit machinery already exists (the sleeper
  asset), and FUSE-NF consolidation (the parallel project). Per-role
  viability is explicit: "a rule that is weak as a pure implication but
  strong as a paraphrase bridge may still earn its keep when used by a
  paraphrase-collapse worker" — usefulness is worker-kind-relative, matching
  the regime-relative certification stance we already hold.
- **[§6.5, §4.6, §1] "Recurrent" is DYNAMICAL and timescale-free (resolved
  2026-08-26).** The definition is over the event log: the motif is
  repeatedly re-established by the loop's own coupling — "inferring one part
  of the loop makes other rules applicable, and successful answer traces
  repeatedly reactivate the same motif" (§6.5); §4.6's cycle "feeds back into
  the NEXT question detection"; §1's "keeps reproducing itself because it
  works". Neither "same kind of task" nor "same exact task repeated" is the
  definition — both are observation WINDOWS. MSC operationalized it as
  recurrence ACROSS TASKS for the task-stream setting, which our build
  follows; for one-shot QA a loop turn naturally spans arrivals (§4.6's own
  loop does), so task-counting is faithful there. At Exp 2 (multi-cycle
  tasks) count loop TURNS within and across tasks — a window extension, not
  a semantics change. Endogeneity is supplied by the closure/autocatalytic
  conditions; recurrence is the "repeatedly" quantifier. Follow-up
  (2026-08-26): closure does NOT subsume recurrence — closure is CAPABILITY,
  recurrence is log-ATTESTED actuality. A closed loop can fail to recur by
  never igniting, starving (CL_shallow — the live example: the same structure
  gets different recurrence verdicts under the two clamps), being
  outcompeted (products already present), or being gate-refused; and the
  scaffold's trigger case is the converse (recurrent-but-open). The
  condition and its check STAY; no new counting machinery is needed — the
  task-window count IS the loop-turn count for one-shot QA.
- **[§6.7] The intervention battery maps onto known items.** Its four
  questions: whole-loop ablation → built ✓; single-rule-with-alternative-path
  ("equally useful explanations by another path?") → clarity/redundancy,
  boolean primitive today (item 7); transfer-to-a-related-context ("help or
  interfere?") → the commutator diagnostic in concrete clinical form (item
  9); predictions-under-intervention (vs retrospective coherence) → a
  generative test, absent (adjacent to the deprioritized acs-yield
  generative reading).
- **[§7] The fiction example CONFIRMS Exp-2's corpus design and sharpens
  three filed items.** The creative mechanism is two world-loops + a BRIDGE
  combining them — which Aelmere already embodies (Cycles A/D + the Cycle-C
  bridge target), with §7.7's world-fact `do(…)`s already present as the
  C1–C15 counterfactual QA. §7.2 is the strongest evidence yet for
  contexts-as-graphs (item 13): the context's operational content IS a small
  rule set (the four "memory is …" collapses) acting as a forcing premise —
  a catalyst in the strong, generative sense. §7.6's event graph is the
  reified-output pattern (item 11) carrying `rule-applied` provenance and
  `narrative-function` gloss, with a richer causal edge vocabulary
  (`cause`/`enables`/`affects`/`result`) than our single ReasonFor. §7.7
  generalizes the causal dossier to EVENTS (same record shape on outputs).
  §7.8: novelty DECOMPOSES into computable structure — bridge-nontriviality
  + chain-compactness + in-world do-survival ("the chain is compact and
  intervention-bearing") — so the novelty gap is less mystical than feared.
- **[§8 + §11] The one-slide invariant = this list's summary.** §8's
  six-component architecture (molecules / weighted rules / chambers / ECAN /
  ACS detection / external reward) audits as: molecules ✓ toy-scale · weighted
  rules ✗ (no TVs) · chambers ✓ tags · ECAN → typed fuel (MSC substitution) ·
  ACS detection ✓ (strongest part) · reward ✓ narrow facets. §11's
  complementarity box says each ingredient covers what the others leave open —
  we built ingredients 3+4 (dynamics + accountability); ingredients 1+2
  (weights + stable shapes) are the two absentees. Same two-layer gap named
  since §1.
- **[§9] Generality is bounded by estimation data, not representation.** The
  method needs only variable-bearing subgraphs + ENOUGH DATA to estimate
  intensional links — the second clause is the corpus-scale requirement
  again. Our engine is already domain-clean (no domain logic in `petta/`;
  genome = data), and the non-NL domain list (code graphs, proof graphs …)
  justifies the backend-neutral IR and the FUSE-NF-isolation instinct.
- **[§10.2] Aelmere is EXACTLY §10.2-sized, and the doc's minimal prototype
  MIXES mined + hand-seeded rules.** Inputs "1000–10000 parsed sentences,
  100–500 QA pairs" — the corpus (1013 + 105) was authored to this floor.
  The rule list includes "mined graph implications" ALONGSIDE hand-seeded
  QA-projection/causal/paraphrase rules — mining is inside the minimal rung,
  not beyond it. Chambers "one per question type / domain context" =
  question-typed multi-chamber (items 13/14). The fiction benchmark is
  constrained GENERATION; our QA rendering is MSC's. Goal quote: "verify
  that the chemistry produces non-trivial loops and that those loops earn
  their keep."
- **[§10.2] Calibration vs discovery (user's question, resolved
  2026-08-26).** With designed cycles + a hand-encoded genome, Exp 2 is
  primarily CALIBRATION — validating the instrument on known targets (A
  detected, B correctly refused as an ACS, C the stretch, D counter), which
  is proper and is §10.2's own modest goal. Surprise is not excluded even
  then: loops among the 30 world rules beyond the four blueprints,
  system-BUILT structure (Exp-1's certified ACS was the scaffold's ring, not
  corpus content), bridges beyond Cycle C, and negative surprises (B
  mis-certified). But GENUINE discovery requires the rule population not be
  hand-picked — i.e., mining (item 2) over the parsed corpus. Exp 2 and
  mining are a PIPELINE, not a fork: parse Aelmere (work 1 progress) →
  calibrate the detector on known cycles → mine rules from the same corpus
  (work 2) → the discovery run where unexpected ACSs are live.
- **[§10.3] The evaluation contract: four metric families.** Task /
  chemistry / causal-coding / replay. We are strong on replay (determinism =
  event-log reproducibility maximized; provenance quality built) and on
  chemistry primitives (ACS counts, ablation impact, recurrence); absent:
  transfer, commutator defects, forgetting/drift (module layer), and
  novelty-under-nearest-neighbor. "Reward per CPU millisecond" — our typed
  fuel economy already implements the stronger form (reward per token).
  Closing anchor: "The key scientific question is whether useful, active
  semantic ACSs appear and whether their removal reduces performance or
  creativity. Everything else is in service of that question."
- **[§4.4] Chambers-as-context-conjunctions + chamber-per-worker are faithful.**
  Multiple `chamber-context` facts realize the doc's `medical ∧ causal ∧
  why-question`; "each chamber can be run as a worker with its own hot pool,
  seed, budget, and ordered event log" is our worker model (determinism
  standing in for the seed). Our context tags are FLAT (no
  semantic/discourse/question/style/source kinds yet) — fine at toy scale,
  revisit at Exp 2.

## Fixed on the spot
- 2026-09-30 — the SEM-DOC landing: `sem-graph` = one parse again, `sem-doc`
  + `doc-graph` + `task-doc` = the admitted set (Exp-2: one doc `aelmere`, 785
  unit graphs); rule clauses carry one graph variable each and a firing's
  products form a new graph named by the firing with its kind pin as a product
  (D17). Engine: grounder only (per-conjunct graph variables + pins,
  `posed-graphs` unions the docs). Exp-1 genome + 8 test assertions reshaped;
  `exp2_check.py` 64/64 unchanged. Suite 402 ✅ 0 ❌ — the one failing
  assertion found on the way (`evaluator_test` earners, `(superpose (collapse …))`
  read as a literal list by PeTTa) was pre-existing at HEAD and rewritten to call
  `ground-skeleton` directly.
  Found on the way: the adapter's synthetic edge-id variables `$e{i}` collided
  with the parser's own `$e1`/`$e2` in 6 rules — two of them fired laws (R15.1,
  R19.1) that the engine would have silenced; synthetic variables are now
  uppercase (`$E1`, `$G1`; the parser's are all lowercase) and `exp2_check.py`
  keeps the graph and edge-id positions so it binds them like the engine and
  reports such a collision (verified: the old names now show both laws silent).

- 2026-08-25 `experiments/expt1-causal-qa/rules.metta` — header claimed "PLN TV
  formulas arrive with the chainer"; corrected: TV application at derivation is
  unbuilt, rule TVs come from §2.3 mining.
- 2026-08-25 `petta/grounder.metta` + `petta/README.md` — the grounder was
  described as "a MeTTa-match stand-in for a PLN backward-chainer query";
  corrected: the skeleton match IS SC §4.5's answer projection, not a stand-in
  for a chainer.
- 2026-08-26 `ir/schema.md` §2.2 — the `rule-tv` row generalized to the open
  axis slot `(rule-tv R AXIS s c)` per §5: `intensional-implication` is the
  canonical axis, consumers read per-axis, the views are not collapsed into
  one static weight.
- 2026-08-26 — ACS ids relabeled `A_*` → `ACS_*` (matching §6.5's own
  `ACS_42` style) across the four data files that declare them (acs /
  ctrl-scaffold / tecan-shell tests + the demo); the engine is untouched
  (ids are opaque data to it). Suite 406 ✅ 0 ❌; demo payoff prints verified
  unchanged apart from the names.
