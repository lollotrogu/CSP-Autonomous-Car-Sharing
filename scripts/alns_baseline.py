"""Exact Tarski least-fixpoint route scheduler and Regret-2 + LNS metaheuristic baseline (ALNS-DARP)."""
import math
import random
import time
from typing import List, Optional, Tuple
import verifier


def route_distance(inst: verifier.DarpInstance, stops: List[int], k_idx: int) -> int:
    n_trip = inst.n_trip
    start_k = n_trip + k_idx
    end_k = n_trip + inst.K + k_idx
    if not stops:
        return inst.dist(start_k, end_k)
    d = inst.dist(start_k, stops[0])
    for i in range(len(stops) - 1):
        d += inst.dist(stops[i], stops[i + 1])
    d += inst.dist(stops[-1], end_k)
    return d


def evaluate_route_schedule(
    inst: verifier.DarpInstance, stops: List[int], k_idx: int
) -> Optional[Tuple[List[int], List[int]]]:
    """Exact least-fixpoint timestamp and load feasibility check for [Start_k] + stops + [End_k]."""
    n_trip = inst.n_trip
    N = inst.N
    start_k = n_trip + k_idx
    end_k = n_trip + inst.K + k_idx
    seq = [start_k] + stops + [end_k]
    m = len(seq)

    loads = [0] * m
    cur_load = 0
    for idx in range(1, m):
        cur_load += inst.demand[seq[idx]]
        if cur_load < 0 or cur_load > inst.C:
            return None
        loads[idx] = cur_load
    if cur_load != 0:
        return None

    pos = {ev: idx for idx, ev in enumerate(seq)}
    pairs: List[Tuple[int, int, int, int]] = []
    for ev in stops:
        if ev < N or (2 * N <= ev < 3 * N):
            d_ev = ev + N
            if d_ev not in pos or pos[ev] >= pos[d_ev]:
                return None
            t_pd = inst.travel_time(ev, d_ev)
            pairs.append((pos[ev], pos[d_ev], t_pd, 2 * t_pd + 30))

    L = [inst.early_time[ev] for ev in seq]
    U = [inst.late_time[ev] for ev in seq]

    changed = True
    while changed:
        changed = False
        for idx in range(m - 1):
            a, b = seq[idx], seq[idx + 1]
            cand = L[idx] + inst.service[a] + inst.travel_time(a, b)
            if cand > L[idx + 1]:
                if cand > U[idx + 1]:
                    return None
                L[idx + 1] = cand
                changed = True
        for p_idx, d_idx, t_pd, r_max in pairs:
            sp = inst.service[seq[p_idx]]
            min_d = L[p_idx] + sp + t_pd
            if min_d > L[d_idx]:
                if min_d > U[d_idx]:
                    return None
                L[d_idx] = min_d
                changed = True
            min_p = L[d_idx] - sp - r_max
            if min_p > L[p_idx]:
                if min_p > U[p_idx]:
                    return None
                L[p_idx] = min_p
                changed = True

    return L, loads


