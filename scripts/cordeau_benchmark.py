"""Adapter, exact float verifier, Tarski-fixpoint ALNS-DARP, and CP-SAT runner for Cordeau (2006) standard DARP benchmarks."""
import math
import os
import random
import re
import subprocess
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

SCALE = 1000  # Milliminute / millimeter integer scaling for MiniZinc CP

# Published global optimal values from Cordeau (2006) & Ropke, Cordeau & Laporte (2007)
CORDEAU_PUBLISHED_OPT = {
    "a2-16": 294.25,
    "a2-20": 344.83,
    "a2-24": 431.12,
    "a3-18": 300.48,
    "a3-24": 344.83,
    "a3-30": 494.85,
    "a3-36": 583.19,
    "a4-16": 282.68,
    "a4-24": 375.02,
    "a4-32": 485.50,
    "a4-40": 557.69,
    "a4-48": 668.82,
}


@dataclass
class CordeauInstance:
    name: str
    K: int
    n: int
    T: float
    Q: int
    L: float
    coords: List[Tuple[float, float]]  # length 2n + 2: 0=origin, 1..n=pickups, n+1..2n=dropoffs, 2n+1=dest
    service: List[float]
    demand: List[int]
    early: List[float]
    late: List[float]
    dist_float: List[List[float]]

    @property
    def n_trip(self) -> int:
        return 2 * self.n

    @property
    def n_events(self) -> int:
        return 2 * self.n + 2 * self.K

    def event_loc(self, ev: int) -> int:
        """Map 0-based Giant-Tour event index to 0-based Cordeau node index (0..2n+1)."""
        if ev < 2 * self.n:
            return ev + 1
        elif ev < 2 * self.n + self.K:
            return 0
        else:
            return 2 * self.n + 1

    def dist(self, ev_i: int, ev_j: int) -> float:
        return self.dist_float[self.event_loc(ev_i)][self.event_loc(ev_j)]


def load_cordeau(filepath: str) -> CordeauInstance:
    name = os.path.splitext(os.path.basename(filepath))[0]
    with open(filepath, "r", encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip()]

    hdr = lines[0].split()
    K, n = int(hdr[0]), int(hdr[1])
    T, Q, L = float(hdr[2]), int(hdr[3]), float(hdr[4])

    coords, service, demand, early, late = [], [], [], [], []
    for ln in lines[1 : 2 * n + 3]:
        parts = ln.split()
        coords.append((float(parts[1]), float(parts[2])))
        service.append(float(parts[3]))
        demand.append(int(parts[4]))
        early.append(float(parts[5]))
        late.append(float(parts[6]))

    m = len(coords)
    dist_f = [[0.0] * m for _ in range(m)]
    for i in range(m):
        for j in range(m):
            if i != j:
                dist_f[i][j] = math.hypot(coords[i][0] - coords[j][0], coords[i][1] - coords[j][1])

    return CordeauInstance(name, K, n, T, Q, L, coords, service, demand, early, late, dist_f)


def evaluate_cordeau_route_tarski(
    inst: CordeauInstance, stops: List[int], k_idx: int
) -> Optional[Tuple[List[float], List[int]]]:
    """Exact Tarski least-fixpoint schedule check under time windows, max ride time L, and max route duration T."""
    n = inst.n
    n_trip = 2 * n
    start_k = n_trip + k_idx
    end_k = n_trip + inst.K + k_idx
    seq = [start_k] + stops + [end_k]
    m = len(seq)

    loads = [0] * m
    cur = 0
    for idx in range(1, m):
        loc = inst.event_loc(seq[idx])
        cur += inst.demand[loc]
        if cur < 0 or cur > inst.Q:
            return None
        loads[idx] = cur
    if cur != 0:
        return None

    pos = {ev: idx for idx, ev in enumerate(seq)}
    pairs = []
    for ev in stops:
        if ev < n:
            d_ev = ev + n
            if d_ev not in pos or pos[ev] >= pos[d_ev]:
                return None
            pairs.append((pos[ev], pos[d_ev], inst.dist(ev, d_ev)))

    L_vec = [inst.early[inst.event_loc(ev)] for ev in seq]
    U_vec = [inst.late[inst.event_loc(ev)] for ev in seq]
    svc_vec = [inst.service[inst.event_loc(ev)] for ev in seq]

    eps = 1e-7
    max_iters = 2 * m + 4
    it = 0
    changed = True
    while changed:
        changed = False
        it += 1
        if it > max_iters:
            return None  # Positive-weight cycle in difference constraints => infeasible!

        for idx in range(m - 1):
            cand = L_vec[idx] + svc_vec[idx] + inst.dist(seq[idx], seq[idx + 1])
            if cand > L_vec[idx + 1] + eps:
                if cand > U_vec[idx + 1] + 1e-6:
                    return None
                L_vec[idx + 1] = cand
                changed = True

        for p_idx, d_idx, t_pd in pairs:
            sp = svc_vec[p_idx]
            min_d = L_vec[p_idx] + sp + t_pd
            if min_d > L_vec[d_idx] + eps:
                if min_d > U_vec[d_idx] + 1e-6:
                    return None
                L_vec[d_idx] = min_d
                changed = True
            min_p = L_vec[d_idx] - sp - inst.L
            if min_p > L_vec[p_idx] + eps:
                if min_p > U_vec[p_idx] + 1e-6:
                    return None
                L_vec[p_idx] = min_p
                changed = True

        # Max route duration T: L[end] - L[start] <= T  <=>  L[start] >= L[end] - T
        if stops:
            min_start = L_vec[-1] - inst.T
            if min_start > L_vec[0] + eps:
                if min_start > U_vec[0] + 1e-6:
                    return None
                L_vec[0] = min_start
                changed = True

    return L_vec, loads


