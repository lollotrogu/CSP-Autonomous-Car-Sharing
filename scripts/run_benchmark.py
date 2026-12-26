"""Unified, reproducible multi-solver and ablation benchmark runner for Parma ACS-DARP."""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from typing import Dict, List, Optional

import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import alns_baseline
import verifier

PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
MODEL_FILE = os.path.join(PROJECT_ROOT, "ACS.mzn")
DEFAULT_INSTANCES_DIR = os.path.join(PROJECT_ROOT, "instances")
DEFAULT_RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")


def find_minizinc() -> str:
    in_path = shutil.which("minizinc")
    if in_path:
        return in_path
    candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "MiniZinc", "minizinc.exe"),
        r"C:\Program Files\MiniZinc\minizinc.exe",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    raise FileNotFoundError("Could not find minizinc executable.")


def run_minizinc_instance(
    mzn_bin: str,
    filepath: str,
    solver_id: str,
    timeout_ms: int,
    threads: int = 1,
    free_search: bool = False,
    d_flags: Optional[str] = None,
    config_tag: str = "",
) -> Dict:
    inst = verifier.load_dzn(filepath)
    taxi_dist = inst.exclusive_taxi_distance()
    direct_dist = inst.direct_passenger_distance()

    cmd = [
        mzn_bin,
        "--solver",
        solver_id,
        "-i",
        "--statistics",
        "--time-limit",
        str(timeout_ms),
    ]
    if solver_id in ("gecode", "cp-sat", "highs", "coin-bc"):
        cmd.extend(["-p", str(threads)])
    if free_search:
        cmd.append("-f")
    if d_flags:
        cmd.extend(["-D", d_flags])
    cmd.extend([MODEL_FILE, filepath])

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    t0 = time.time()
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=creationflags
    )
    hard_timeout_s = (timeout_ms / 1000.0) + 6.0
    try:
        out, err = proc.communicate(timeout=hard_timeout_s)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                creationflags=creationflags,
            )
        else:
            proc.kill()
        out, err = proc.communicate()
    wall_time = round(time.time() - t0, 3)

    objs = [int(x) for x in re.findall(r"Total Distance:\s*(\d+)m", out)]
    arcs_m = re.findall(r"Active Arcs:\s*(\d+)", out)
    active_arcs = int(arcs_m[-1]) if arcs_m else None

    st_matches = re.findall(r"%%%mzn-stat:\s*solveTime=([0-9.]+)", out)
    solve_time = round(float(st_matches[-1]), 3) if st_matches else min(wall_time, timeout_ms / 1000.0)

    bound_matches = re.findall(r"%%%mzn-stat:\s*bestObjectiveBound=([0-9.-]+)", out)
    best_bound = float(bound_matches[-1]) if bound_matches else None

    is_unsat = "=====UNSATISFIABLE=====" in out
    is_optimal = bool(re.search(r"^==========\s*$", out, re.M))

    if is_unsat:
        status = "UNSAT"
    elif is_optimal and objs:
        status = "OPTIMAL"
    elif objs:
        status = "TIMEOUT(SAT)"
    else:
        status = "TIMEOUT(UNK)"

    best_obj = objs[-1] if objs else None
    first_obj = objs[0] if objs else None

    verified = None
    if best_obj is not None:
        nxt_m = re.findall(r"next = \[(.*?)\];", out)
        arr_m = re.findall(r"arrival = \[(.*?)\];", out)
        veh_m = re.findall(r"vehicle = \[(.*?)\];", out)
        ld_m = re.findall(r"load = \[(.*?)\];", out)
        if nxt_m and arr_m and veh_m and ld_m:
            nxt = [int(x) for x in nxt_m[-1].split(",")]
            arr = [int(x) for x in arr_m[-1].split(",")]
            veh = [int(x) for x in veh_m[-1].split(",")]
            ld = [int(x) for x in ld_m[-1].split(",")]
            verified, errs, _ = verifier.verify_solution(inst, nxt, arr, veh, ld, best_obj)
            if not verified:
                raise RuntimeError(f"Verification failed on {inst.name} ({solver_id}): {errs[:3]}")

    savings_pct = round(100.0 * (taxi_dist - best_obj) / taxi_dist, 2) if best_obj is not None else None
    sharing_factor = round(direct_dist / best_obj, 3) if best_obj else None
    if status == "OPTIMAL" and best_obj is not None:
        best_bound = float(best_obj)

    return {
        "Instance": inst.name,
        "Config": config_tag or solver_id,
        "Solver": solver_id,
        "Users": inst.N,
        "Cars": inst.K,
        "Status": status,
        "Time": solve_time,
        "WallTime": wall_time,
        "Objective": best_obj,
        "FirstObjective": first_obj,
        "NumSolutions": len(objs),
        "BestBound": best_bound,
        "ActiveArcs": active_arcs,
        "TaxiBaseline": taxi_dist,
        "DirectDistance": direct_dist,
        "SavingsPct": savings_pct,
        "SharingFactor": sharing_factor,
        "Verified": verified,
    }


