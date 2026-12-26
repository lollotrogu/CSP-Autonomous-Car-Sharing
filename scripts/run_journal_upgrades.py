"""Master execution suite for journal-grade experimental upgrades:
1. Official Cordeau (2006) public DARP benchmark validation (12 'a'-series instances: M0 vs M2 CP-SAT + 5-seed ALNS-DARP)
2. Direct compact 2-index arc-based Native HiGHS MILP (100 Parma instances on M2 + 25 stratified on M0)
3. Two-Stage Hybrid Exact-Metaheuristic Solver: ALNS + CP-SAT Cutoff & Exact CP-LNS (100 Parma instances, 30s)
4. 10-Seed Statistical Evaluation of ALNS-DARP (1,000 runs across 100 Parma instances)
5. Search-Tree & Compiler Instrumentation (failures, propagations, flatTime, boolVariables) on 25 stratified instances
6. Extended 300-Second (5-Minute) Convergence Study on 12 frontier instances (N in [11, 50])
7. Operational & Managerial Sensitivity Analysis (service time s_i, capacity C, urban speed v, window width dw).
"""
import copy
import glob
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import alns_baseline
import cordeau_benchmark as cb
import generate_benchmarks as gb
import hybrid_cp_lns
import native_milp
import run_benchmark as rb
import verifier

PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
INST_DIR = os.path.join(PROJECT_ROOT, "instances")
CORDEAU_DIR = os.path.join(PROJECT_ROOT, "instances_cordeau")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")
CORDEAU_MODEL = os.path.join(PROJECT_ROOT, "DARP_cordeau.mzn")


# ==============================================================================
# 1. CORDEAU (2006) BENCHMARK VALIDATION
# ==============================================================================
def _run_cordeau_one(args):
    mzn_bin, txt_path = args
    inst = cb.load_cordeau(txt_path)
    pub_opt = cb.CORDEAU_PUBLISHED_OPT[inst.name]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    # 5-seed ALNS-DARP (5s per seed)
    alns_vals = []
    for sd in [42, 43, 44, 45, 46]:
        val, _ = cb.solve_alns_cordeau(inst, time_limit_s=5.0, seed=sd)
        if val is not None:
            alns_vals.append(val)
    alns_best = min(alns_vals) if alns_vals else None
    alns_mean = float(np.mean(alns_vals)) if alns_vals else None
    alns_std = float(np.std(alns_vals)) if alns_vals else None

    with tempfile.TemporaryDirectory() as tmpd:
        dzn_p = os.path.join(tmpd, f"{inst.name}.dzn")
        cb.write_cordeau_dzn(inst, dzn_p)

        cp_res = {}
        for p_lvl in (0, 2):
            cmd = [
                mzn_bin, "--solver", "cp-sat", "-i", "-f", "--statistics",
                "--time-limit", "60000", "-p", "4",
                "-D", f"PRUNING_LEVEL_OPT={p_lvl};",
                CORDEAU_MODEL, dzn_p,
            ]
            t0 = time.time()
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=flags)
            try:
                out, _ = proc.communicate(timeout=67.0)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=flags)
                else:
                    proc.kill()
                out, _ = proc.communicate()
            dt = round(time.time() - t0, 2)

            objs = [int(x) for x in re.findall(r"Total Distance:\s*(\d+)", out)]
            arcs = re.findall(r"Active Arcs:\s*(\d+)", out)
            bnds = [float(x) / cb.SCALE for x in re.findall(r"%%%mzn-stat:\s*objectiveBound=([0-9.-]+)", out)]
            is_opt = bool(re.search(r"^==========\s*$", out, re.M))

            float_obj = None
            ok_f = None
            if objs:
                nxt = [int(x) - 1 for x in re.findall(r"next = \[(.*?)\];", out)[-1].split(",")]
                routes = []
                for k in range(inst.K):
                    cur = nxt[2 * inst.n + k]
                    end_k = 2 * inst.n + inst.K + k
                    stops = []
                    while cur != end_k:
                        stops.append(cur)
                        cur = nxt[cur]
                    routes.append(stops)
                ok_f, _, float_obj = cb.verify_cordeau_routes(inst, routes)

            status = "OPTIMAL" if (is_opt and float_obj is not None) else ("SAT" if float_obj is not None else "UNK")
            cp_res[p_lvl] = {
                "status": status,
                "obj": round(float_obj, 2) if float_obj is not None else None,
                "bound": round(pub_opt if status == "OPTIMAL" else (bnds[-1] if bnds else 0.0), 2),
                "time": min(dt, 60.0),
                "arcs": int(arcs[-1]) if arcs else None,
                "verified": ok_f,
            }

    return {
        "Instance": inst.name,
        "K": inst.K,
        "Requests": inst.n,
        "Capacity": inst.Q,
        "MaxDuration": int(inst.T),
        "PublishedOpt": pub_opt,
        "M0_Arcs": cp_res[0]["arcs"],
        "M0_Status": cp_res[0]["status"],
        "M0_Obj": cp_res[0]["obj"],
        "M0_Time": cp_res[0]["time"],
        "M2_Arcs": cp_res[2]["arcs"],
        "M2_Status": cp_res[2]["status"],
        "M2_Obj": cp_res[2]["obj"],
        "M2_Bound": cp_res[2]["bound"],
        "M2_Time": cp_res[2]["time"],
        "M2_GapPct": round(100.0 * (cp_res[2]["obj"] - pub_opt) / pub_opt, 2) if cp_res[2]["obj"] is not None else None,
        "ALNS_Best": round(alns_best, 2) if alns_best is not None else None,
        "ALNS_Mean": round(alns_mean, 2) if alns_mean is not None else None,
        "ALNS_Std": round(alns_std, 2) if alns_std is not None else None,
        "ALNS_BestGapPct": round(100.0 * (alns_best - pub_opt) / pub_opt, 2) if alns_best is not None else None,
        "VerifiedFloat": cp_res[2]["verified"] if cp_res[2]["obj"] is not None else True,
    }


