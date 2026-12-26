"""Independent solution verifier, arc-density analyzer, and analytical baselines for ACS-DARP."""
import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass
class DarpInstance:
    name: str
    K: int
    N: int
    C: int
    real_dist: List[List[int]]
    real_time: List[List[int]]
    node_location: List[int]
    early_time: List[int]
    late_time: List[int]
    demand: List[int]
    service: List[int]

    @property
    def n_trip(self) -> int:
        return 4 * self.N

    @property
    def n_events(self) -> int:
        return 4 * self.N + 2 * self.K

    def dist(self, ev_i: int, ev_j: int) -> int:
        return self.real_dist[self.node_location[ev_i] - 1][self.node_location[ev_j] - 1]

    def travel_time(self, ev_i: int, ev_j: int) -> int:
        return self.real_time[self.node_location[ev_i] - 1][self.node_location[ev_j] - 1]

    def exclusive_taxi_distance(self) -> int:
        """Uncoordinated single-rider taxi baseline: Hub -> POI -> Hub for each leg."""
        total = 0
        for u in range(self.N):
            poi_out = self.node_location[self.N + u] - 1
            poi_ret = self.node_location[2 * self.N + u] - 1
            total += self.real_dist[0][poi_out] + self.real_dist[poi_out][0]
            total += self.real_dist[0][poi_ret] + self.real_dist[poi_ret][0]
        return total

    def direct_passenger_distance(self) -> int:
        """Sum of direct passenger distances (Hub -> POI + POI -> Hub)."""
        total = 0
        for u in range(self.N):
            poi_out = self.node_location[self.N + u] - 1
            poi_ret = self.node_location[2 * self.N + u] - 1
            total += self.real_dist[0][poi_out] + self.real_dist[poi_ret][0]
        return total


def load_dzn(filepath: str) -> DarpInstance:
    with open(filepath, "r", encoding="utf-8") as f:
        txt = f.read()

    k = int(re.search(r"\bK\s*=\s*(\d+)\s*;", txt).group(1))
    n = int(re.search(r"\bN_USERS\s*=\s*(\d+)\s*;", txt).group(1))
    c = int(re.search(r"\bC\s*=\s*(\d+)\s*;", txt).group(1))

    def parse_matrix(var_name: str) -> List[List[int]]:
        m = re.search(rf"{var_name}\s*=\s*\[\|(.*?)\|\];", txt, re.S)
        rows = []
        for row_str in m.group(1).split("|"):
            row_str = row_str.strip()
            if row_str:
                rows.append([int(x.strip()) for x in row_str.split(",") if x.strip()])
        return rows

    def parse_array(var_name: str) -> List[int]:
        m = re.search(rf"{var_name}\s*=\s*\[(.*?)\];", txt, re.S)
        return [int(x.strip()) for x in m.group(1).split(",") if x.strip()]

    return DarpInstance(
        name=os.path.basename(filepath),
        K=k,
        N=n,
        C=c,
        real_dist=parse_matrix("real_dist"),
        real_time=parse_matrix("real_time"),
        node_location=parse_array("node_location"),
        early_time=parse_array("early_time"),
        late_time=parse_array("late_time"),
        demand=parse_array("demand"),
        service=parse_array("service"),
    )


def verify_solution(
    inst: DarpInstance,
    next_1based: List[int],
    arrival: List[int],
    vehicle_1based: List[int],
    load: List[int],
    reported_obj: Optional[int] = None,
) -> Tuple[bool, List[str], int]:
    """Independently verify all constraints of ACS-DARP."""
    errs: List[str] = []
    V = inst.n_events
    N = inst.N
    K = inst.K
    n_trip = inst.n_trip

    if not (len(next_1based) == len(arrival) == len(vehicle_1based) == len(load) == V):
        return False, [f"Vector length mismatch (expected {V})"], -1

    nxt = [x - 1 for x in next_1based]

    # 1. Single Hamiltonian cycle
    visited = set()
    cur = 0
    for _ in range(V):
        if cur < 0 or cur >= V:
            errs.append(f"Out-of-range next pointer: {cur + 1}")
            break
        visited.add(cur)
        cur = nxt[cur]
    if len(visited) != V or cur != 0:
        errs.append(f"Not a single Hamiltonian circuit: visited {len(visited)}/{V}")

    # 2. Virtual bridges & depot anchors
    for k in range(K):
        start_k = n_trip + k
        end_k = n_trip + K + k
        expected_bridge = n_trip + ((k + 1) % K)
        if nxt[end_k] != expected_bridge:
            errs.append(f"Broken virtual bridge at End_{k+1}")
        if vehicle_1based[start_k] != k + 1 or vehicle_1based[end_k] != k + 1:
            errs.append(f"Depot vehicle mismatch for vehicle {k+1}")
        if load[start_k] != 0:
            errs.append(f"Start_{k+1} load must be 0")

    # 3. Route traversal, time & load propagation
    starts_set = set(range(n_trip, n_trip + K))
    pos_in_route: Dict[int, Tuple[int, int]] = {}

    for k in range(K):
        cur = n_trip + k
        end_k = n_trip + K + k
        step = 0
        while True:
            pos_in_route[cur] = (k + 1, step)
            if vehicle_1based[cur] != k + 1:
                errs.append(f"Event {cur+1} on route {k+1} has vehicle={vehicle_1based[cur]}")
            if cur == end_k:
                break
            succ = nxt[cur]
            if succ in starts_set:
                errs.append(f"Non-end node {cur+1} points to Start {succ+1}")
                break
            min_arr = arrival[cur] + inst.service[cur] + inst.travel_time(cur, succ)
            if arrival[succ] < min_arr:
                errs.append(f"Time propagation violated {cur+1}->{succ+1}")
            if load[succ] != load[cur] + inst.demand[succ]:
                errs.append(f"Load propagation violated {cur+1}->{succ+1}")
            cur = succ
            step += 1
            if step > V:
                errs.append(f"Route {k+1} failed to reach End_{k+1}")
                break

    # 4. Time windows and capacity bounds
    for i in range(V):
        if not (inst.early_time[i] <= arrival[i] <= inst.late_time[i]):
            errs.append(f"Time window violated at event {i+1}")
        if not (0 <= load[i] <= inst.C):
            errs.append(f"Capacity violated at event {i+1}")

    # 5. User pairing, route order, precedence, and max ride time
    for u in range(N):
        p_out, d_out = u, N + u
        p_ret, d_ret = 2 * N + u, 3 * N + u

        for p, d, label in [(p_out, d_out, "outbound"), (p_ret, d_ret, "return")]:
            if vehicle_1based[p] != vehicle_1based[d]:
                errs.append(f"User {u+1} {label} vehicle mismatch")
            if p in pos_in_route and d in pos_in_route and pos_in_route[p][1] >= pos_in_route[d][1]:
                errs.append(f"User {u+1} {label} dropoff precedes pickup")
            t_direct = inst.travel_time(p, d)
            ride = arrival[d] - arrival[p] - inst.service[p]
            if ride < t_direct or ride > 2 * t_direct + 30:
                errs.append(f"User {u+1} {label} ride time {ride} out of [{t_direct}, {2*t_direct+30}]")

        if not (arrival[d_out] < arrival[p_ret]):
            errs.append(f"User {u+1} activity precedence violated")

    exact_obj = sum(inst.dist(i, nxt[i]) for i in range(n_trip + K))
    if reported_obj is not None and exact_obj != reported_obj:
        errs.append(f"Objective mismatch: {exact_obj} != {reported_obj}")

    return len(errs) == 0, errs, exact_obj