def run_alns_instance(filepath: str, time_limit_s: float = 5.0, seed: int = 42) -> Dict:
    inst = verifier.load_dzn(filepath)
    taxi_dist = inst.exclusive_taxi_distance()
    direct_dist = inst.direct_passenger_distance()
    st, obj, dt, sol = alns_baseline.solve_alns(inst, time_limit_s=time_limit_s, seed=seed)
    verified = None
    if sol is not None and obj is not None:
        verified, errs, _ = verifier.verify_solution(inst, *sol, obj)
        if not verified:
            raise RuntimeError(f"ALNS verification failed on {inst.name}: {errs[:3]}")
    status = "SAT" if obj is not None else "UNKNOWN"
    savings_pct = round(100.0 * (taxi_dist - obj) / taxi_dist, 2) if obj is not None else None
    sharing_factor = round(direct_dist / obj, 3) if obj else None
    return {
        "Instance": inst.name,
        "Config": "alns-darp",
        "Solver": "alns-darp",
        "Users": inst.N,
        "Cars": inst.K,
        "Status": status,
        "Time": dt,
        "WallTime": dt,
        "Objective": obj,
        "FirstObjective": obj,
        "NumSolutions": 1 if obj is not None else 0,
        "BestBound": None,
        "ActiveArcs": None,
        "TaxiBaseline": taxi_dist,
        "DirectDistance": direct_dist,
        "SavingsPct": savings_pct,
        "SharingFactor": sharing_factor,
        "Verified": verified,
    }


def _alns_worker(args_tuple):
    fp, t_lim_s = args_tuple
    return run_alns_instance(fp, time_limit_s=t_lim_s)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run ACS-DARP multi-solver benchmarks.")
    parser.add_argument("--instances-dir", default=DEFAULT_INSTANCES_DIR)
    parser.add_argument("--out-csv", default=os.path.join(DEFAULT_RESULTS_DIR, "benchmark_results.csv"))
    parser.add_argument("--solver", default="cp-sat", help="gecode | chuffed | cp-sat | highs | alns")
    parser.add_argument("--timeout-ms", type=int, default=30000)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--free-search", action="store_true")
    parser.add_argument("--d-flags", default=None)
    parser.add_argument("--config-tag", default="")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit-instances", type=int, default=0)
    args = parser.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.out_csv)), exist_ok=True)
    files = sorted(glob.glob(os.path.join(args.instances_dir, "*.dzn")))
    if not files:
        raise FileNotFoundError(f"No .dzn instances found in {args.instances_dir}")
    if args.limit_instances > 0:
        files = files[: args.limit_instances]

    tag = args.config_tag or args.solver
    print(f"Running [{tag}] on {len(files)} instances (workers={args.workers}, timeout={args.timeout_ms}ms)...")

    t_start = time.time()
    if args.solver == "alns":
        t_lim_s = args.timeout_ms / 1000.0
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            rows = list(ex.map(_alns_worker, [(fp, t_lim_s) for fp in files]))
    else:
        mzn_bin = find_minizinc()
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            rows = list(
                ex.map(
                    lambda fp: run_minizinc_instance(
                        mzn_bin,
                        fp,
                        args.solver,
                        args.timeout_ms,
                        threads=args.threads,
                        free_search=args.free_search,
                        d_flags=args.d_flags,
                        config_tag=tag,
                    ),
                    files,
                )
            )

    df = pd.DataFrame(rows)
    df.to_csv(args.out_csv, index=False)
    counts = df["Status"].value_counts().to_dict()
    print(f"Completed [{tag}] in {time.time()-t_start:.1f}s -> {counts} | Saved: {args.out_csv}")