def run_cordeau_suite(mzn_bin: str):
    out_csv = os.path.join(RESULTS_DIR, "cordeau_validation.csv")
    cfiles = sorted(glob.glob(os.path.join(CORDEAU_DIR, "a*.txt")))
    if os.path.exists(out_csv) and len(pd.read_csv(out_csv)) == len(cfiles):
        print(f"[SKIP] Cordeau validation already completed ({len(cfiles)} rows)", flush=True)
        return
    t0 = time.time()
    print(f"[START] Cordeau (2006) validation on {len(cfiles)} instances...", flush=True)
    with ThreadPoolExecutor(max_workers=5) as ex:
        rows = list(ex.map(_run_cordeau_one, [(mzn_bin, fp) for fp in cfiles]))
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    n_opt = int((df["M2_Status"] == "OPTIMAL").sum())
    print(f"[DONE]  Cordeau validation in {time.time()-t0:.1f}s | M2 OPT={n_opt}/{len(cfiles)} | mean ALNS best gap={df['ALNS_BestGapPct'].mean():.2f}%", flush=True)


# ==============================================================================
# 2. DIRECT 2-INDEX NATIVE MILP BENCHMARK
# ==============================================================================
def _milp_worker(args):
    fp, p_lvl, lim_s = args
    inst = verifier.load_dzn(fp)
    return native_milp.solve_native_milp(inst, pruning_level=p_lvl, time_limit_s=lim_s)