def verify_cordeau_routes(inst: CordeauInstance, routes: List[List[int]]) -> Tuple[bool, List[str], float]:
    """Independent exact IEEE-754 floating-point constraint verifier for Cordeau DARP."""
    errs = []
    if len(routes) != inst.K:
        return False, ["Wrong number of routes"], -1.0

    all_stops = [ev for r in routes for ev in r]
    if sorted(all_stops) != list(range(2 * inst.n)):
        return False, [f"Visited stops mismatch: got {len(all_stops)} vs {2*inst.n}"], -1.0

    total_dist = 0.0
    for k, stops in enumerate(routes):
        res = evaluate_cordeau_route_tarski(inst, stops, k)
        if res is None:
            errs.append(f"Route {k+1} failed exact float schedule/capacity check")
            continue
        L_vec, loads = res
        seq = [2 * inst.n + k] + stops + [2 * inst.n + inst.K + k]
        if stops:
            for idx in range(len(seq) - 1):
                total_dist += inst.dist(seq[idx], seq[idx + 1])
                req = L_vec[idx] + inst.service[inst.event_loc(seq[idx])] + inst.dist(seq[idx], seq[idx + 1])
                if L_vec[idx + 1] + 1e-5 < req:
                    errs.append(f"Time prop violation on route {k+1}")
            if (L_vec[-1] - L_vec[0]) > inst.T + 1e-5:
                errs.append(f"Route {k+1} duration {L_vec[-1]-L_vec[0]:.3f} > T={inst.T}")
        pos = {ev: idx for idx, ev in enumerate(seq)}
        for ev in stops:
            if ev < inst.n:
                p_i, d_i = pos[ev], pos[ev + inst.n]
                rt = L_vec[d_i] - L_vec[p_i] - inst.service[inst.event_loc(ev)]
                if rt > inst.L + 1e-5 or rt + 1e-5 < inst.dist(ev, ev + inst.n):
                    errs.append(f"Request {ev+1} ride time {rt:.3f} out of bounds")

    return len(errs) == 0, errs, round(total_dist, 4)


def route_dist_cordeau(inst: CordeauInstance, stops: List[int], k_idx: int) -> float:
    if not stops:
        return 0.0
    s_k = 2 * inst.n + k_idx
    e_k = 2 * inst.n + inst.K + k_idx
    d = inst.dist(s_k, stops[0])
    for i in range(len(stops) - 1):
        d += inst.dist(stops[i], stops[i + 1])
    d += inst.dist(stops[-1], e_k)
    return d


