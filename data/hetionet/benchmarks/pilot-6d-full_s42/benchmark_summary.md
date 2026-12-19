# Pilot Benchmark Report — `pilot-6d-full`

- **KB:** `/content/semantic-chemistry/data/hetionet/processed/pilot_6d_train80_s42_semchem.metta` (4032 train edges, 6 target diseases)
- **Holdout Targets:** **35** (`T1=24`, `T2=7`, `T3=4`)
- **Rules:** `/content/semantic-chemistry/data/hetionet/rules/pilot_6d_train80_s42_pln_minext3_L2_semchem_rules.metta`

## RQ1 — Extensional vs. Intensional Rules

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer BWD (Extensional) [budget=80] | 596 | 393.791 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD (Intensional) [budget=80] | 698 | 1216.178 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD (Extensional) [budget=3000] | 2,929 | 57.364 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD (Intensional) [budget=3000] | 3,000 | 306.102 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| Chamber Softmax (Extensional) | 3,000 | 6.784 | 4/35 (0.114) | 4/24 | 0/7 | 0/4 | 0.0914 | 4 | 1 | 0.344 |
| Chamber Softmax (Intensional) | 3,000 | 14.467 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0143 | 1 | 0 | 0.002 |

## RQ2A — Open-Ended Whole-Soup Chemistry vs. PeTTaChainer `forward-chain`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer FWD [units=300] | 300 | 92.300 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD [units=1000] | 1,000 | 241.908 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer FWD [units=3000] | 3,000 | 306.102 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| Chamber Whole Softmax (tau=0.5) [target=300] | 300 | 8.384 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=2) [target=300] | 300 | 8.944 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole Softmax (tau=5) [target=300] | 300 | 8.502 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole UNIFORM [target=300] | 300 | 8.747 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Whole TOPK [target=300] | 300 | 8.468 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 7 | - |
| Chamber Whole Softmax (tau=0.5) [target=1000] | 1,005 | 9.662 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 2 | - |
| Chamber Whole Softmax (tau=2) [target=1000] | 1,005 | 10.266 | 1/35 (0.029) | 1/24 | 0/7 | 0/4 | 0.0143 | 1 | 0 | 0.349 |
| Chamber Whole Softmax (tau=5) [target=1000] | 1,005 | 10.684 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0286 | 1 | 3 | 0.002 |
| Chamber Whole UNIFORM [target=1000] | 1,005 | 10.467 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0143 | 1 | 0 | 0.002 |
| Chamber Whole TOPK [target=1000] | 1,005 | 9.557 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 12 | - |
| Chamber Whole Softmax (tau=0.5) [target=3000] | 3,000 | 11.387 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 16 | - |
| Chamber Whole Softmax (tau=2) [target=3000] | 3,000 | 14.467 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0143 | 1 | 0 | 0.002 |
| Chamber Whole Softmax (tau=5) [target=3000] | 3,000 | 14.917 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0095 | 1 | 0 | 0.002 |
| Chamber Whole UNIFORM [target=3000] | 3,000 | 14.897 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0286 | 1 | 0 | 0.002 |
| Chamber Whole TOPK [target=3000] | 3,000 | 11.379 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 15 | - |

## RQ2B — Query-Focused Per-Disease Chemistry vs. PeTTaChainer `query-many-refs`

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PeTTaChainer BWD [steps=2] | 20 | 2.388 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=10] | 126 | 23.472 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=30] | 514 | 231.099 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| PeTTaChainer BWD [steps=80] | 698 | 1216.178 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | - | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=20] | 20 | 15.350 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=20] | 20 | 15.224 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=20] | 20 | 15.921 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 1 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=126] | 90 | 23.417 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=126] | 90 | 24.666 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=126] | 90 | 23.574 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 6 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=514] | 540 | 26.289 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded UNIFORM [target=514] | 540 | 24.275 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=514] | 540 | 23.188 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 14 | - |
| Chamber Disease-Seeded Softmax(tau=2) [target=698] | 720 | 24.926 | 2/35 (0.057) | 2/24 | 0/7 | 0/4 | 0.0357 | 2 | 1 | 0.640 |
| Chamber Disease-Seeded UNIFORM [target=698] | 720 | 24.062 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 0 | - |
| Chamber Disease-Seeded TOPK [target=698] | 720 | 23.246 | 0/35 (0.000) | 0/24 | 0/7 | 0/4 | 0.0000 | 0 | 18 | - |

## RQ3 — Non-Confounded Causal Role of ACSs (Acyclic & Upstream Ablation Controls)

| System / Condition | Work (`row-comp` / `firings`) | Active Inf (s) | Total Recall | Tier 1 | Tier 2 | Tier 3 | Disease MRR | Global Hits@25 | Active ACS | Mean `min_rule_s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline Cyclic Softmax (tau=2) | 3,000 | 14.467 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0143 | 1 | 0 | 0.002 |
| Control 1: Acyclic Chamber (--disable-cycles) | 3,000 | 17.609 | 1/35 (0.029) | 0/24 | 1/7 | 0/4 | 0.0057 | 1 | 1 | 0.002 |