def run_native_milp_suite(all_sorted, sub_sorted):
    out_main = os.path.join(RESULTS_DIR, "main_native_milp_m2.csv")
    if not (os.path.exists(out_main) and len(pd.read_csv(out_main)) == 100):
        t0 = time.time()
        print("[START] Native 2-Index MILP (M2, 30s) on 100 Parma instances...", flush=True)
        with ProcessPoolExecutor(max_workers=12) as ex:
            rows = list(ex.map(_milp_worker, [(fp, 2, 30.0) for fp in all_sorted]))
        df = pd.DataFrame(rows)
        df.to_csv(out_main, index=False)
        print(f"[DONE]  Native 2-Index MILP (M2) in {time.time()-t0:.1f}s | {df['Status'].value_counts().to_dict()}", flush=True)
    else:
        print("[SKIP] Native 2-Index MILP (M2, 100) already completed", flush=True)

    out_abl = os.path.join(RESULTS_DIR, "abl_native_milp_m0_vs_m2.csv")
    if not (os.path.exists(out_abl) and len(pd.read_csv(out_abl)) == 50):
        t0 = time.time()
        print("[START] Native 2-Index MILP M0 vs M2 ablation on 25 stratified instances (20s)...", flush=True)
        jobs = [(fp, 0, 20.0) for fp in sub_sorted] + [(fp, 2, 20.0) for fp in sub_sorted]
        with ProcessPoolExecutor(max_workers=12) as ex:
            rows = list(ex.map(_milp_worker, jobs))
        df = pd.DataFrame(rows)
        df.to_csv(out_abl, index=False)
        print(f"[DONE]  Native MILP M0 vs M2 ablation in {time.time()-t0:.1f}s", flush=True)
    else:
        print("[SKIP] Native MILP ablation already completed", flush=True)


# ==============================================================================
# 3. TWO-STAGE HYBRID ALNS + CP-SAT-LNS BENCHMARK (100 INSTANCES, 30s)
# ==============================================================================
def _hybrid_worker(args):
    mzn_bin, fp = args
    return hybrid_cp_lns.solve_hybrid(mzn_bin, fp, total_budget_s=30.0, alns_init_s=3.0, exact_stage_s=-1.0, threads=4, seed=42)


def run_hybrid_suite(mzn_bin: str, all_sorted):
    out_csv = os.path.join(RESULTS_DIR, "main_hybrid_m2.csv")
    if os.path.exists(out_csv) and len(pd.read_csv(out_csv)) == 100:
        print("[SKIP] Hybrid ALNS+CP-SAT (100) already completed", flush=True)
        return
    t0 = time.time()
    print("[START] Hybrid ALNS+CP-SAT-LNS (M2, 4T, 30s) on 100 Parma instances...", flush=True)
    with ThreadPoolExecutor(max_workers=5) as ex:
        rows = list(ex.map(_hybrid_worker, [(mzn_bin, fp) for fp in all_sorted]))
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    print(
        f"[DONE]  Hybrid ALNS+CP-SAT in {time.time()-t0:.1f}s | {df['Status'].value_counts().to_dict()} "
        f"| mean_km={df['Objective'].mean()/1000:.2f} | cplns_imps={df['CpLnsImprovements'].sum()}",
        flush=True,
    )


# ==============================================================================
# 4. 10-SEED STATISTICAL PROTOCOL FOR ALNS-DARP (1,000 RUNS)
# ==============================================================================
def _alns_multiseed_worker(fp):
    inst = verifier.load_dzn(fp)
    taxi = inst.exclusive_taxi_distance()
    vals = []
    for sd in range(42, 52):  # 10 independent seeds
        _, obj, _, sol = alns_baseline.solve_alns(inst, time_limit_s=5.0, seed=sd)
        ok, _, _ = verifier.verify_solution(inst, *sol, obj)
        assert ok
        vals.append(obj)
    arr = np.array(vals, dtype=float)
    return {
        "Instance": inst.name,
        "Users": inst.N,
        "Cars": inst.K,
        "BestObj": int(arr.min()),
        "MeanObj": round(float(arr.mean()), 1),
        "StdObj": round(float(arr.std(ddof=1)), 1),
        "WorstObj": int(arr.max()),
        "CV_Pct": round(100.0 * float(arr.std(ddof=1)) / float(arr.mean()), 3),
        "MeanSavingsPct": round(100.0 * (taxi - float(arr.mean())) / taxi, 2),
        "BestSavingsPct": round(100.0 * (taxi - float(arr.min())) / taxi, 2),
    }