def best_insertion_on_route(
    inst: verifier.DarpInstance, stops: List[int], k_idx: int, p_ev: int, d_ev: int
) -> Optional[Tuple[int, List[int]]]:
    base_cost = route_distance(inst, stops, k_idx)
    best_delta = None
    best_stops = None
    m = len(stops)
    ep, lp = inst.early_time[p_ev], inst.late_time[p_ev]
    ed, ld = inst.early_time[d_ev], inst.late_time[d_ev]
    sp, sd = inst.service[p_ev], inst.service[d_ev]

    for i in range(m + 1):
        if i > 0:
            prev = stops[i - 1]
            if inst.early_time[prev] + inst.service[prev] + inst.travel_time(prev, p_ev) > lp:
                continue
        for j in range(i + 1, m + 2):
            if j == i + 1:
                if i < m:
                    after_d = stops[i]
                    if ed + sd + inst.travel_time(d_ev, after_d) > inst.late_time[after_d]:
                        continue
            else:
                after_p = stops[i]
                if ep + sp + inst.travel_time(p_ev, after_p) > inst.late_time[after_p]:
                    break
                before_d = stops[j - 2]
                if inst.early_time[before_d] + inst.service[before_d] + inst.travel_time(before_d, d_ev) > ld:
                    continue
                if j - 1 < m:
                    after_d = stops[j - 1]
                    if ed + sd + inst.travel_time(d_ev, after_d) > inst.late_time[after_d]:
                        continue

            cand = stops[:i] + [p_ev] + stops[i:j - 1] + [d_ev] + stops[j - 1:]
            delta = route_distance(inst, cand, k_idx) - base_cost
            if best_delta is not None and delta >= best_delta:
                continue
            if evaluate_route_schedule(inst, cand, k_idx) is not None:
                best_delta = delta
                best_stops = cand
    if best_stops is None:
        return None
    return best_delta, best_stops


def regret2_insert(
    inst: verifier.DarpInstance,
    routes: List[List[int]],
    unassigned_legs: List[Tuple[int, int]],
    rng: random.Random,
    noise: float = 0.0,
) -> Optional[List[List[int]]]:
    routes = [list(r) for r in routes]
    remaining = list(unassigned_legs)
    if not remaining:
        return routes

    cache = {leg: [None] * inst.K for leg in remaining}
    dirty_vehicles = set(range(inst.K))

    while remaining:
        empty_rep = None
        for k_idx in range(inst.K):
            if not routes[k_idx]:
                empty_rep = k_idx
                break

        for k_idx in dirty_vehicles:
            if not routes[k_idx] and k_idx != empty_rep:
                for leg in remaining:
                    cache[leg][k_idx] = None
                continue
            for leg in remaining:
                cache[leg][k_idx] = best_insertion_on_route(inst, routes[k_idx], k_idx, leg[0], leg[1])
        if empty_rep is not None and empty_rep not in dirty_vehicles:
            for leg in remaining:
                if cache[leg][empty_rep] is None:
                    cache[leg][empty_rep] = best_insertion_on_route(inst, routes[empty_rep], empty_rep, leg[0], leg[1])
        dirty_vehicles.clear()

        best_choice = None
        best_score = -1e18

        for leg in remaining:
            options = []
            row = cache[leg]
            for k_idx in range(inst.K):
                res = row[k_idx]
                if res is not None:
                    delta, cand_stops = res
                    jit = rng.uniform(-noise, noise) if noise > 0 else 0.0
                    options.append((delta + jit, delta, k_idx, cand_stops))
            if not options:
                return None
            options.sort(key=lambda x: x[0])
            c1 = options[0][0]
            c2 = options[1][0] if len(options) > 1 else c1 + 10000.0
            regret = c2 - c1
            scarcity_bonus = (inst.K - len(options)) * 5000.0
            score = scarcity_bonus + regret - 0.01 * c1
            if score > best_score:
                best_score = score
                best_choice = (leg, options[0][2], options[0][3])

        leg, k_win, new_stops = best_choice
        was_empty = len(routes[k_win]) == 0
        routes[k_win] = new_stops
        remaining.remove(leg)
        del cache[leg]
        dirty_vehicles.add(k_win)
        if was_empty:
            for k_idx in range(inst.K):
                if not routes[k_idx]:
                    dirty_vehicles.add(k_idx)
                    break

    return routes


