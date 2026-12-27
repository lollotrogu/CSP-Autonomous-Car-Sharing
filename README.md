# Giant-Tour Constraint Programming, Shortest-Path Domain Filtering, and Hybrid CP-LNS for Autonomous Dial-a-Ride Routing

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Preprint DOI](https://img.shields.io/badge/Preprint%20DOI-10.5281%2Fzenodo.25685588-blue.svg)](https://doi.org/10.5281/zenodo.25685588)
[![Software DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25685457.svg)](https://doi.org/10.5281/zenodo.25685457)
[![MiniZinc](https://img.shields.io/badge/MiniZinc-2.11.1-green.svg)](https://www.minizinc.org/)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)

**Authors:** Lorenzo Trogu, Leonardo Antonini, and Giovanni Spezia  
*Department of Mathematical, Physical and Computer Sciences, University of Parma, 43124 Parma, Italy*

**Preprint (10-page IEEE two-column PDF):** [`paper/main.pdf`](paper/main.pdf) (mirrored at [`ProjectRelation.pdf`](ProjectRelation.pdf)) — DOI: [`10.5281/zenodo.25685588`](https://doi.org/10.5281/zenodo.25685588)  
**Code & Benchmark Archive (`v2.0.2`):** DOI: [`10.5281/zenodo.25685458`](https://doi.org/10.5281/zenodo.25685458) (all versions: [`10.5281/zenodo.25685457`](https://doi.org/10.5281/zenodo.25685457))

---

## Overview

This repository provides the declarative MiniZinc models, canonical 100-instance Parma urban benchmark dataset, public Cordeau (2006) benchmark suite and adapter, compact two-index native HiGHS MILP baseline, two-stage exact–metaheuristic hybrid solver (`Hybrid CP-LNS`), 10-seed `ALNS-DARP` metaheuristic, independent constraint verifiers, raw experimental CSVs, and IEEE two-column LaTeX manuscript for the **Hub-and-Spoke Autonomous Dial-a-Ride Problem (HS-ADARP)** and general **many-to-many DARP**.

In the Parma urban scenario, a homogeneous fleet of $K$ four-seat autonomous vehicles operates out of a central hub (Piazza Garibaldi) across 10 real urban Points of Interest (POIs, with road distances measured from Google Maps driving routes) to serve $N$ round-trip commuter requests subject to hard arrival/departure time windows, vehicle seating capacity, and maximum ride-time Quality-of-Service bounds, while enabling **dynamic leg decoupling** across outbound and return trips.

<p align="center">
  <img src="paper/figures/fig1_parma_topology.png" alt="Parma Operational Network Topology" width="680"/>
</p>

### Key Contributions
1. **Declarative Giant-Tour CP Models (`ACS.mzn`, `DARP_cordeau.mzn`) with Exact Shortest-Path Pruning ($\mathcal{M}_0, \mathcal{M}_1, \mathcal{M}_2$):**
   Models $K$ vehicle routes via a single Hamiltonian `circuit(next)` constraint with virtual depot bridges, conditional time/load regeneration, and lexicographic symmetry breaking (`value_precede_chain`). Compile-time Floyd–Warshall shortest-path travel-time bounds make $\mathcal{M}_2$'s multi-hop pickup-detour and dropoff-predecessor max-ride pruning provably exact even under discretized non-metric road matrices—eliminating **76.7%** of raw candidate arcs on Parma (**60.7%** beyond $\mathcal{M}_0$) and **42.3%** beyond $\mathcal{M}_0$ on Cordeau Euclidean DARP.
2. **Unified Tarski Least-Fixpoint Scheduler, 10-Seed `ALNS-DARP`, Native Two-Index MILP, and Verifiers:**
   Proves an exact four-rule monotone Tarski least-fixpoint route scheduler handling simultaneous time windows, maximum ride time, and maximum route duration (`scripts/alns_baseline.py`, `scripts/cordeau_benchmark.py`), paired with a dedicated compact two-index arc-based MILP (Furtado et al., 2017) in native HiGHS (`scripts/native_milp.py`) and independent validators (`scripts/verifier.py`) checking 100% of reported solutions.
3. **Two-Stage Exact–Metaheuristic Hybrid (`Hybrid CP-LNS`, `scripts/hybrid_cp_lns.py`):**
   Couples fast 3 s `ALNS-DARP` initialization with strict-cutoff global CP-SAT dual bounding and iterative exact 3-vehicle CP-SAT subproblem polishing, achieving **100/100 verified coverage** (22 certified global optima + 78 refined tours) in 30 s and statistically outperforming both standalone CP-SAT ($p_{\text{Holm}} = 4.44 \times 10^{-8}$) and its initialization ($p_{\text{Holm}} = 4.87 \times 10^{-8}$).
4. **External Generalizability on Public Cordeau (2006) Benchmarks:**
   Across 12 canonical many-to-many Euclidean instances (`a2-16`..`a4-48`), $\mathcal{M}_2$ raises 60 s CP-SAT (4T) certified global optima from **6/12 ($\mathcal{M}_0$) to 9/12 ($\mathcal{M}_2$)** (0.00% gap on all proven optima; **0.63%** mean gap across all 12; **10/12 exact optima matched** when paired with `ALNS-DARP`, 0.22% mean gap).
5. **Compiler/Search-Tree Telemetry & 130-Scenario Operational Sensitivity:**
   Quantifies the **FD-vs-LCG pruning–heuristic duality** ($\mathcal{M}_2$ slashes CP-SAT internal SAT Boolean variables by **82.5%** and conflict failures by **97.2%**, whereas $\mathcal{M}_1$ maximizes Gecode FD coverage at 87/100) and identifies a sharp seating-capacity plateau at **$C = 4$ seats** alongside time-window slack ($\Delta w$) and service-time ($s_i$) trade-offs.

---

## Summary of Main Results

### 1. Multi-Paradigm Benchmark Across 100 Parma Instances ($N \in [4, 53], K \in [2, 9]$)

| Method (Formulation, Threads, Budget) | OPT | SAT | UNK | Mean Distance (km) | Savings vs. Taxi | Mean Occupancy $\eta$ | Gap on 22 OPT |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| MiniZinc-MIP (HiGHS, $\mathcal{M}_2$, 1T, 30s) | 17 | 6 | 77 | 31.93 | 48.67% | 0.986 | 2.00% |
| Native 2-Index MILP (HiGHS, $\mathcal{M}_2$, 1T, 30s) | 17 | 8 | 75 | 34.36 | 48.55% | 0.983 | 1.57% |
| Chuffed (LCG-CP, $\mathcal{M}_2$, 1T, 30s) | 9 | 16 | 75 | 36.80 | 44.74% | 0.919 | 10.16% |
| Gecode (FD-CP, $\mathcal{M}_1$, 1T, 30s) | 7 | 80 | 13 | 119.58 | 31.40% | 0.739 | 23.30% |
| CP-SAT (Portfolio, $\mathcal{M}_2$, 1T, 30s) | 17 | 46 | 37 | 68.35 | 49.29% | 1.012 | 0.23% |
| CP-SAT (Portfolio, $\mathcal{M}_2$, 4T, 30s) | **22** | 51 | 27 | 76.98 | 49.76% | 1.028 | **0.00%** |
| ALNS-DARP (10-Seed Mean $\pm$ Std, 1T, 5s) | 0 | **100** | **0** | 67.12 $\pm$ 2.61 | 61.15% | 1.335 | 0.65% |
| ALNS-DARP (10-Seed Best, 1T, 5s) | 0 | **100** | **0** | **63.43** | **62.61%** | **1.404** | 0.18% |
| **Hybrid CP-LNS ($\mathcal{M}_2$, 4T, 30s)** | **22** | **78** | **0** | 67.97 | 60.86% | 1.322 | **0.00%** |

### 2. External Validation on 12 Public Cordeau (2006) Benchmarks (`a2-16`..`a4-48`)
* **Arc Reduction ($\mathcal{M}_0 \to \mathcal{M}_2$):** **−42.29%** candidate arcs across all 12 instances.
* **CP-SAT (4T, 60 s):** Certified global optima increase from **6/12 ($\mathcal{M}_0$)** to **9/12 ($\mathcal{M}_2$)** (`a2-16` through `a4-24`), with **0.63%** mean gap across all 12 instances.
* **Combined $\min(\text{CP-SAT }\mathcal{M}_2, \text{ALNS 5-seed})$:** Matches **10/12 exact published global optima** (**0.22%** mean gap).

---

## Repository Structure

```text
.
├── ACS.mzn                       # Giant-Tour MiniZinc model for HS-ADARP (M0 / M1 / M2 pruning & UB cutoff flags)
├── DARP_cordeau.mzn              # General many-to-many DARP Giant-Tour MiniZinc model (service times, L_max, T_max)
├── instances/                    # Canonical 100-instance Parma dataset (inst_001.dzn .. inst_100.dzn, seed=42)
├── instances_cordeau/            # Public Cordeau (2006) a-series benchmark instances (a2-16.txt .. a4-48.txt)
├── results/                      # Complete verified experimental CSVs (Parma, Cordeau, Hybrid, Native MILP, ablations, sensitivity)
├── scripts/
│   ├── generate_benchmarks.py    # Deterministic Parma instance generator (sorted & optional unsorted ablation set)
│   ├── verifier.py               # Independent constraint verifier and analytical taxi/direct-km baselines
│   ├── alns_baseline.py          # Exact Tarski-fixpoint route scheduler + cached Regret-2/Shaw ALNS-DARP
│   ├── hybrid_cp_lns.py          # Two-stage Hybrid CP-LNS solver (ALNS init + strict-cutoff CP-SAT + 3-vehicle CP-LNS)
│   ├── native_milp.py            # Direct compact two-index arc-based MILP baseline (Furtado et al., 2017) in HiGHS
│   ├── cordeau_benchmark.py      # Cordeau parser, route-duration Tarski float scheduler, verifier, ALNS & .dzn adapter
│   ├── run_benchmark.py          # Parallel MiniZinc & ALNS benchmark CLI runner with automatic verification
│   ├── run_experiments_suite.py  # Core multi-solver, 14-config ablation, and inst_057 case-study experiment suite
│   ├── run_journal_upgrades.py   # Extended validation suite (Cordeau, Hybrid, Native MILP, 10-seed, telemetry, sensitivity, 300s)
│   ├── generate_figures.py       # Script regenerating all 7 publication-quality figures (vector PDF & 300-DPI PNG)
│   └── plot_parma_map.py         # Standalone Parma geographic network plotting utility
├── paper/
│   ├── main.tex                  # 10-page IEEE two-column LaTeX manuscript (IEEEtran)
│   ├── references.bib            # Verified BibTeX bibliography (19 references)
│   ├── figures/                  # Vector PDF and 300-DPI PNG figures (fig1 .. fig7)
│   └── main.pdf                  # Compiled 10-page IEEE PDF
├── ProjectRelation.pdf           # Compiled paper mirror in repository root
├── requirements.txt              # Python dependencies (numpy, pandas, matplotlib, scipy)
├── CITATION.cff                  # Citation metadata
└── LICENSE                       # MIT License
```

---

## Reproducibility & Usage

### 1. Prerequisites
* **MiniZinc 2.8+** (tested with **MiniZinc 2.11.1** bundling Gecode 6.6.2, Chuffed 0.14.0, OR-Tools CP-SAT 9.15, and HiGHS 1.16.1)
* **Python 3.10+** with packages from `requirements.txt`:
  ```bash
  pip install -r requirements.txt
  ```

### 2. Solve a Single Instance (MiniZinc, Hybrid CP-LNS, or Native MILP)
```bash
# Default full shortest-path pruned model (M2) with OR-Tools CP-SAT
minizinc --solver cp-sat -i -f -p 4 ACS.mzn instances/inst_015.dzn

# Propagation-safe model (M1) with Gecode
minizinc --solver gecode -i -D "PRUNING_LEVEL_OPT=1;" ACS.mzn instances/inst_057.dzn

# Two-stage Hybrid CP-LNS (30s budget, 4 threads)
python -c "import scripts.hybrid_cp_lns as h; print(h.run_hybrid_instance('instances/inst_057.dzn'))"

# Direct Compact Two-Index Arc-Based MILP in native HiGHS
python -c "import scripts.native_milp as m; print(m.solve_native_milp('instances/inst_015.dzn'))"
```

### 3. Reproduce All Benchmark Suites and Figures
```bash
# Regenerate canonical 100 sorted instances (+ unsorted companion set for ablation)
python scripts/generate_benchmarks.py --out-dir instances --unsorted-dir instances_unsorted

# Run core multi-solver + 14-configuration ablation + case-study suite
python scripts/run_experiments_suite.py

# Run Cordeau validation, Hybrid CP-LNS, Native MILP, 10-seed ALNS, telemetry, sensitivity & 300s runs
python scripts/run_journal_upgrades.py

# Regenerate all 7 vector/raster figures in paper/figures/
python scripts/generate_figures.py
```

### 4. Compile the Paper (LaTeX)
```bash
cd paper
pdflatex main.tex && bibtex main && pdflatex main.tex && pdflatex main.tex
```

---

## Citation

If you use these models, datasets, or algorithms in your research, please cite:

```bibtex
@misc{trogu2026acs,
  author       = {Trogu, Lorenzo and Antonini, Leonardo and Spezia, Giovanni},
  title        = {Giant-Tour Constraint Programming, Shortest-Path Domain Filtering, and Hybrid CP-LNS for Autonomous Dial-a-Ride Routing},
  year         = {2026},
  institution  = {Department of Mathematical, Physical and Computer Sciences, University of Parma},
  doi          = {10.5281/zenodo.25685457},
  url          = {https://github.com/lollotrogu/CSP-Autonomous-Car-Sharing}
}
```

## License

This project is released under the [MIT License](LICENSE).