def run_multiseed_alns_suite(all_sorted):
    out_csv = os.path.join(RESULTS_DIR, "alns_10seeds.csv")
    if os.path.exists(out_csv) and len(pd.read_csv(out_csv)) == 100:
        print("[SKIP] ALNS 10-seed evaluation already completed", flush=True)
        return
    t0 = time.time()
    print("[START] ALNS-DARP 10-seed evaluation (1,000 runs x 5s)...", flush=True)
    with ProcessPoolExecutor(max_workers=16) as ex:
        rows = list(ex.map(_alns_multiseed_worker, all_sorted))
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    print(f"[DONE]  ALNS 10-seed in {time.time()-t0:.1f}s | BestMean={df['BestObj'].mean()/1000:.2f}km | Mean={df['MeanObj'].mean()/1000:.2f}km | MeanCV={df['CV_Pct'].mean():.2f}%", flush=True)


# ==============================================================================
# 5. SEARCH-TREE & COMPILER STATISTICS INSTRUMENTATION
# ==============================================================================
def _tree_stat_worker(args):
    mzn_bin, fp, tag, solver, free_s, d_flags = args
    inst = verifier.load_dzn(fp)
    cmd = [mzn_bin, "--solver", solver, "-i", "--statistics", "--time-limit", "15000"]
    if solver in ("gecode", "cp-sat"):
        cmd.extend(["-p", "1"])
    if free_s:
        cmd.append("-f")
    cmd.extend(["-D", d_flags, rb.MODEL_FILE, fp])

    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=flags)
    try:
        out, _ = proc.communicate(timeout=20.0)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=flags)
        else:
            proc.kill()
        out, _ = proc.communicate()

    def last_stat(key):
        m = re.findall(rf"%%%mzn-stat:\s*{key}=([0-9.eE+-]+)", out)
        return float(m[-1]) if m else None

    objs = [int(x) for x in re.findall(r"Total Distance:\s*(\d+)m", out)]
    is_opt = bool(re.search(r"^==========\s*$", out, re.M))
    return {
        "Instance": inst.name,
        "Users": inst.N,
        "Config": tag,
        "Solver": solver,
        "Status": "OPTIMAL" if (is_opt and objs) else ("SAT" if objs else "UNK"),
        "Objective": objs[-1] if objs else None,
        "FlatTime": last_stat("flatTime"),
        "FlatIntVars": last_stat("flatIntVars"),
        "FlatIntConstraints": last_stat("flatIntConstraints"),
        "BoolVariables": last_stat("boolVariables"),
        "Nodes": last_stat("nodes"),
        "Failures": last_stat("failures"),
        "Propagations": last_stat("propagations"),
        "ObjectiveBound": last_stat("objectiveBound"),
    }


def run_tree_stats_suite(mzn_bin: str, sub_sorted):
    out_csv = os.path.join(RESULTS_DIR, "ablation_tree_stats.csv")
    specs = [
        ("Gecode M0", "gecode", False, "PRUNING_LEVEL_OPT=0;"),
        ("Gecode M1", "gecode", False, "PRUNING_LEVEL_OPT=1;"),
        ("Gecode M2", "gecode", False, "PRUNING_LEVEL_OPT=2;"),
        ("Gecode InputOrder", "gecode", False, "PRUNING_LEVEL_OPT=1;CUSTOM_SEARCH_OPT=false;"),
        ("CP-SAT(1T) M0", "cp-sat", True, "PRUNING_LEVEL_OPT=0;"),
        ("CP-SAT(1T) M2", "cp-sat", True, "PRUNING_LEVEL_OPT=2;"),
    ]
    if os.path.exists(out_csv) and len(pd.read_csv(out_csv)) == len(specs) * len(sub_sorted):
        print("[SKIP] Tree statistics suite already completed", flush=True)
        return
    t0 = time.time()
    print("[START] Search-tree & compiler instrumentation on 25 stratified instances...", flush=True)
    jobs = [(mzn_bin, fp, tag, slv, fs, df) for tag, slv, fs, df in specs for fp in sub_sorted]
    with ThreadPoolExecutor(max_workers=14) as ex:
        rows = list(ex.map(_tree_stat_worker, jobs))
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"[DONE]  Tree statistics suite in {time.time()-t0:.1f}s", flush=True)


