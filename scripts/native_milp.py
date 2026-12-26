"""Direct compact 2-index arc-based MILP formulation (Furtado et al., 2017) solved natively with HiGHS via scipy.optimize.milp."""
import time
from typing import Dict, List, Optional, Set, Tuple

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

import verifier


def floyd_warshall(mat: List[List[int]]) -> List[List[int]]:
    n = len(mat)
    sp = [list(r) for r in mat]
    for k in range(n):
        for a in range(n):
            for b in range(n):
                if sp[a][k] + sp[k][b] < sp[a][b]:
                    sp[a][b] = sp[a][k] + sp[k][b]
    return sp


def build_candidate_arcs(inst: verifier.DarpInstance, pruning_level: int = 2) -> List[Tuple[int, int]]:
    """Return list of allowed 0-based physical arcs (i, j) for i in TotalTrip union STARTS, j in TotalTrip union ENDS."""
    N, K = inst.N, inst.K
    n_trip = 4 * N
    V = n_trip + 2 * K
    sp = floyd_warshall(inst.real_time)

    out_pick = set(range(0, N))
    out_drop = set(range(N, 2 * N))
    ret_pick = set(range(2 * N, 3 * N))
    ret_drop = set(range(3 * N, 4 * N))
    pickups = out_pick | ret_pick
    dropoffs = out_drop | ret_drop
    starts = set(range(n_trip, n_trip + K))
    ends = set(range(n_trip + K, n_trip + 2 * K))
    total_trip = set(range(0, n_trip))

    def max_ride(p: int) -> int:
        return inst.travel_time(p, p + N) * 2 + 30

    def same_user_back(i: int, j: int) -> bool:
        if i in out_drop:
            return j == i - N
        if i in ret_pick:
            return j in (i - 2 * N, i - N)
        if i in ret_drop:
            return j in (i - 3 * N, i - 2 * N, i - N)
        return False

    arcs: List[Tuple[int, int]] = []
    for i in range(n_trip + K):
        for j in range(V):
            if i == j or j in starts:
                continue
            if pruning_level < 0:
                arcs.append((i, j))
                continue

            # M0
            if j in ends:
                ok0 = True
            else:
                t_ij = inst.travel_time(i, j)
                arr0 = inst.early_time[i] + inst.service[i] + t_ij
                ok0 = arr0 <= inst.late_time[j]
                if ok0 and j in out_pick:
                    ok0 = max(arr0, inst.early_time[j]) + inst.service[j] + inst.travel_time(j, j + N) <= inst.late_time[j + N]
            if not ok0:
                continue
            if pruning_level == 0:
                arcs.append((i, j))
                continue

            # M1
            if j not in ends:
                if i in total_trip and j in total_trip and same_user_back(i, j):
                    continue
                if j in ret_pick:
                    t_ij = inst.travel_time(i, j)
                    arr_j = max(inst.early_time[j], inst.early_time[i] + inst.service[i] + t_ij)
                    if arr_j + inst.service[j] + inst.travel_time(j, j + N) > inst.late_time[j + N]:
                        continue
            if pruning_level == 1:
                arcs.append((i, j))
                continue

            # M2
            if i in starts and j in dropoffs:
                continue
            if i in starts and j in ends:
                if j == i + K:
                    arcs.append((i, j))
                continue
            if i in pickups and j in ends:
                continue
            if j in ends:
                if inst.early_time[i] + inst.service[i] + inst.travel_time(i, j) <= inst.late_time[j]:
                    arcs.append((i, j))
                continue

            t_ij = inst.travel_time(i, j)
            arr_j = max(inst.early_time[j], inst.early_time[i] + inst.service[i] + t_ij)

            if i in pickups and j != i + N:
                d = i + N
                sp_jd = sp[inst.node_location[j] - 1][inst.node_location[d] - 1]
                min_ride_j = max(inst.early_time[j] - inst.late_time[i] - inst.service[i], t_ij) + inst.service[j] + sp_jd
                if arr_j + inst.service[j] + sp_jd > inst.late_time[d] or min_ride_j > max_ride(i):
                    continue

            if i in total_trip and j in dropoffs and i != j - N:
                p = j - N
                sp_pi = sp[inst.node_location[p] - 1][inst.node_location[i] - 1]
                if inst.early_time[p] + inst.service[p] + sp_pi > inst.late_time[i]:
                    continue
                min_arr_i_e = max(inst.early_time[i], inst.early_time[p] + inst.service[p] + sp_pi)
                if min_arr_i_e + inst.service[i] + t_ij > inst.late_time[j]:
                    continue
                min_arr_i_l = max(inst.early_time[i], inst.late_time[p] + inst.service[p] + sp_pi)
                min_arr_j_l = max(inst.early_time[j], min_arr_i_l + inst.service[i] + t_ij)
                if min_arr_j_l - inst.late_time[p] - inst.service[p] > max_ride(p):
                    continue

            arcs.append((i, j))
    return arcs