def routes_to_giant_tour(
    inst: verifier.DarpInstance, routes: List[List[int]]
) -> Tuple[List[int], List[int], List[int], List[int], int]:
    V = inst.n_events
    n_trip = inst.n_trip
    K = inst.K

    next_1b = [0] * V
    arrival = [0] * V
    vehicle_1b = [0] * V
    load = [0] * V

    for k in range(K):
        start_k = n_trip + k
        end_k = n_trip + K + k
        bridge_next = n_trip + ((k + 1) % K)

        sched = evaluate_route_schedule(inst, routes[k], k)
        assert sched is not None
        L, loads = sched
        seq = [start_k] + routes[k] + [end_k]

        for idx in range(len(seq) - 1):
            cur, succ = seq[idx], seq[idx + 1]
            next_1b[cur] = succ + 1
            arrival[cur] = L[idx]
            vehicle_1b[cur] = k + 1
            load[cur] = loads[idx]

        next_1b[end_k] = bridge_next + 1
        arrival[end_k] = L[-1]
        vehicle_1b[end_k] = k + 1
        load[end_k] = loads[-1]

    obj = sum(route_distance(inst, routes[k], k) for k in range(K))
    return next_1b, arrival, vehicle_1b, load, obj


def solve_alns(
    inst: verifier.DarpInstance, time_limit_s: float = 5.0, seed: int = 42
) -> Tuple[str, Optional[int], float, Optional[Tuple[List[int], List[int], List[int], List[int]]]]:
    rng = random.Random(seed)
    t0 = time.time()
    N = inst.N
    all_legs = [(u, N + u) for u in range(N)] + [(2 * N + u, 3 * N + u) for u in range(N)]

    best_routes = None
    best_obj = None
    first_sol_time = None

    attempt = 0
    while best_routes is None and (time.time() - t0) < time_limit_s:
        empty_routes = [[] for _ in range(inst.K)]
        legs_order = list(all_legs)
        if attempt > 0:
            rng.shuffle(legs_order)
        noise = 0.0 if attempt == 0 else 250.0
        cand = regret2_insert(inst, empty_routes, legs_order, rng, noise=noise)
        if cand is not None:
            best_routes = cand
            best_obj = sum(route_distance(inst, cand[k], k) for k in range(inst.K))
            first_sol_time = time.time() - t0
        attempt += 1

    if best_routes is None:
        return "UNKNOWN", None, round(time.time() - t0, 3), None

    cur_routes = [list(r) for r in best_routes]
    cur_obj = best_obj
    temp = 150.0

    while (time.time() - t0) < time_limit_s:
        n_legs = len(all_legs)
        q = rng.randint(2, min(10, max(2, n_legs // 4)))

        if rng.random() < 0.65:
            sp, sd = rng.choice(all_legs)
            scored = []
            for leg in all_legs:
                lp, ld = leg
                dt = abs(inst.early_time[lp] - inst.early_time[sp]) + abs(inst.late_time[ld] - inst.late_time[sd])
                dd = (inst.dist(lp, sp) + inst.dist(ld, sd)) / 200.0
                scored.append((dt + dd + rng.uniform(0, 15), leg))
            scored.sort(key=lambda x: x[0])
            removed = [x[1] for x in scored[:q]]
        else:
            removed = rng.sample(all_legs, q)

        rem_events = {ev for p, d in removed for ev in (p, d)}
        partial_routes = [[ev for ev in r if ev not in rem_events] for r in cur_routes]

        repaired = regret2_insert(inst, partial_routes, removed, rng, noise=60.0 if rng.random() < 0.5 else 0.0)
        if repaired is not None:
            cand_obj = sum(route_distance(inst, repaired[k], k) for k in range(inst.K))
            if cand_obj < best_obj:
                best_obj = cand_obj
                best_routes = repaired
                cur_obj = cand_obj
                cur_routes = repaired
            elif cand_obj <= cur_obj or rng.random() < math.exp((cur_obj - cand_obj) / max(1.0, temp)):
                cur_obj = cand_obj
                cur_routes = repaired
        temp = max(5.0, temp * 0.995)

    nxt, arr, veh, ld, obj = routes_to_giant_tour(inst, best_routes)
    return "SAT", obj, round(time.time() - t0, 3), (nxt, arr, veh, ld)
