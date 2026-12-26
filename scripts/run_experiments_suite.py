"""Master reproducible experiment suite for the Parma ACS-DARP paper:
1. Main 100-instance multi-paradigm benchmark (Gecode, Chuffed, CP-SAT 1T, CP-SAT 4T, HiGHS MIP, ALNS-DARP)
2. Stratified 25-instance controlled ablation study (FD-CP Gecode & LCG/SAT CP-SAT)
3. Deep-dive case study on inst_057.dzn (N=32, K=6) with full route & pooling extraction.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import alns_baseline
import run_benchmark as rb
import verifier

PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
INST_DIR = os.path.join(PROJECT_ROOT, "instances")
UNSORTED_DIR = os.path.join(PROJECT_ROOT, "instances_unsorted")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")


def run_suite_minizinc(
    mzn_bin: str,
    files,
    out_csv: str,
    tag: str,
    solver: str,
    timeout_ms: int,
    threads: int,
    free_search: bool,
    d_flags: str,
    workers: int,
):
    if os.path.exists(out_csv):
        df_old = pd.read_csv(out_csv)
        if len(df_old) == len(files):
            print(f"[SKIP] {tag} already completed ({len(df_old)} rows): {out_csv}", flush=True)
            return df_old

    t0 = time.time()
    print(f"[START] {tag} | solver={solver} | files={len(files)} | t={timeout_ms}ms | workers={workers}", flush=True)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        rows = list(
            ex.map(
                lambda fp: rb.run_minizinc_instance(
                    mzn_bin,
                    fp,
                    solver,
                    timeout_ms,
                    threads=threads,
                    free_search=free_search,
                    d_flags=d_flags,
                    config_tag=tag,
                ),
                files,
            )
        )
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    counts = df["Status"].value_counts().to_dict()
    mean_obj = df["Objective"].dropna().mean()
    mean_obj_s = f"{mean_obj:.0f}m" if pd.notna(mean_obj) else "N/A"
    print(f"[DONE]  {tag} in {time.time()-t0:.1f}s | {counts} | mean_obj={mean_obj_s}", flush=True)
    return df


def _alns_job(args_t):
    fp, lim_s = args_t
    return rb.run_alns_instance(fp, time_limit_s=lim_s, seed=42)


def run_suite_alns(files, out_csv: str, time_limit_s: float = 5.0, workers: int = 12):
    if os.path.exists(out_csv):
        df_old = pd.read_csv(out_csv)
        if len(df_old) == len(files):
            print(f"[SKIP] alns-darp already completed ({len(df_old)} rows): {out_csv}", flush=True)
            return df_old

    t0 = time.time()
    print(f"[START] alns-darp | files={len(files)} | t={time_limit_s}s | workers={workers}", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rows = list(ex.map(_alns_job, [(fp, time_limit_s) for fp in files]))
    df = pd.DataFrame(rows)
    df.to_csv(out_csv, index=False)
    counts = df["Status"].value_counts().to_dict()
    print(f"[DONE]  alns-darp in {time.time()-t0:.1f}s | {counts} | mean_obj={df['Objective'].mean():.0f}m", flush=True)
    return df


def extract_route_details(inst: verifier.DarpInstance, nxt_1b, arr, veh_1b, ld, obj):
    nxt = [x - 1 for x in nxt_1b]
    N, K = inst.N, inst.K
    n_trip = inst.n_trip

    vehicles_summary = []
    max_load_overall = 0
    for k in range(K):
        cur = n_trip + k
        end_k = n_trip + K + k
        stops = []
        cur = nxt[cur]
        while cur != end_k:
            ev_type = (
                "OUT_PICK" if cur < N else
                "OUT_DROP" if cur < 2 * N else
                "RET_PICK" if cur < 3 * N else "RET_DROP"
            )
            user_id = (cur % N) + 1
            stops.append({
                "event_1b": cur + 1,
                "user": user_id,
                "type": ev_type,
                "location": inst.node_location[cur],
                "arrival": arr[cur],
                "load_after": ld[cur],
            })
            if ld[cur] > max_load_overall:
                max_load_overall = ld[cur]
            cur = nxt[cur]

        dist_k = alns_baseline.route_distance(inst, [s["event_1b"] - 1 for s in stops], k)
        vehicles_summary.append({
            "vehicle": k + 1,
            "num_stops": len(stops),
            "distance_m": dist_k,
            "peak_load": max([s["load_after"] for s in stops], default=0),
            "stops": stops,
        })

    decoupled_users = sum(1 for u in range(N) if veh_1b[u] != veh_1b[2 * N + u])
    pooled_stops = sum(1 for v in vehicles_summary for s in v["stops"] if s["load_after"] >= 2)
    active_vehicles = sum(1 for v in vehicles_summary if v["num_stops"] > 0)

    return {
        "instance": inst.name,
        "N": N,
        "K": K,
        "objective_m": obj,
        "taxi_baseline_m": inst.exclusive_taxi_distance(),
        "direct_passenger_m": inst.direct_passenger_distance(),
        "savings_vs_taxi_pct": round(100.0 * (inst.exclusive_taxi_distance() - obj) / inst.exclusive_taxi_distance(), 2),
        "sharing_factor": round(inst.direct_passenger_distance() / obj, 3),
        "active_vehicles": active_vehicles,
        "max_occupancy": max_load_overall,
        "decoupled_outbound_return_users": decoupled_users,
        "multi_passenger_stop_events": pooled_stops,
        "vehicles": vehicles_summary,
    }


def run_case_study(mzn_bin: str, out_json: str):
    fp = os.path.join(INST_DIR, "inst_057.dzn")
    inst = verifier.load_dzn(fp)

    print("[START] Case study inst_057.dzn (CP-SAT 60s -p 8 + ALNS-DARP 10s)...", flush=True)
    cmd = [
        mzn_bin, "--solver", "cp-sat", "-i", "-f", "--time-limit", "60000", "-p", "8",
        "-D", "PRUNING_LEVEL_OPT=2;", rb.MODEL_FILE, fp,
    ]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=flags)
    try:
        out, _ = proc.communicate(timeout=68)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=flags)
        else:
            proc.kill()
        out, _ = proc.communicate()

    objs = [int(x) for x in re.findall(r"Total Distance:\s*(\d+)m", out)]
    cpsat_detail = None
    if objs:
        nxt = [int(x) for x in re.findall(r"next = \[(.*?)\];", out)[-1].split(",")]
        arr = [int(x) for x in re.findall(r"arrival = \[(.*?)\];", out)[-1].split(",")]
        veh = [int(x) for x in re.findall(r"vehicle = \[(.*?)\];", out)[-1].split(",")]
        ld = [int(x) for x in re.findall(r"load = \[(.*?)\];", out)[-1].split(",")]
        ok, errs, _ = verifier.verify_solution(inst, nxt, arr, veh, ld, objs[-1])
        assert ok, f"Case study CP-SAT verify error: {errs}"
        cpsat_detail = extract_route_details(inst, nxt, arr, veh, ld, objs[-1])
        cpsat_detail["num_improving_solutions"] = len(objs)

    _, alns_obj, _, alns_sol = alns_baseline.solve_alns(inst, time_limit_s=10.0, seed=42)
    ok, errs, _ = verifier.verify_solution(inst, *alns_sol, alns_obj)
    assert ok, f"Case study ALNS verify error: {errs}"
    alns_detail = extract_route_details(inst, *alns_sol, alns_obj)

    payload = {"cpsat_60s_p8": cpsat_detail, "alns_10s": alns_detail}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    print(
        f"[DONE]  Case study inst_057: CP-SAT={cpsat_detail['objective_m'] if cpsat_detail else None}m "
        f"| ALNS={alns_detail['objective_m']}m (Taxi={inst.exclusive_taxi_distance()}m)",
        flush=True,
    )


if __name__ == "__main__":
    os.makedirs(RESULTS_DIR, exist_ok=True)
    mzn_bin = rb.find_minizinc()

    all_sorted = sorted(glob.glob(os.path.join(INST_DIR, "*.dzn")))
    all_unsorted = sorted(glob.glob(os.path.join(UNSORTED_DIR, "*.dzn")))
    assert len(all_sorted) == 100 and len(all_unsorted) == 100, "Expected 100 sorted and 100 unsorted instances"

    t_global = time.time()

    # ==========================================================================
    # PART 1: MAIN 100-INSTANCE MULTI-PARADIGM BENCHMARK (30s timeout for CP/MIP)
    # ==========================================================================
    run_suite_alns(all_sorted, os.path.join(RESULTS_DIR, "main_alns.csv"), time_limit_s=5.0, workers=12)

    df_gecode = run_suite_minizinc(
        mzn_bin, all_sorted, os.path.join(RESULTS_DIR, "main_gecode_m1.csv"),
        tag="Gecode (M1, 1T)", solver="gecode", timeout_ms=30000, threads=1,
        free_search=False, d_flags="PRUNING_LEVEL_OPT=1;", workers=16,
    )
    df_chuffed = run_suite_minizinc(
        mzn_bin, all_sorted, os.path.join(RESULTS_DIR, "main_chuffed_m2.csv"),
        tag="Chuffed (M2, 1T)", solver="chuffed", timeout_ms=30000, threads=1,
        free_search=False, d_flags="PRUNING_LEVEL_OPT=2;", workers=16,
    )
    df_cpsat1 = run_suite_minizinc(
        mzn_bin, all_sorted, os.path.join(RESULTS_DIR, "main_cpsat1_m2.csv"),
        tag="CP-SAT (M2, 1T)", solver="cp-sat", timeout_ms=30000, threads=1,
        free_search=True, d_flags="PRUNING_LEVEL_OPT=2;", workers=16,
    )
    df_cpsat4 = run_suite_minizinc(
        mzn_bin, all_sorted, os.path.join(RESULTS_DIR, "main_cpsat4_m2.csv"),
        tag="CP-SAT (M2, 4T)", solver="cp-sat", timeout_ms=30000, threads=4,
        free_search=True, d_flags="PRUNING_LEVEL_OPT=2;", workers=5,
    )
    df_highs = run_suite_minizinc(
        mzn_bin, all_sorted, os.path.join(RESULTS_DIR, "main_highs_m2.csv"),
        tag="HiGHS-MIP (M2, 1T)", solver="highs", timeout_ms=30000, threads=1,
        free_search=False, d_flags="PRUNING_LEVEL_OPT=2;", workers=10,
    )

    # Also refresh legacy scripts/benchmark_results_*.csv with clean, populated CSVs
    shutil.copyfile(os.path.join(RESULTS_DIR, "main_gecode_m1.csv"), os.path.join(SCRIPT_DIR, "benchmark_results_gecode.csv"))
    shutil.copyfile(os.path.join(RESULTS_DIR, "main_chuffed_m2.csv"), os.path.join(SCRIPT_DIR, "benchmark_results_chuffed.csv"))
    shutil.copyfile(os.path.join(RESULTS_DIR, "main_cpsat4_m2.csv"), os.path.join(SCRIPT_DIR, "benchmark_results_ortools.csv"))

    # ==========================================================================
    # PART 2: STRATIFIED 25-INSTANCE CONTROLLED ABLATION STUDY (20s timeout)
    # Every 4th instance: inst_002, inst_006, ..., inst_098 (N = 4..52)
    # ==========================================================================
    sub_idx = list(range(1, 100, 4))  # 25 instances
    sub_sorted = [all_sorted[i] for i in sub_idx]
    sub_unsorted = [all_unsorted[i] for i in sub_idx]

    ablation_specs = [
        # (filename, tag, solver, files_list, free_s, d_flags)
        ("abl_gecode_unsorted_m0.csv", "Gecode: Unsorted + M0", "gecode", sub_unsorted, False, "PRUNING_LEVEL_OPT=0;"),
        ("abl_gecode_sorted_noprune.csv", "Gecode: Sorted + NoPrune", "gecode", sub_sorted, False, "PRUNING_LEVEL_OPT=-1;"),
        ("abl_gecode_sorted_m0.csv", "Gecode: Sorted + M0", "gecode", sub_sorted, False, "PRUNING_LEVEL_OPT=0;"),
        ("abl_gecode_sorted_m1_nosym.csv", "Gecode: Sorted + M1 (NoSym)", "gecode", sub_sorted, False, "PRUNING_LEVEL_OPT=1;SYMMETRY_BREAKING_OPT=false;"),
        ("abl_gecode_sorted_m1_io.csv", "Gecode: Sorted + M1 (InputOrd)", "gecode", sub_sorted, False, "PRUNING_LEVEL_OPT=1;CUSTOM_SEARCH_OPT=false;"),
        ("abl_gecode_sorted_m1.csv", "Gecode: Sorted + M1 (Full)", "gecode", sub_sorted, False, "PRUNING_LEVEL_OPT=1;"),
        ("abl_gecode_sorted_m2.csv", "Gecode: Sorted + M2", "gecode", sub_sorted, False, "PRUNING_LEVEL_OPT=2;"),
        ("abl_cpsat_unsorted_m0.csv", "CP-SAT(1T): Unsorted + M0", "cp-sat", sub_unsorted, True, "PRUNING_LEVEL_OPT=0;"),
        ("abl_cpsat_sorted_noprune.csv", "CP-SAT(1T): Sorted + NoPrune", "cp-sat", sub_sorted, True, "PRUNING_LEVEL_OPT=-1;"),
        ("abl_cpsat_sorted_m0.csv", "CP-SAT(1T): Sorted + M0", "cp-sat", sub_sorted, True, "PRUNING_LEVEL_OPT=0;"),
        ("abl_cpsat_sorted_m2_nosym.csv", "CP-SAT(1T): Sorted + M2 (NoSym)", "cp-sat", sub_sorted, True, "PRUNING_LEVEL_OPT=2;SYMMETRY_BREAKING_OPT=false;"),
        ("abl_cpsat_sorted_m2_fixeds.csv", "CP-SAT(1T): Sorted + M2 (FixedSearch)", "cp-sat", sub_sorted, False, "PRUNING_LEVEL_OPT=2;"),
        ("abl_cpsat_sorted_m1.csv", "CP-SAT(1T): Sorted + M1", "cp-sat", sub_sorted, True, "PRUNING_LEVEL_OPT=1;"),
        ("abl_cpsat_sorted_m2.csv", "CP-SAT(1T): Sorted + M2 (Full)", "cp-sat", sub_sorted, True, "PRUNING_LEVEL_OPT=2;"),
    ]

    abl_frames = []
    for fname, tag, slv, flist, fs, dflg in ablation_specs:
        df_a = run_suite_minizinc(
            mzn_bin, flist, os.path.join(RESULTS_DIR, fname),
            tag=tag, solver=slv, timeout_ms=20000, threads=1,
            free_search=fs, d_flags=dflg, workers=13,
        )
        abl_frames.append(df_a)
    pd.concat(abl_frames, ignore_index=True).to_csv(os.path.join(RESULTS_DIR, "ablation_summary_raw.csv"), index=False)

    # ==========================================================================
    # PART 3: CASE STUDY DEEP-DIVE (inst_057.dzn, N=32, K=6)
    # ==========================================================================
    run_case_study(mzn_bin, os.path.join(RESULTS_DIR, "case_study_inst057.json"))

    print(f"\nALL EXPERIMENTS COMPLETED SUCCESSFULLY in {(time.time()-t_global)/60.0:.2f} minutes!", flush=True)
