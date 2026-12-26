"""Two-Stage Hybrid Exact-Metaheuristic Solver (ALNS + CP-SAT Cutoff Bounding + Exact CP-LNS Polishing)."""
import math
import os
import random
import re
import subprocess
import tempfile
import time
from typing import Dict, List, Optional, Tuple

import alns_baseline
import verifier

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
BASE_MODEL = os.path.join(PROJECT_ROOT, "ACS.mzn")


def solve_hybrid(
    mzn_bin: str,
    filepath: str,
    total_budget_s: float = 30.0,
    alns_init_s: float = 3.0,
    exact_stage_s: float = 17.0,
    threads: int = 4,
    seed: int = 42,
) -> Dict:
    t_start = time.time()
    inst = verifier.load_dzn(filepath)
    taxi_dist = inst.exclusive_taxi_distance()
    direct_dist = inst.direct_passenger_distance()
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    # Compute distance matrix GCD (100m on Parma) for exact strict-improvement cutoff
    gcd_val = 0
    for row in inst.real_dist:
        for val in row:
            if val > 0:
                gcd_val = math.gcd(gcd_val, val)
    step_unit = max(1, gcd_val)

    # --------------------------------------------------------------------------
    # STAGE 1: Fast Regret-2 + Shaw/Random ALNS Initialization
    # --------------------------------------------------------------------------
    _, best_obj, _, best_sol = alns_baseline.solve_alns(inst, time_limit_s=alns_init_s, seed=seed)
    assert best_obj is not None and best_sol is not None, f"ALNS init failed on {inst.name}"
    best_nxt, best_arr, best_veh, best_ld = best_sol
    init_alns_obj = best_obj

    status = "TIMEOUT(SAT)"
    best_bound: Optional[float] = None
    cplans_improvements = 0

    # --------------------------------------------------------------------------
    # STAGE 2A: Global Exact CP-SAT Bounding & Strict-Improvement Search (M2)
    # --------------------------------------------------------------------------
    eff_exact_s = exact_stage_s if exact_stage_s > 0 else (20.0 if inst.N <= 24 else 4.0)
    rem_after_s1 = max(1.0, total_budget_s - (time.time() - t_start))
    s2a_ms = int(min(eff_exact_s, rem_after_s1) * 1000)

    if s2a_ms >= 1500:
        cutoff = best_obj - step_unit
        cmd = [
            mzn_bin, "--solver", "cp-sat", "-i", "-f", "--statistics",
            "--time-limit", str(s2a_ms), "-p", str(threads),
            "-D", f"PRUNING_LEVEL_OPT=2;UB_CUTOFF_OPT={cutoff};",
            BASE_MODEL, filepath,
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=flags)
        try:
            out, _ = proc.communicate(timeout=(s2a_ms / 1000.0) + 5.0)
        except subprocess.TimeoutExpired:
            if os.name == "nt":
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=flags)
            else:
                proc.kill()
            out, _ = proc.communicate()

        objs = [int(x) for x in re.findall(r"Total Distance:\s*(\d+)m", out)]
        bnds = [float(x) for x in re.findall(r"%%%mzn-stat:\s*objectiveBound=([0-9.-]+)", out)]
        is_unsat = "=====UNSATISFIABLE=====" in out
        is_opt = bool(re.search(r"^==========\s*$", out, re.M))

        if objs:
            nxt_c = [int(x) for x in re.findall(r"next = \[(.*?)\];", out)[-1].split(",")]
            arr_c = [int(x) for x in re.findall(r"arrival = \[(.*?)\];", out)[-1].split(",")]
            veh_c = [int(x) for x in re.findall(r"vehicle = \[(.*?)\];", out)[-1].split(",")]
            ld_c = [int(x) for x in re.findall(r"load = \[(.*?)\];", out)[-1].split(",")]
            ok, errs, exact_c = verifier.verify_solution(inst, nxt_c, arr_c, veh_c, ld_c, objs[-1])
            if ok and exact_c < best_obj:
                best_obj = exact_c
                best_nxt, best_arr, best_veh, best_ld = nxt_c, arr_c, veh_c, ld_c

        if is_unsat or (is_opt and objs):
            # Mathematically certified global optimum!
            status = "OPTIMAL"
            best_bound = float(best_obj)
        elif bnds:
            # Valid global dual bound: min(UB_before_cutoff, CP-SAT objectiveBound)
            cand_lb = max(0.0, min(float(init_alns_obj), bnds[-1]))
            if cand_lb > 0:
                best_bound = cand_lb

    # --------------------------------------------------------------------------
    # STAGE 2B: Exact Multi-Vehicle Subproblem CP-LNS Polishing (Shaw 1998 + CP-SAT)
    # --------------------------------------------------------------------------
    rng = random.Random(seed + 100)
    if status != "OPTIMAL" and inst.K >= 2:
        k_sub = min(3, inst.K)
        iter_idx = 0
        while (time.time() - t_start) < total_budget_s - 1.8:
            rem_s = total_budget_s - (time.time() - t_start)
            sub_ms = int(min(2.4, rem_s - 0.3) * 1000)
            if sub_ms < 1000:
                break

            # Choose k_sub vehicles to unlock and re-optimize jointly via CP-SAT
            all_vehs = list(range(1, inst.K + 1))
            free_vehs = set(rng.sample(all_vehs, k_sub))

            # Fix `next[i]` ONLY for events currently served by locked vehicles
            # (disable global value_precede_chain on partial subproblem so vehicle IDs stay valid)
            fixed_cons = []
            n_trip = inst.n_trip
            for ev_0 in range(n_trip + inst.K):
                v_assigned = best_veh[ev_0]
                if v_assigned not in free_vehs:
                    fixed_cons.append(f"constraint next[{ev_0 + 1}] = {best_nxt[ev_0]};")

            cutoff_sub = best_obj - step_unit
            with tempfile.NamedTemporaryFile("w", suffix=".mzn", delete=False, encoding="utf-8") as tf:
                tf.write(f'include "{BASE_MODEL.replace(chr(92), "/")}";\n')
                tf.write("\n".join(fixed_cons) + "\n")
                tmp_mzn = tf.name

            try:
                cmd_sub = [
                    mzn_bin, "--solver", "cp-sat", "-i", "-f",
                    "--time-limit", str(sub_ms), "-p", str(threads),
                    "-D", f"PRUNING_LEVEL_OPT=2;SYMMETRY_BREAKING_OPT=false;UB_CUTOFF_OPT={cutoff_sub};",
                    tmp_mzn, filepath,
                ]
                proc = subprocess.Popen(cmd_sub, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, creationflags=flags)
                try:
                    out_s, _ = proc.communicate(timeout=(sub_ms / 1000.0) + 3.0)
                except subprocess.TimeoutExpired:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=flags)
                    else:
                        proc.kill()
                    out_s, _ = proc.communicate()

                objs_s = [int(x) for x in re.findall(r"Total Distance:\s*(\d+)m", out_s)]
                if objs_s and objs_s[-1] < best_obj:
                    nxt_s = [int(x) for x in re.findall(r"next = \[(.*?)\];", out_s)[-1].split(",")]
                    arr_s = [int(x) for x in re.findall(r"arrival = \[(.*?)\];", out_s)[-1].split(",")]
                    veh_s = [int(x) for x in re.findall(r"vehicle = \[(.*?)\];", out_s)[-1].split(",")]
                    ld_s = [int(x) for x in re.findall(r"load = \[(.*?)\];", out_s)[-1].split(",")]
                    ok_s, _, exact_s = verifier.verify_solution(inst, nxt_s, arr_s, veh_s, ld_s, objs_s[-1])
                    if ok_s and exact_s < best_obj:
                        best_obj = exact_s
                        best_nxt, best_arr, best_veh, best_ld = nxt_s, arr_s, veh_s, ld_s
                        cplans_improvements += 1
                        if best_bound is not None and best_obj <= best_bound + 1e-6:
                            status = "OPTIMAL"
                            best_bound = float(best_obj)
                            break
            finally:
                if os.path.exists(tmp_mzn):
                    try:
                        os.remove(tmp_mzn)
                    except OSError:
                        pass
            iter_idx += 1

    wall_time = round(time.time() - t_start, 3)
    ok_final, errs_f, _ = verifier.verify_solution(inst, best_nxt, best_arr, best_veh, best_ld, best_obj)
    if not ok_final:
        raise RuntimeError(f"Hybrid verification failed on {inst.name}: {errs_f[:3]}")

    dual_gap_pct = (
        round(100.0 * (best_obj - best_bound) / best_obj, 2)
        if (best_bound is not None and best_bound > 0)
        else (0.0 if status == "OPTIMAL" else None)
    )

    return {
        "Instance": inst.name,
        "Config": "Hybrid ALNS+CP-SAT (M2, 4T)",
        "Solver": "hybrid-alns-cpsat",
        "Users": inst.N,
        "Cars": inst.K,
        "Status": status,
        "Time": min(wall_time, total_budget_s),
        "WallTime": wall_time,
        "Objective": best_obj,
        "InitAlnsObj": init_alns_obj,
        "CpLnsImprovements": cplans_improvements,
        "BestBound": best_bound,
        "DualGapPct": dual_gap_pct,
        "TaxiBaseline": taxi_dist,
        "DirectDistance": direct_dist,
        "SavingsPct": round(100.0 * (taxi_dist - best_obj) / taxi_dist, 2),
        "SharingFactor": round(direct_dist / best_obj, 3),
        "Verified": ok_final,
    }
