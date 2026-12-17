# Pilot Benchmark Report — `option-a1`

- **KB:** `/home/manhin/Dev/semantic-chemistry/data/hetionet/processed/option_a1_6d_pw20_train80_s42_semchem.metta` (2891 train edges, 6 target diseases)
- **Holdout Targets:** **35** (`T1=24`, `T2=7`, `T3=4`)
- **Rules:** `/home/manhin/Dev/semantic-chemistry/data/hetionet/rules/option_a1_6d_pw20_train80_s42_pln_minext4_L2_semchem_rules.metta`

## RQ1 — Extensional vs. Intensional Rules

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer BWD (Extensional) [budget=80] | 520 | 96.524 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0143 | 1 | - | - |
| PeTTaChainer BWD (Intensional) [budget=80] | 374 | 295.035 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0143 | 0 | - | - |
| PeTTaChainer FWD (Extensional) [budget=3000] | 2,670 | 31.838 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD (Intensional) [budget=3000] | 2,864 | 178.797 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| Chamber Softmax (Extensional) | 2,865 | 4.616 | 2/35 (0.057) | 1/24 | 1/7 | 0/4 | 0.0429 | 2 | 1 | 0.397 |
| Chamber Softmax (Intensional) | 2,865 | 7.684 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0095 | 1 | 0 | 0.638 |

## RQ2A — Open-Ended Whole-Soup Chemistry vs. PeTTaChainer `forward-chain`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer FWD [units=300] | 300 | 138.412 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD [units=1000] | 1,000 | 160.858 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD [units=3000] | 2,864 | 178.797 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| Chamber Whole Softmax (tau=0.5) [target=300] | 300 | 3.043 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=300] | 300 | 3.004 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0286 | 1 | 0 | 0.332 |
| Chamber Whole Softmax (tau=5) [target=300] | 300 | 3.097 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0143 | 1 | 0 | 0.638 |
| Chamber Whole UNIFORM [target=300] | 300 | 3.048 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole TOPK [target=300] | 300 | 2.856 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 2 | - |
| Chamber Whole Softmax (tau=0.5) [target=1000] | 1,005 | 3.346 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=1000] | 1,005 | 3.693 | 3/35 (0.086) | 3/24 | 0/7 | 0/4 | 0.0438 | 3 | 0 | 0.703 |
| Chamber Whole Softmax (tau=5) [target=1000] | 1,005 | 3.976 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0143 | 1 | 0 | 0.638 |
| Chamber Whole UNIFORM [target=1000] | 1,005 | 4.188 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole TOPK [target=1000] | 1,005 | 4.180 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Whole Softmax (tau=0.5) [target=2864] | 2,865 | 5.402 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=2864] | 2,865 | 7.684 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0095 | 1 | 0 | 0.638 |
| Chamber Whole Softmax (tau=5) [target=2864] | 2,865 | 7.878 | 2/35 (0.057) | 2/24 | 0/7 | 0/4 | 0.0124 | 1 | 0 | 0.369 |
| Chamber Whole UNIFORM [target=2864] | 2,865 | 6.535 | 4/35 (0.114) | 2/24 | 1/7 | 1/4 | 0.0410 | 1 | 0 | 0.190 |
| Chamber Whole TOPK [target=2864] | 2,865 | 4.459 | 2/35 (0.057) | 2/24 | 0/7 | 0/4 | 0.0571 | 2 | 1 | 0.833 |

## RQ2B — Query-Focused Per-Disease Chemistry vs. PeTTaChainer `query-many-refs`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer BWD [steps=2] | 20 | 0.967 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=10] | 100 | 3.625 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=30] | 214 | 55.607 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0286 | 0 | - | - |
| PeTTaChainer BWD [steps=80] | 374 | 295.035 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0143 | 0 | - | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=20] | 20 | 6.933 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Disease-Seeded UNIFORM [target=20] | 20 | 5.000 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=20] | 20 | 4.727 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=100] | 90 | 8.361 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Disease-Seeded UNIFORM [target=100] | 90 | 7.324 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=100] | 90 | 6.445 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 3 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=214] | 180 | 7.059 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0286 | 1 | 1 | 0.833 |
| Chamber Disease-Seeded UNIFORM [target=214] | 180 | 5.916 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=214] | 180 | 6.412 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 4 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=374] | 360 | 8.952 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0286 | 1 | 0 | 0.833 |
| Chamber Disease-Seeded UNIFORM [target=374] | 360 | 9.405 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=374] | 360 | 8.356 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 5 | - |

## RQ3 — Non-Confounded Causal Role of ACSs (Acyclic & Upstream Ablation Controls)

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline Cyclic Softmax (tau=2) | 2,865 | 7.684 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0095 | 1 | 0 | 0.638 |
| Control 1: Acyclic Chamber (--disable-cycles) | 2,849 | 7.206 | 4/35 (0.114) | 2/24 | 2/7 | 0/4 | 0.0473 | 3 | 0 | 0.459 |