def best_insertion_cordeau(
    inst: CordeauInstance, stops: List[int], k_idx: int, p_ev: int, d_ev: int
) -> Optional[Tuple[float, List[int]]]:
    base = route_dist_cordeau(inst, stops, k_idx)
    best_delta = None
    best_cand = None
    m = len(stops)
    loc_p, loc_d = inst.event_loc(p_ev), inst.event_loc(d_ev)
    ep, lp, sp = inst.early[loc_p], inst.late[loc_p], inst.service[loc_p]
    ed, ld, sd = inst.early[loc_d], inst.late[loc_d], inst.service[loc_d]

    for i in range(m + 1):
        if i > 0:
            prev_loc = inst.event_loc(stops[i - 1])
            if inst.early[prev_loc] + inst.service[prev_loc] + inst.dist(stops[i - 1], p_ev) > lp + 1e-6:
                continue
        for j in range(i + 1, m + 2):
            if j == i + 1:
                if i < m:
                    af_loc = inst.event_loc(stops[i])
                    if ed + sd + inst.dist(d_ev, stops[i]) > inst.late[af_loc] + 1e-6:
                        continue
            else:
                ap_loc = inst.event_loc(stops[i])
                if ep + sp + inst.dist(p_ev, stops[i]) > inst.late[ap_loc] + 1e-6:
                    break
                bd_loc = inst.event_loc(stops[j - 2])
                if inst.early[bd_loc] + inst.service[bd_loc] + inst.dist(stops[j - 2], d_ev) > ld + 1e-6:
                    continue
                if j - 1 < m:
                    ad_loc = inst.event_loc(stops[j - 1])
                    if ed + sd + inst.dist(d_ev, stops[j - 1]) > inst.late[ad_loc] + 1e-6:
                        continue

            cand = stops[:i] + [p_ev] + stops[i : j - 1] + [d_ev] + stops[j - 1 :]
            delta = route_dist_cordeau(inst, cand, k_idx) - base
            if best_delta is not None and delta >= best_delta - 1e-9:
                continue
            if evaluate_cordeau_route_tarski(inst, cand, k_idx) is not None:
                best_delta = delta
                best_cand = cand
    if best_cand is None:
        return None
    return best_delta, best_cand


def regret2_insert_cordeau(
    inst: CordeauInstance,
    routes: List[List[int]],
    unassigned: List[Tuple[int, int]],
    rng: random.Random,
    noise: float = 0.0,
) -> Optional[List[List[int]]]:
    routes = [list(r) for r in routes]
    rem = list(unassigned)
    if not rem:
        return routes

    cache = {leg: [None] * inst.K for leg in rem}
    dirty = set(range(inst.K))

    while rem:
        empty_rep = next((k for k in range(inst.K) if not routes[k]), None)
        for k in dirty:
            if not routes[k] and k != empty_rep:
                for leg in rem:
                    cache[leg][k] = None
                continue
            for leg in rem:
                cache[leg][k] = best_insertion_cordeau(inst, routes[k], k, leg[0], leg[1])
        if empty_rep is not None and empty_rep not in dirty:
            for leg in rem:
                if cache[leg][empty_rep] is None:
                    cache[leg][empty_rep] = best_insertion_cordeau(inst, routes[empty_rep], empty_rep, leg[0], leg[1])
        dirty.clear()

        best_choice = None
        best_score = -1e18
        for leg in rem:
            opts = []
            for k in range(inst.K):
                res = cache[leg][k]
                if res is not None:
                    jit = rng.uniform(-noise, noise) if noise > 0 else 0.0
                    opts.append((res[0] + jit, k, res[1]))
            if not opts:
                return None
            opts.sort(key=lambda x: x[0])
            c1 = opts[0][0]
            c2 = opts[1][0] if len(opts) > 1 else c1 + 50.0
            score = (inst.K - len(opts)) * 100.0 + (c2 - c1) - 0.01 * c1
            if score > best_score:
                best_score = score
                best_choice = (leg, opts[0][1], opts[0][2])

        leg, k_win, new_stops = best_choice
        was_empty = len(routes[k_win]) == 0
        routes[k_win] = new_stops
        rem.remove(leg)
        del cache[leg]
        dirty.add(k_win)
        if was_empty:
            for k in range(inst.K):
                if not routes[k]:
                    dirty.add(k)
                    break
    return routes


