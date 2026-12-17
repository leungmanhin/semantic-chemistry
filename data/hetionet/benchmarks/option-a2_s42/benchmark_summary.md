# Pilot Benchmark Report — `option-a2`

- **KB:** `/home/manhin/Dev/semantic-chemistry/data/hetionet/processed/option_a2_3d_pw15_train80_s21_semchem.metta` (1874 train edges, 2 target diseases)
- **Holdout Targets:** **20** (`T1=13`, `T2=6`, `T3=1`)
- **Rules:** `/home/manhin/Dev/semantic-chemistry/data/hetionet/rules/option_a2_3d_pw15_train80_s21_pln_minext3_L2_semchem_rules.metta`

## RQ1 — Extensional vs. Intensional Rules

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer BWD (Extensional) [budget=80] | 330 | 58.518 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD (Intensional) [budget=80] | 162 | 278.324 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD (Extensional) [budget=3000] | 2,553 | 25.644 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD (Intensional) [budget=3000] | 2,450 | 110.575 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| Chamber Softmax (Extensional) | 2,445 | 2.515 | 3/20 (0.150) | 2/13 | 1/6 | 0/1 | 0.0875 | 3 | 0 | 0.482 |
| Chamber Softmax (Intensional) | 2,445 | 5.128 | 1/20 (0.050) | 0/13 | 1/6 | 0/1 | 0.0500 | 1 | 1 | 0.600 |

## RQ2A — Open-Ended Whole-Soup Chemistry vs. PeTTaChainer `forward-chain`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer FWD [units=300] | 300 | 89.340 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD [units=1000] | 819 | 93.926 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD [units=3000] | 2,450 | 110.575 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| Chamber Whole Softmax (tau=0.5) [target=300] | 300 | 2.764 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=300] | 300 | 2.186 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=5) [target=300] | 300 | 2.200 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Whole UNIFORM [target=300] | 300 | 2.153 | 1/20 (0.050) | 1/13 | 0/6 | 0/1 | 0.0500 | 1 | 0 | 0.828 |
| Chamber Whole TOPK [target=300] | 300 | 2.019 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 3 | - |
| Chamber Whole Softmax (tau=0.5) [target=819] | 825 | 2.473 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=819] | 825 | 2.664 | 1/20 (0.050) | 1/13 | 0/6 | 0/1 | 0.0500 | 1 | 0 | 0.828 |
| Chamber Whole Softmax (tau=5) [target=819] | 825 | 3.100 | 1/20 (0.050) | 0/13 | 1/6 | 0/1 | 0.0500 | 1 | 0 | 0.600 |
| Chamber Whole UNIFORM [target=819] | 825 | 2.708 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 1 | - |
| Chamber Whole TOPK [target=819] | 825 | 2.254 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 3 | - |
| Chamber Whole Softmax (tau=0.5) [target=2450] | 2,445 | 2.878 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=2450] | 2,445 | 5.128 | 1/20 (0.050) | 0/13 | 1/6 | 0/1 | 0.0500 | 1 | 1 | 0.600 |
| Chamber Whole Softmax (tau=5) [target=2450] | 2,445 | 4.787 | 1/20 (0.050) | 1/13 | 0/6 | 0/1 | 0.0500 | 1 | 0 | 0.828 |
| Chamber Whole UNIFORM [target=2450] | 2,445 | 4.419 | 1/20 (0.050) | 1/13 | 0/6 | 0/1 | 0.0167 | 1 | 0 | 0.009 |
| Chamber Whole TOPK [target=2450] | 2,445 | 2.525 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 1 | - |

## RQ2B — Query-Focused Per-Disease Chemistry vs. PeTTaChainer `query-many-refs`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer BWD [steps=2] | 20 | 0.650 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=10] | 100 | 3.338 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=30] | 130 | 75.320 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=80] | 162 | 278.324 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | - | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=20] | 20 | 2.450 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=20] | 20 | 2.875 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=20] | 20 | 2.826 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=100] | 90 | 3.237 | 1/20 (0.050) | 0/13 | 1/6 | 0/1 | 0.0250 | 1 | 1 | 0.600 |
| Chamber Disease-Seeded UNIFORM [target=100] | 90 | 3.174 | 1/20 (0.050) | 1/13 | 0/6 | 0/1 | 0.0500 | 1 | 0 | 0.828 |
| Chamber Disease-Seeded TOPK [target=100] | 90 | 3.377 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 1 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=130] | 120 | 3.326 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=130] | 120 | 3.128 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=130] | 120 | 3.404 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 3 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=162] | 150 | 3.209 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=162] | 150 | 3.216 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=162] | 150 | 2.737 | 0/20 (0.000) | 0/13 | 0/6 | 0/1 | 0.0000 | 0 | 2 | - |

## RQ3 — Non-Confounded Causal Role of ACSs (Acyclic & Upstream Ablation Controls)

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline Cyclic Softmax (tau=2) | 2,445 | 5.128 | 1/20 (0.050) | 0/13 | 1/6 | 0/1 | 0.0500 | 1 | 1 | 0.600 |
| Control 1: Acyclic Chamber (--disable-cycles) | 2,438 | 4.620 | 3/20 (0.150) | 3/13 | 0/6 | 0/1 | 0.0917 | 3 | 0 | 0.600 |
| Control 2A: Ablate 2 Upstream Non-Treats ACS Rules | 2,445 | 4.111 | 1/20 (0.050) | 1/13 | 0/6 | 0/1 | 0.0500 | 1 | 0 | 0.828 |
| Control 2B: Ablate 2 Activity-Matched Non-ACS Rules | 2,445 | 4.551 | 2/20 (0.100) | 2/13 | 0/6 | 0/1 | 0.0583 | 2 | 0 | 0.714 |

