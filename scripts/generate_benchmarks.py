"""Reproducible benchmark generator for the Parma Autonomous Car Sharing (ACS-DARP) dataset."""
import argparse
import math
import os
import random

# Geographic road distances (in meters) between the 10 operational locations in Parma:
REAL_DIST_METERS = [
    [0,    1600,  1100,  2400,  1200,  2000,   900,  1900,   900,  1900],  # 1. Hub (Piazza Garibaldi)
    [1600,    0,  1500,  2300,  2000,  2500,   800,   700,  1700,  3000],  # 2. Stazione FS
    [1100, 1500,     0,  1400,  2500,  2600,   500,  1000,   600,  3000],  # 3. Parco Ducale
    [2400, 2300,  1400,     0,  3500,  3400,  2000,  2500,  1500,  3400],  # 4. Ospedale Maggiore
    [1200, 2000,  2500,  3500,     0,   500,  2000,  2600,  2600,  1500],  # 5. Barilla Center
    [2000, 2500,  2600,  3400,   500,     0,  2000,  2900,  2500,  1000],  # 6. Stadio Tardini
    [ 900,  800,   500,  2000,  2000,  2000,     0,  1000,  1500,  2200],  # 7. Pilotta
    [1900,  700,  1000,  2500,  2600,  2900,  1000,     0,  1700,  3400],  # 8. EFSA
    [ 900, 1700,   600,  1500,  2600,  2500,  1500,  1700,     0,  2600],  # 9. Teatro Farnese
    [1900, 3000,  3000,  3400,  1500,  1000,  2200,  3400,  2600,     0],  # 10. Parco Cittadella
]

ZONES = {
    "OVEST":  [4, 8],        # Ospedale, EFSA
    "EST":    [5, 6, 10],    # Barilla, Stadio, Cittadella
    "CENTRO": [2, 3, 7, 9],  # Stazione, Parco Ducale, Pilotta, Teatro Farnese
}

# Average urban operating speed: 20 km/h ~= 333 m/min
SPEED_MPM = 333


def calculate_time_matrix(dist_matrix):
    size = len(dist_matrix)
    time_matrix = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            if i != j:
                time_matrix[i][j] = int(math.ceil(dist_matrix[i][j] / SPEED_MPM))
    return time_matrix


REAL_TIME_MINUTES = calculate_time_matrix(REAL_DIST_METERS)

SHIFT_AM = {
    "garage_open": 420,    # 07:00
    "appt_start": 450,     # 07:30
    "appt_end": 570,       # 09:30
    "hard_deadline": 840,  # 14:00
    "label": "AM",
}

SHIFT_PM = {
    "garage_open": 870,     # 14:30
    "appt_start": 900,      # 15:00
    "appt_end": 1020,       # 17:00
    "hard_deadline": 1200,  # 20:00
    "label": "PM",
}


def get_balanced_zone_pool(n_users):
    zones = list(ZONES.keys())
    n_zones = len(zones)
    n_am = n_users // 2
    n_pm = n_users - n_am

    def create_sub_pool(count):
        pool = []
        base = count // n_zones
        remainder = count % n_zones
        for z in zones:
            pool.extend([z] * base)
        if remainder > 0:
            pool.extend(random.sample(zones, remainder))
        random.shuffle(pool)
        return pool

    return create_sub_pool(n_am) + create_sub_pool(n_pm)