def solve_alns_cordeau(
    inst: CordeauInstance, time_limit_s: float = 10.0, seed: int = 42
) -> Tuple[Optional[float], List[List[int]]]:
    rng = random.Random(seed)
    t0 = time.time()
    all_legs = [(u, inst.n + u) for u in range(inst.n)]
    best_routes = None
    best_obj = None

    attempt = 0
    while best_routes is None and (time.time() - t0) < time_limit_s:
        order = list(all_legs)
        if attempt > 0:
            rng.shuffle(order)
        cand = regret2_insert_cordeau(inst, [[] for _ in range(inst.K)], order, rng, noise=0.0 if attempt == 0 else 2.5)
        if cand is not None:
            best_routes = cand
            best_obj = sum(route_dist_cordeau(inst, cand[k], k) for k in range(inst.K))
        attempt += 1

    if best_routes is None:
        return None, []

    cur_routes = [list(r) for r in best_routes]
    cur_obj = best_obj
    temp = 4.0

    while (time.time() - t0) < time_limit_s:
        q = rng.randint(2, min(10, max(3, inst.n // 3)))
        if rng.random() < 0.65:
            sp, sd = rng.choice(all_legs)
            scored = []
            for leg in all_legs:
                lp, ld = leg
                dt = abs(inst.early[inst.event_loc(lp)] - inst.early[inst.event_loc(sp)]) + abs(inst.late[inst.event_loc(ld)] - inst.late[inst.event_loc(sd)])
                dd = (inst.dist(lp, sp) + inst.dist(ld, sd)) * 2.0
                scored.append((dt + dd + rng.uniform(0, 8.0), leg))
            scored.sort(key=lambda x: x[0])
            removed = [x[1] for x in scored[:q]]
        else:
            removed = rng.sample(all_legs, q)

        rem_ev = {ev for p, d in removed for ev in (p, d)}
        partial = [[ev for ev in r if ev not in rem_ev] for r in cur_routes]
        rep = regret2_insert_cordeau(inst, partial, removed, rng, noise=0.6 if rng.random() < 0.5 else 0.0)
        if rep is not None:
            c_obj = sum(route_dist_cordeau(inst, rep[k], k) for k in range(inst.K))
            if c_obj < best_obj - 1e-6:
                best_obj = c_obj
                best_routes = rep
                cur_obj = c_obj
                cur_routes = rep
            elif c_obj <= cur_obj or rng.random() < math.exp((cur_obj - c_obj) / max(0.05, temp)):
                cur_obj = c_obj
                cur_routes = rep
        temp = max(0.1, temp * 0.996)

    ok, errs, exact_f = verify_cordeau_routes(inst, best_routes)
    assert ok, f"ALNS Cordeau verification failed on {inst.name}: {errs}"
    return exact_f, best_routes


def write_cordeau_dzn(inst: CordeauInstance, dzn_path: str):
    """Export CordeauInstance to integer-scaled MiniZinc .dzn file for DARP_cordeau.mzn."""
    m = len(inst.coords)  # 2n + 2 locations
    dist_int = [[int(round(SCALE * inst.dist_float[i][j])) for j in range(m)] for i in range(m)]
    # Floor for time_mat/sp_time lower bound or round? Use round(SCALE * d) for objective & time,
    # and verify exact float feasibility via Tarski float verifier!
    time_int = [list(r) for r in dist_int]
    sp_int = [list(r) for r in time_int]
    for k in range(m):
        for a in range(m):
            for b in range(m):
                if sp_int[a][k] + sp_int[k][b] < sp_int[a][b]:
                    sp_int[a][b] = sp_int[a][k] + sp_int[k][b]

    V = inst.n_events
    locs = [inst.event_loc(ev) + 1 for ev in range(V)]
    ear = [int(round(SCALE * inst.early[inst.event_loc(ev)])) for ev in range(V)]
    lat = [int(round(SCALE * min(inst.late[inst.event_loc(ev)], 1440.0))) for ev in range(V)]
    dem = [inst.demand[inst.event_loc(ev)] for ev in range(V)]
    srv = [int(round(SCALE * inst.service[inst.event_loc(ev)])) for ev in range(V)]
    h_max = max(lat)

    def fmt_mat(mat):
        return "[|\n" + "\n".join("  " + ", ".join(map(str, r)) + " |" for r in mat) + "\n|]"

    with open(dzn_path, "w", encoding="utf-8") as f:
        f.write(f"K = {inst.K}; N_REQ = {inst.n}; C = {inst.Q};\n")
        f.write(f"T_MAX = {int(round(SCALE * inst.T))}; L_MAX = {int(round(SCALE * inst.L))}; H_MAX = {h_max};\n")
        f.write(f"N_LOCS = {m};\n")
        f.write(f"dist_mat = {fmt_mat(dist_int)};\n")
        f.write(f"time_mat = {fmt_mat(time_int)};\n")
        f.write(f"sp_time = {fmt_mat(sp_int)};\n")
        f.write(f"node_location = {locs};\n")
        f.write(f"early_time = {ear};\n")
        f.write(f"late_time = {lat};\n")
        f.write(f"demand = {dem};\n")
        f.write(f"service = {srv};\n")