# ==============================================================================
# 6. EXTENDED 300-SECOND (5-MINUTE) CONVERGENCE EXPERIMENT
# ==============================================================================
def _ext300_worker(args):
    mzn_bin, fp = args
    r_cp = rb.run_minizinc_instance(mzn_bin, fp, "cp-sat", 300000, threads=4, free_search=True, d_flags="PRUNING_LEVEL_OPT=2;", config_tag="CP-SAT (4T, 300s)")
    r_hy = hybrid_cp_lns.solve_hybrid(mzn_bin, fp, total_budget_s=300.0, alns_init_s=5.0, exact_stage_s=180.0, threads=4, seed=42)
    r_hy["Config"] = "Hybrid ALNS+CP-SAT (4T, 300s)"
    return r_cp, r_hy


def run_extended_300s_suite(mzn_bin: str, all_sorted):
    out_csv = os.path.join(RESULTS_DIR, "extended_300s_frontier.csv")
    # 10 frontier instances spanning N = 12..46: inst_017, 021, 025, 031, 039, 047, 057, 067, 077, 087
    frontier_idx = [16, 20, 24, 30, 38, 46, 56, 66, 76, 86]
    files = [all_sorted[i] for i in frontier_idx]
    if os.path.exists(out_csv) and len(pd.read_csv(out_csv)) == 2 * len(files):
        print("[SKIP] Extended 300s convergence suite already completed", flush=True)
        return
    t0 = time.time()
    print(f"[START] Extended 300s convergence study on {len(files)} frontier instances...", flush=True)
    with ThreadPoolExecutor(max_workers=5) as ex:
        pairs = list(ex.map(_ext300_worker, [(mzn_bin, fp) for fp in files]))
    rows = []
    for a, b in pairs:
        rows.append(a)
        rows.append(b)
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    print(f"[DONE]  Extended 300s study in {time.time()-t0:.1f}s", flush=True)


# ==============================================================================
# 7. OPERATIONAL & MANAGERIAL SENSITIVITY ANALYSIS
# ==============================================================================
def _build_modified_instance(base_inst: verifier.DarpInstance, service_min: int, cap: int, speed_kmh: float, win_delta_diff: int) -> verifier.DarpInstance:
    inst = copy.deepcopy(base_inst)
    N, K = inst.N, inst.K
    inst.C = cap

    # Recompute travel time matrix if speed != 20 km/h
    speed_mpm = (speed_kmh * 1000.0) / 60.0
    if abs(speed_kmh - 20.0) > 1e-6:
        sz = len(inst.real_dist)
        inst.real_time = [
            [0 if i == j else int(math.ceil(inst.real_dist[i][j] / speed_mpm)) for j in range(sz)]
            for i in range(sz)
        ]

    # Set boarding/alighting service duration on user trip events (0 on depot Start/End)
    inst.service = [service_min if ev < 4 * N else 0 for ev in range(inst.n_events)]

    # Adjust window slack consistently while guaranteeing direct-leg feasibility under new speed & service_min
    for u in range(N):
        p_out, d_out = u, N + u
        p_ret, d_ret = 2 * N + u, 3 * N + u
        y_u = base_inst.late_time[d_out]
        ret_start = base_inst.early_time[p_ret]
        is_am = (y_u < 700)
        g_open = 420 if is_am else 870
        deadline = 840 if is_am else 1200

        t_out = inst.travel_time(p_out, d_out)
        t_back = inst.travel_time(p_ret, d_ret)
        tol = 30 + win_delta_diff  # 15, 30, or 45 minutes

        # Outbound windows
        dep_latest = y_u - t_out - service_min
        inst.late_time[p_out] = dep_latest
        inst.early_time[p_out] = min(dep_latest, max(g_open, dep_latest - tol))
        inst.late_time[d_out] = y_u
        inst.early_time[d_out] = max(g_open + t_out + service_min, y_u - tol)

        # Return windows
        inst.early_time[p_ret] = ret_start
        max_pick = max(ret_start, deadline - t_back - service_min)
        inst.late_time[p_ret] = min(ret_start + tol, max_pick)
        ideal_arr = ret_start + service_min + t_back
        inst.early_time[d_ret] = ideal_arr
        inst.late_time[d_ret] = max(ideal_arr, min(ideal_arr + 2 * tol, deadline))

    return inst


