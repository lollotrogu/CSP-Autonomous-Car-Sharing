# Giant-Tour Constraint Programming and Shortest-Path Domain Filtering for Hub-and-Spoke Autonomous Car Sharing

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![MiniZinc](https://img.shields.io/badge/MiniZinc-2.11.1-green.svg)](https://www.minizinc.org/)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)

**Authors:** Lorenzo Trogu, Leonardo Antonini, and Giovanni Spezia  
*Department of Mathematical, Physical and Computer Sciences, University of Parma, Italy*

**Paper (IEEE two-column PDF):** [`paper/main.pdf`](paper/main.pdf) (also mirrored at [`ProjectRelation.pdf`](ProjectRelation.pdf))

---

## Overview

This repository provides the complete MiniZinc model, canonical 100-instance Parma benchmark dataset, independent solution verifier, metaheuristic baseline (`ALNS-DARP`), experimental logs, and LaTeX manuscript for the **Hub-and-Spoke Autonomous Dial-a-Ride Problem (HS-ADARP)**.

A homogeneous fleet of $K$ four-seat autonomous vehicles operates out of a central hub (Piazza Garibaldi, Parma) to serve $N$ round-trip commuter requests across 10 real urban Points of Interest (POIs) subject to hard arrival/departure time windows, vehicle capacity, and maximum ride-time Quality-of-Service bounds, while enabling **dynamic leg decoupling** between outbound and return trips.

<p align="center">
  <img src="paper/figures/fig1_parma_topology.png" alt="Parma Operational Network Topology" width="680"/>
</p>

### Key Contributions
1. **Declarative Giant-Tour CP Model (`ACS.mzn`) with Tiered Shortest-Path Pruning ($\mathcal{M}_0, \mathcal{M}_1, \mathcal{M}_2$):**
   Uses a single Hamiltonian `circuit(next)` constraint with virtual depot bridges, conditional time/load regeneration, lexicographic symmetry breaking (`value_precede_chain`), and compile-time Floyd–Warshall shortest-path travel-time lower bounds. Tier $\mathcal{M}_2$ provably eliminates **76.7%** of candidate arcs on average (**60.7%** fewer active arcs than $\mathcal{M}_0$) while remaining exact even under discretized non-metric urban matrices.
2. **Exact Tarski Least-Fixpoint Scheduler, `ALNS-DARP`, and Independent Verifier:**
   Includes a self-contained Regret-2 Parallel Insertion + Shaw/Random-Destroy LNS metaheuristic (`scripts/alns_baseline.py`) powered by an exact monotone fixpoint fixed-route scheduler, alongside an independent constraint verifier (`scripts/verifier.py`) checking 100% of reported solutions across all solvers.
3. **Multi-Paradigm Evaluation & FD-vs-LCG Pruning–Heuristic Duality:**
   Benchmarks **Gecode 6.6.2**, **Chuffed 0.14.0**, **Google OR-Tools CP-SAT 9.15 (1T & 4T)**, **HiGHS 1.16.1 MILP**, and **ALNS-DARP** across all 100 instances ($N \in [4, 53], K \in [2, 9]$), plus a 14-configuration controlled ablation study demonstrating why $\mathcal{M}_2$ strongly accelerates clause-learning/portfolio CP-SAT (+100% proven optima, −17.4% mileage) while $\mathcal{M}_1$ maximizes feasibility coverage on classical FD backtracking (Gecode).

---

## Summary of Main Results (100 Parma Instances)

| Method (Model, Threads, Limit) | OPT | SAT | UNK | Mean Distance (km) | Savings vs. Taxi | Mean Occupancy $\eta$ | Gap on 22 OPT |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| HiGHS-MIP ($\mathcal{M}_2$, 1T, 30s) | 17 | 6 | 77 | 31.93 | 48.67% | 0.986 | 2.00% |
| Chuffed ($\mathcal{M}_2$, 1T, 30s) | 9 | 16 | 75 | 36.80 | 44.74% | 0.919 | 10.16% |
| Gecode ($\mathcal{M}_1$, 1T, 30s) | 7 | 80 | 13 | 119.58 | 31.40% | 0.739 | 23.30% |
| CP-SAT ($\mathcal{M}_2$, 1T, 30s) | 17 | 46 | 37 | 68.35 | 49.29% | 1.012 | 0.23% |
| **CP-SAT ($\mathcal{M}_2$, 4T, 30s)** | **22** | 51 | 27 | 76.98 | 49.76% | 1.028 | **0.00%** |
| **ALNS-DARP (Python, 1T, 5s)** | 0 | **100** | **0** | **66.08** | **61.56%** | **1.355** | **0.41%** |

*All 100 instances are verified satisfiable, achieving **61.64%** mean mileage reduction relative to an uncoordinated single-rider taxi fleet (peaking at **73.32%**) and an effective occupancy factor $\eta = D_{\text{direct}} / D_{\text{fleet}} = 1.356$ (peaking at $1.874$).*

---

## Repository Structure

```text
.
├── ACS.mzn                       # Giant-Tour MiniZinc model (configurable M0 / M1 / M2 pruning & ablation flags)
├── instances/                    # Canonical 100-instance Parma dataset (inst_001.dzn .. inst_100.dzn, seed=42)
├── results/                      # Full experimental CSVs (6 main solvers, 14 ablation configs, arc stats, case study)
├── scripts/
│   ├── generate_benchmarks.py    # Deterministic Parma instance generator (sorted & optional unsorted ablation set)
│   ├── verifier.py               # Independent constraint verifier and analytical taxi/direct-km baselines
│   ├── alns_baseline.py          # Exact Tarski-fixpoint route scheduler + Regret-2/Shaw LNS baseline
│   ├── run_benchmark.py          # Parallel MiniZinc & ALNS benchmark runner with automatic verification
│   ├── run_experiments_suite.py  # Master script reproducing all main, ablation, and case-study experiments
│   ├── generate_figures.py       # Script regenerating all 6 publication-quality figures (PDF & PNG)
│   └── plot_parma_map.py         # Standalone Parma geographic network plotting utility
├── paper/
│   ├── main.tex                  # IEEE two-column LaTeX manuscript (IEEEtran)
│   ├── references.bib            # BibTeX bibliography
│   ├── figures/                  # Vector PDF and 300-DPI PNG figures
│   └── main.pdf                  # Compiled 10-page IEEE PDF
├── ProjectRelation.pdf           # Compiled paper mirror in repository root
├── requirements.txt              # Python dependencies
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

### 2. Solve a Single Instance with MiniZinc
```bash
# Default full shortest-path pruned model (M2) with OR-Tools CP-SAT
minizinc --solver cp-sat -i -f -p 4 ACS.mzn instances/inst_015.dzn

# Propagation-safe model (M1) with Gecode
minizinc --solver gecode -i -D "PRUNING_LEVEL_OPT=1;" ACS.mzn instances/inst_057.dzn
```

### 3. Regenerate Dataset, Run Benchmarks, and Build Figures
```bash
# Regenerate canonical 100 sorted instances (+ unsorted companion set for ablation)
python scripts/generate_benchmarks.py --out-dir instances --unsorted-dir instances_unsorted

# Run full multi-solver + 14-configuration ablation + case-study suite
python scripts/run_experiments_suite.py

# Regenerate all 6 vector figures in paper/figures/
python scripts/generate_figures.py
```

### 4. Compile the Paper (LaTeX)
```bash
cd paper
pdflatex main.tex && bibtex main && pdflatex main.tex && pdflatex main.tex
```

---

## Citation

If you use this model, dataset, or code in your research, please cite:

```bibtex
@misc{trogu2026acs,
  author       = {Trogu, Lorenzo and Antonini, Leonardo and Spezia, Giovanni},
  title        = {Giant-Tour Constraint Programming and Shortest-Path Domain Filtering for Hub-and-Spoke Autonomous Car Sharing},
  year         = {2026},
  institution  = {Department of Mathematical, Physical and Computer Sciences, University of Parma},
  url          = {https://github.com/lollotrogu/CSP-Autonomous-Car-Sharing}
}
```

## License

This project is released under the [MIT License](LICENSE).
