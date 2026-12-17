# Pilot Benchmark Report — `pilot-6d-full`

- **KB:** `/home/manhin/Dev/semantic-chemistry/data/hetionet/processed/pilot_6d_train80_s42_semchem.metta` (4032 train edges, 6 target diseases)
- **Holdout Targets:** **35** (`T1=24`, `T2=7`, `T3=4`)
- **Rules:** `/home/manhin/Dev/semantic-chemistry/data/hetionet/rules/pilot_6d_train80_s42_pln_minext3_L2_semchem_rules.metta`

## RQ1 — Extensional vs. Intensional Rules

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chamber Softmax (Extensional) | 3,000 | 4.222 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0143 | 1 | 0 | 0.667 |
| Chamber Softmax (Intensional) | 3,000 | 8.931 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |

## RQ2A — Open-Ended Whole-Soup Chemistry vs. PeTTaChainer `forward-chain`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chamber Whole Softmax (tau=0.5) [target=300] | 300 | 5.361 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Whole Softmax (tau=2) [target=300] | 300 | 5.282 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=5) [target=300] | 300 | 5.064 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole UNIFORM [target=300] | 300 | 4.993 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole TOPK [target=300] | 300 | 4.786 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 7 | - |
| Chamber Whole Softmax (tau=0.5) [target=1000] | 1,005 | 5.379 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 7 | - |
| Chamber Whole Softmax (tau=2) [target=1000] | 1,005 | 5.911 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Whole Softmax (tau=5) [target=1000] | 1,005 | 5.993 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Whole UNIFORM [target=1000] | 1,005 | 5.807 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Whole TOPK [target=1000] | 1,005 | 5.191 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 12 | - |
| Chamber Whole Softmax (tau=0.5) [target=3000] | 3,000 | 6.343 | 2/35 (0.057) | 2/24 | 0/7 | 0/4 | 0.0429 | 2 | 12 | 0.833 |
| Chamber Whole Softmax (tau=2) [target=3000] | 3,000 | 8.931 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=5) [target=3000] | 3,000 | 8.526 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole UNIFORM [target=3000] | 3,000 | 8.449 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole TOPK [target=3000] | 3,000 | 6.066 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 15 | - |

## RQ2B — Query-Focused Per-Disease Chemistry vs. PeTTaChainer `query-many-refs`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Chamber Disease-Seeded Softmax(tau=2) [target=300] | 270 | 12.894 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=300] | 270 | 12.485 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=300] | 270 | 12.448 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 8 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=1000] | 990 | 13.771 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 2 | - |
| Chamber Disease-Seeded UNIFORM [target=1000] | 990 | 13.714 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0048 | 1 | 0 | 0.007 |
| Chamber Disease-Seeded TOPK [target=1000] | 990 | 12.979 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 26 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=3000] | 2,970 | 16.314 | 3/35 (0.086) | 2/24 | 1/7 | 0/4 | 0.0358 | 3 | 3 | 0.265 |
| Chamber Disease-Seeded UNIFORM [target=3000] | 2,970 | 16.064 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=3000] | 2,970 | 13.977 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 54 | - |

## RQ3 — Non-Confounded Causal Role of ACSs (Acyclic & Upstream Ablation Controls)

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline Cyclic Softmax (tau=2) | 3,000 | 8.931 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Control 1: Acyclic Chamber (--disable-cycles) | 3,000 | 9.462 | 3/35 (0.086) | 1/24 | 2/7 | 0/4 | 0.0643 | 3 | 0 | 0.480 |