def solve_native_milp(
    inst: verifier.DarpInstance, pruning_level: int = 2, time_limit_s: float = 30.0
) -> Dict:
    """Solve HS-ADARP using compact 2-index arc-based MILP via native HiGHS."""
    t0 = time.time()
    N, K, C = inst.N, inst.K, inst.C
    n_trip = 4 * N
    V = n_trip + 2 * K

    arcs = build_candidate_arcs(inst, pruning_level=pruning_level)
    A = len(arcs)

    # Variable layout:
    # 0 .. A-1         : x_a in {0, 1}
    # A .. A+V-1       : tau_i (integer arrival time in [e_i, l_i])
    # A+V .. A+2V-1    : Q_i (load in [max(0, q_i), min(C, C+q_i)])
    # A+2V .. A+3V-1   : v_i (vehicle index in [1, K])
    # A+3V .. A+4V-1   : pi_i (strict visit position in [0, V] eliminating zero-time subtours)
    n_vars = A + 4 * V
    c = np.zeros(n_vars, dtype=float)
    lb = np.zeros(n_vars, dtype=float)
    ub = np.zeros(n_vars, dtype=float)
    integrality = np.zeros(n_vars, dtype=int)

    out_arcs: Dict[int, List[int]] = {i: [] for i in range(V)}
    in_arcs: Dict[int, List[int]] = {i: [] for i in range(V)}
    arc_lookup: Dict[Tuple[int, int], int] = {}

    for a_idx, (i, j) in enumerate(arcs):
        c[a_idx] = float(inst.dist(i, j))
        lb[a_idx] = 0.0
        ub[a_idx] = 1.0
        integrality[a_idx] = 1
        out_arcs[i].append(a_idx)
        in_arcs[j].append(a_idx)
        arc_lookup[(i, j)] = a_idx

    off_tau = A
    off_q = A + V
    off_v = A + 2 * V
    off_pi = A + 3 * V

    for i in range(V):
        lb[off_tau + i] = float(inst.early_time[i])
        ub[off_tau + i] = float(inst.late_time[i])
        integrality[off_tau + i] = 1

        if i >= n_trip:
            lb[off_q + i] = 0.0
            ub[off_q + i] = 0.0
        else:
            qi = inst.demand[i]
            lb[off_q + i] = float(max(0, qi))
            ub[off_q + i] = float(min(C, C + qi))
        integrality[off_q + i] = 0

        if n_trip <= i < n_trip + K:
            k_id = float(i - n_trip + 1)
            lb[off_v + i] = k_id
            ub[off_v + i] = k_id
            lb[off_pi + i] = 0.0
            ub[off_pi + i] = 0.0
        elif n_trip + K <= i < V:
            k_id = float(i - (n_trip + K) + 1)
            lb[off_v + i] = k_id
            ub[off_v + i] = k_id
            lb[off_pi + i] = 1.0
            ub[off_pi + i] = float(V)
        else:
            lb[off_v + i] = 1.0
            ub[off_v + i] = float(K)
            lb[off_pi + i] = 1.0
            ub[off_pi + i] = float(V - 1)
        integrality[off_v + i] = 0
        integrality[off_pi + i] = 0

    # Symmetry breaking: Event 0 (User 1 outbound pickup) uses Vehicle 1
    lb[off_v + 0] = 1.0
    ub[off_v + 0] = 1.0

    # Build sparse constraint rows
    rows_idx: List[List[int]] = []
    rows_val: List[List[float]] = []
    lhs_list: List[float] = []
    rhs_list: List[float] = []

    def add_row(cols: List[int], vals: List[float], lo: float, hi: float):
        rows_idx.append(cols)
        rows_val.append(vals)
        lhs_list.append(lo)
        rhs_list.append(hi)

    # 1. Out-degree = 1 for TotalTrip union STARTS
    for i in range(n_trip + K):
        add_row(out_arcs[i], [1.0] * len(out_arcs[i]), 1.0, 1.0)

    # 2. In-degree = 1 for TotalTrip union ENDS
    for j in list(range(n_trip)) + list(range(n_trip + K, V)):
        add_row(in_arcs[j], [1.0] * len(in_arcs[j]), 1.0, 1.0)

    # 3. Pairing: same vehicle for (p, p+N) + precedence & max ride time
    for u in range(N):
        for p in (u, 2 * N + u):
            d = p + N
            add_row([off_v + p, off_v + d], [1.0, -1.0], 0.0, 0.0)
            t_pd = inst.travel_time(p, d)
            sp = inst.service[p]
            r_max = 2 * t_pd + 30
            add_row([off_tau + d, off_tau + p], [1.0, -1.0], float(sp + t_pd), float(sp + r_max))
        # Strict activity separation: tau_{2N+u} - tau_{N+u} >= 1
        add_row([off_tau + 2 * N + u, off_tau + N + u], [1.0, -1.0], 1.0, np.inf)

    # 4. Per-arc propagation of time, load, and vehicle index
    for a_idx, (i, j) in enumerate(arcs):
        # Time: tau_j - tau_i + M_t * x_a >= s_i + t_ij + M_t  <=> tau_j - tau_i >= s_i + t_ij - M_t(1 - x_a)
        req_dt = inst.service[i] + inst.travel_time(i, j)
        m_t = max(0, inst.late_time[i] + req_dt - inst.early_time[j])
        add_row([off_tau + j, off_tau + i, a_idx], [1.0, -1.0, -float(m_t)], float(req_dt - m_t), np.inf)

        # Exact load equality along active arc:
        # Q_j - Q_i >= q_j - M_q1 * (1 - x_a)  and  Q_j - Q_i <= q_j + M_q2 * (1 - x_a)
        qj = inst.demand[j]
        m_q1 = float(C + abs(qj))
        add_row([off_q + j, off_q + i, a_idx], [1.0, -1.0, -m_q1], float(qj) - m_q1, np.inf)
        add_row([off_q + j, off_q + i, a_idx], [1.0, -1.0, m_q1], -np.inf, float(qj) + m_q1)

        # Strict MTZ visit-position step (eliminates zero-travel-time subtours at identical locations):
        # pi_j - pi_i >= 1 - V * (1 - x_a)  <=>  pi_j - pi_i - V * x_a >= 1 - V
        vf = float(V)
        add_row([off_pi + j, off_pi + i, a_idx], [1.0, -1.0, -vf], 1.0 - vf, np.inf)
        #Also pairing order: pi_{p+N} - pi_p >= 1 handled below

        # Vehicle propagation: -K(1 - x_a) <= v_j - v_i <= K(1 - x_a)
        kf = float(K - 1)
        if kf > 0:
            add_row([off_v + j, off_v + i, a_idx], [1.0, -1.0, -kf], -kf, np.inf)
            add_row([off_v + j, off_v + i, a_idx], [1.0, -1.0, kf], -np.inf, kf)

    # 5. Idle-vehicle ordering symmetry breaking: x_{S_k, E_k} - x_{S_{k+1}, E_{k+1}} <= 0
    for k in range(K - 1):
        sk, ek = n_trip + k, n_trip + K + k
        sk1, ek1 = n_trip + k + 1, n_trip + K + k + 1
        if (sk, ek) in arc_lookup and (sk1, ek1) in arc_lookup:
            add_row([arc_lookup[(sk, ek)], arc_lookup[(sk1, ek1)]], [1.0, -1.0], -np.inf, 0.0)

    m_rows = len(rows_idx)
    mat = lil_matrix((m_rows, n_vars), dtype=float)
    for r_i, (cols, vals) in enumerate(zip(rows_idx, rows_val)):
        for col, val in zip(cols, vals):
            mat[r_i, col] += val
    csc = mat.tocsc()

    res = milp(
        c=c,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(csc, lhs_list, rhs_list),
        options={"time_limit": time_limit_s, "mip_rel_gap": 0.0},
    )
    dt = round(time.time() - t0, 3)

    taxi_dist = inst.exclusive_taxi_distance()
    direct_dist = inst.direct_passenger_distance()

    if res.x is None:
        st = "UNSAT" if res.status == 2 else "TIMEOUT(UNK)"
        return {
            "Instance": inst.name,
            "Config": f"Native-MILP (M{pruning_level})",
            "Solver": f"native-milp-m{pruning_level}",
            "Users": N,
            "Cars": K,
            "Status": st,
            "Time": min(dt, time_limit_s),
            "WallTime": dt,
            "Objective": None,
            "BestBound": None,
            "MipGapPct": None,
            "ActiveArcs": A,
            "TaxiBaseline": taxi_dist,
            "DirectDistance": direct_dist,
            "SavingsPct": None,
            "SharingFactor": None,
            "Verified": None,
        }

    x_sol = res.x[:A]
    tau_sol = [int(round(v)) for v in res.x[off_tau:off_tau + V]]
    q_sol = [int(round(v)) for v in res.x[off_q:off_q + V]]
    v_sol = [int(round(v)) for v in res.x[off_v:off_v + V]]

    next_1b = [0] * V
    for a_idx, (i, j) in enumerate(arcs):
        if x_sol[a_idx] > 0.5:
            next_1b[i] = j + 1
    for k in range(K):
        end_k = n_trip + K + k
        next_1b[end_k] = n_trip + ((k + 1) % K) + 1

    best_obj = int(round(res.fun))
    ok, errs, exact_obj = verifier.verify_solution(inst, next_1b, tau_sol, v_sol, q_sol, best_obj)
    if not ok:
        raise RuntimeError(f"Native MILP verification failed on {inst.name}: {errs[:3]}")

    is_opt = (res.status == 0)
    mip_gap = getattr(res, "mip_gap", None)
    best_bound = float(best_obj) if is_opt else (best_obj / (1.0 + mip_gap) if (mip_gap is not None and np.isfinite(mip_gap)) else None)

    return {
        "Instance": inst.name,
        "Config": f"Native-MILP (M{pruning_level})",
        "Solver": f"native-milp-m{pruning_level}",
        "Users": N,
        "Cars": K,
        "Status": "OPTIMAL" if is_opt else "TIMEOUT(SAT)",
        "Time": min(dt, time_limit_s),
        "WallTime": dt,
        "Objective": exact_obj,
        "BestBound": round(best_bound, 1) if best_bound is not None else None,
        "MipGapPct": round(100.0 * mip_gap, 2) if (mip_gap is not None and np.isfinite(mip_gap)) else (0.0 if is_opt else None),
        "ActiveArcs": A,
        "TaxiBaseline": taxi_dist,
        "DirectDistance": direct_dist,
        "SavingsPct": round(100.0 * (taxi_dist - exact_obj) / taxi_dist, 2),
        "SharingFactor": round(direct_dist / exact_obj, 3),
        "Verified": ok,
    }