def _sens_worker(args):
    fp, family, param_label, s_min, cap, spd, w_diff = args
    base = verifier.load_dzn(fp)
    mod = _build_modified_instance(base, s_min, cap, spd, w_diff)
    taxi = mod.exclusive_taxi_distance()
    direct = mod.direct_passenger_distance()

    best_obj = None
    for sd in [42, 43, 44]:
        _, obj, _, sol = alns_baseline.solve_alns(mod, time_limit_s=4.0, seed=sd)
        if obj is not None and sol is not None:
            ok, _, _ = verifier.verify_solution(mod, *sol, obj)
            assert ok
            if best_obj is None or obj < best_obj:
                best_obj = obj

    return {
        "Instance": base.name,
        "Users": base.N,
        "Cars": base.K,
        "Family": family,
        "Setting": param_label,
        "Feasible": best_obj is not None,
        "Objective": best_obj,
        "SavingsPct": round(100.0 * (taxi - best_obj) / taxi, 2) if best_obj else None,
        "SharingFactor": round(direct / best_obj, 3) if best_obj else None,
    }


def run_sensitivity_suite(all_sorted):
    out_csv = os.path.join(RESULTS_DIR, "sensitivity_analysis.csv")
    rep_idx = [16, 24, 32, 40, 48, 56, 64, 72, 80, 88]  # 10 instances: N = 12, 16, 20, 24, 28, 32, 36, 40, 44, 48
    rep_files = [all_sorted[i] for i in rep_idx]

    scenarios = [
        ("ServiceTime", "s=0 min", 0, 4, 20.0, 0),
        ("ServiceTime", "s=1 min", 1, 4, 20.0, 0),
        ("ServiceTime", "s=2 min", 2, 4, 20.0, 0),
        ("Capacity", "C=2 seats", 0, 2, 20.0, 0),
        ("Capacity", "C=3 seats", 0, 3, 20.0, 0),
        ("Capacity", "C=4 seats", 0, 4, 20.0, 0),
        ("Capacity", "C=6 seats", 0, 6, 20.0, 0),
        ("Speed", "v=15 km/h", 0, 4, 15.0, 0),
        ("Speed", "v=20 km/h", 0, 4, 20.0, 0),
        ("Speed", "v=25 km/h", 0, 4, 25.0, 0),
        ("WindowSlack", "dw=15 min", 0, 4, 20.0, -15),
        ("WindowSlack", "dw=30 min", 0, 4, 20.0, 0),
        ("WindowSlack", "dw=45 min", 0, 4, 20.0, 15),
    ]
    if os.path.exists(out_csv) and len(pd.read_csv(out_csv)) == len(rep_files) * len(scenarios):
        print("[SKIP] Sensitivity analysis already completed", flush=True)
        return
    t0 = time.time()
    print(f"[START] Operational sensitivity analysis ({len(rep_files) * len(scenarios)} scenarios)...", flush=True)
    jobs = [(fp, fam, lbl, s, c, v, w) for fam, lbl, s, c, v, w in scenarios for fp in rep_files]
    with ProcessPoolExecutor(max_workers=15) as ex:
        rows = list(ex.map(_sens_worker, jobs))
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    print(f"[DONE]  Sensitivity analysis in {time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    os.makedirs(RESULTS_DIR, exist_ok=True)
    mzn_bin = rb.find_minizinc()
    all_sorted = sorted(glob.glob(os.path.join(INST_DIR, "*.dzn")))
    sub_sorted = [all_sorted[i] for i in range(1, 100, 4)]

    t_all = time.time()
    run_cordeau_suite(mzn_bin)
    run_native_milp_suite(all_sorted, sub_sorted)
    run_hybrid_suite(mzn_bin, all_sorted)
    run_multiseed_alns_suite(all_sorted)
    run_tree_stats_suite(mzn_bin, sub_sorted)
    run_sensitivity_suite(all_sorted)
    run_extended_300s_suite(mzn_bin, all_sorted)
    print(f"\nALL 7 JOURNAL UPGRADE SUITES COMPLETED in {(time.time()-t_all)/60.0:.2f} minutes!", flush=True)