def get_smoothed_time_slots(n_users, start_min, end_min, step=15):
    duration = end_min - start_min
    n_slots = (duration // step) + 1
    users_per_slot = n_users // n_slots
    remainder = n_users % n_slots

    time_pool = []
    current_time = start_min
    for _ in range(n_slots):
        count = users_per_slot + (1 if remainder > 0 else 0)
        if remainder > 0:
            remainder -= 1
        time_pool.extend([current_time] * count)
        current_time += step
        if current_time > end_min:
            break

    random.shuffle(time_pool)
    return time_pool[:n_users]


def serialize_requests(filename, k_vehicles, n_users, capacity, requests):
    node_locs, early, late, dem, serv = [], [], [], [], []

    # 1. Outbound Pickups (Hub)
    for r in requests:
        node_locs.append(r["orig"])
        departure_time = r["y"] - r["travel_out"]
        early.append(max(r["garage_open"], departure_time - 30))
        late.append(departure_time)
        dem.append(1)
        serv.append(0)

    # 2. Outbound Dropoffs (POI)
    for r in requests:
        node_locs.append(r["dest"])
        early.append(r["y"] - 30)
        late.append(r["y"])
        dem.append(-1)
        serv.append(0)

    # 3. Return Pickups (POI)
    for r in requests:
        node_locs.append(r["dest"])
        early.append(r["ret_start"])
        max_pick = r["deadline"] - r["travel_back"]
        late.append(min(r["ret_start"] + 30, max_pick))
        dem.append(1)
        serv.append(0)

    # 4. Return Dropoffs (Hub)
    for r in requests:
        node_locs.append(r["orig"])
        ideal_arr = r["ret_start"] + r["travel_back"]
        early.append(ideal_arr)
        late.append(min(ideal_arr + 60, r["deadline"]))
        dem.append(-1)
        serv.append(0)

    # 5. Vehicle Depot Delimiters (Start_1..K, End_1..K)
    for _ in range(k_vehicles * 2):
        node_locs.append(1)
        early.append(0)
        late.append(1440)
        dem.append(0)
        serv.append(0)

    with open(filename, "w", encoding="utf-8") as f:
        f.write("% Parma ACS-DARP Benchmark Instance (3 Clusters, AM/PM Shifts)\n")
        f.write(f"K = {k_vehicles}; N_USERS = {n_users}; C = {capacity};\n")
        f.write("real_dist = [|\n")
        for row in REAL_DIST_METERS:
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\nreal_time = [|\n")
        for row in REAL_TIME_MINUTES:
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        f.write(f"node_location = {node_locs};\n")
        f.write(f"early_time = {early};\n")
        f.write(f"late_time = {late};\n")
        f.write(f"demand = {dem};\n")
        f.write(f"service = {serv};\n")


def generate_requests(n_users):
    raw_requests = []
    balanced_zones = get_balanced_zone_pool(n_users)
    n_am = n_users // 2
    n_pm = n_users - n_am

    times_am = get_smoothed_time_slots(n_am, SHIFT_AM["appt_start"], SHIFT_AM["appt_end"], step=15)
    times_pm = get_smoothed_time_slots(n_pm, SHIFT_PM["appt_start"], SHIFT_PM["appt_end"], step=15)

    idx_am, idx_pm = 0, 0
    for i in range(n_users):
        shift = SHIFT_AM if i < n_am else SHIFT_PM
        zone_name = balanced_zones[i]
        dest_node_id = random.choice(ZONES[zone_name])
        origin_node_id = 1

        if shift["label"] == "AM":
            y = times_am[idx_am]
            idx_am += 1
        else:
            y = times_pm[idx_pm]
            idx_pm += 1

        travel_out = REAL_TIME_MINUTES[origin_node_id - 1][dest_node_id - 1]
        travel_back = REAL_TIME_MINUTES[dest_node_id - 1][origin_node_id - 1]
        arrival_at_dest = y

        deadline_home = shift["hard_deadline"]
        latest_departure = deadline_home - travel_back - 10
        max_stay = max(30, latest_departure - arrival_at_dest)
        z = random.randint(30, max_stay)

        raw_requests.append({
            "id": i,
            "orig": origin_node_id,
            "dest": dest_node_id,
            "zone": zone_name,
            "shift_label": shift["label"],
            "y": y,
            "z": z,
            "ret_start": arrival_at_dest + z,
            "travel_out": travel_out,
            "travel_back": travel_back,
            "deadline": deadline_home,
            "garage_open": shift["garage_open"],
        })
    return raw_requests


def generate_dataset(out_dir, unsorted_dir=None, seed=42, capacity=4):
    os.makedirs(out_dir, exist_ok=True)
    if unsorted_dir:
        os.makedirs(unsorted_dir, exist_ok=True)

    random.seed(seed)
    for i in range(100):
        n = 4 + (i // 2)          # N in [4, 53]
        k = 2 + (i * 8) // 100    # K in [2, 9]
        raw = generate_requests(n)
        # Shuffle raw order deterministically only when exporting unsorted copy?
        # No: to preserve exact RNG stream of original seed=42, do NOT touch random here!
        if unsorted_dir:
            # Deterministic non-RNG permutation (interleaving AM/PM in arrival creation order)
            # Notice raw currently has AM [0..n_am-1] then PM [n_am..n-1] with random zones/times.
            interleaved = []
            n_am = n // 2
            for idx in range(max(n_am, n - n_am)):
                if idx < n_am:
                    interleaved.append(raw[idx])
                if n_am + idx < n:
                    interleaved.append(raw[n_am + idx])
            serialize_requests(os.path.join(unsorted_dir, f"inst_{i+1:03d}.dzn"), k, n, capacity, interleaved)

        sorted_reqs = sorted(raw, key=lambda x: (x["shift_label"], x["zone"], x["dest"]))
        serialize_requests(os.path.join(out_dir, f"inst_{i+1:03d}.dzn"), k, n, capacity, sorted_reqs)


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir)

    parser = argparse.ArgumentParser(description="Generate Parma ACS-DARP benchmark instances.")
    parser.add_argument("--out-dir", default=os.path.join(project_root, "instances"))
    parser.add_argument("--unsorted-dir", default=None, help="Optional folder for unsorted ablation instances")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    generate_dataset(args.out_dir, unsorted_dir=args.unsorted_dir, seed=args.seed)
    print(f"Generated 100 canonical instances in: {args.out_dir}")
