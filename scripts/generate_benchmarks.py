import random
import os
import math

#Geographic distances (in meters) between the 10 nodes:
REAL_DIST_METERS = [
    [0,    1600,  1100,  2400,  1200,  2000,   900,  1900,   900,  1900], # 1. Hub
    [1600,    0,  1500,  2300,  2000,  2500,   800,   700,  1700,  3000], # 2. Stazione
    [1100, 1500,     0,  1400,  2500,  2600,   500,  1000,   600,  3000], # 3. DUC
    [2400, 2300,  1400,     0,  3500,  3400,  2000,  2500,  1500,  3400], # 4. Ospedale
    [1200, 2000,  2500,  3500,     0,   500,  2000,  2600,  2600,  1500], # 5. Barilla
    [2000, 2500,  2600,  3400,   500,     0,  2000,  2900,  2500,  1000], # 6. Stadio
    [ 900,  800,   500,  2000,  2000,  2000,     0,  1000,  1500,  2200], # 7. Pilotta
    [1900,  700,  1000,  2500,  2600,  2900,  1000,     0,  1700,  3400], # 8. EFSA
    [ 900, 1700,   600,  1500,  2600,  2500,  1500,  1700,     0,  2600], # 9. Teatro del tempo
    [1900, 3000,  3000,  3400,  1500,  1000,  2200,  3400,  2600,     0]  # 10. Cittadella
]

# CLUSTERS
ZONES = {
    "OVEST": [4, 8],      # Ospedale, EFSA
    "EST":   [5, 6, 10],  # Barilla, Stadio, Cittadella
    "CENTRO": [2, 3, 7, 9]# Stazione, DUC, Pilotta, Teatro
}
#Speed Average: 20 km/h = 333 m/min
SPEED_MPM = 333 # ~20 km/h

#calculate time matrix in minutes based on distance and speed
def calculate_time_matrix(dist_matrix):
    size = len(dist_matrix)
    time_matrix = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            if i == j: time_matrix[i][j] = 0
            else: time_matrix[i][j] = int(math.ceil(dist_matrix[i][j] / SPEED_MPM))
    return time_matrix

# Precompute the time matrix in minutes for all pairs of nodes
REAL_TIME_MINUTES = calculate_time_matrix(REAL_DIST_METERS)


#Organization of time slots for AM and PM shifts:

SHIFT_AM = { 
    "garage_open": 420,  # 07:00
    "appt_start": 450,   # 07:30 (Start appuntamenti)
    "appt_end": 570,     # 09:30 (Fine appuntamenti)
    "hard_deadline": 840,# 14:00 (Tutti a casa)
    "label": "AM" 
}

SHIFT_PM = { 
    "garage_open": 870,  # 14:30
    "appt_start": 900,   # 15:00 (Start appuntamenti)
    "appt_end": 1020,    # 17:00 (Fine appuntamenti)
    "hard_deadline": 1200,# 20:00 (Tutti a casa)
    "label": "PM" 
}


# Balanced zone assignment: ensures each cluster (OVEST, EST, CENTRO) has an
# approximately equal number of users in both AM and PM shifts, avoiding
# unrealistic scenarios where all users are concentrated in a single zone.

def get_balanced_zone_pool(n_users):
    zones = list(ZONES.keys())
    n_zones = len(zones)
    n_am = n_users // 2
    n_pm = n_users - n_am
    
    def create_sub_pool(count):
        pool = []
        base = count // n_zones
        remainder = count % n_zones
        for z in zones: pool.extend([z] * base)
        if remainder > 0: pool.extend(random.sample(zones, remainder))
        random.shuffle(pool)
        return pool

    return create_sub_pool(n_am) + create_sub_pool(n_pm)


def get_smoothed_time_slots(n_users, start_min, end_min, step=15):
    """
    Create a list of evenly distributed time slots.
    Instead of assigning 50 people at random (which could all end up at 15:00),
    this creates guaranteed slots: e.g. 5 at 15:00, 5 at 15:15, etc.
    """
    duration = end_min - start_min
    n_slots = (duration // step) + 1 
    
    
    users_per_slot = n_users // n_slots
    remainder = n_users % n_slots
    
    time_pool = []
    current_time = start_min
    
    for _ in range(n_slots):
        # Aggiungi N copie di questo orario
        count = users_per_slot + (1 if remainder > 0 else 0)
        if remainder > 0: remainder -= 1
        
        time_pool.extend([current_time] * count)
        current_time += step
        
        if current_time > end_min: break
        
    # Shuffle the pool so that the first time slots are not always assigned to the first users
    random.shuffle(time_pool)
    
    # Adjust the list if it's shorter/longer due to rounding
    return time_pool[:n_users]

#Generator 
def generate_dzn(filename, k_vehicles, n_users, capacity=4):
    raw_requests = []
    balanced_zones = get_balanced_zone_pool(n_users)
    

    n_am = n_users // 2
    n_pm = n_users - n_am
    
    #Morning pool (e.g. 07:30 - 09:30)
    times_am = get_smoothed_time_slots(n_am, SHIFT_AM["appt_start"], SHIFT_AM["appt_end"], step=15)
    
    # Afternoon pool (e.g. 15:00 - 17:00)
    times_pm = get_smoothed_time_slots(n_pm, SHIFT_PM["appt_start"], SHIFT_PM["appt_end"], step=15)
    
    # Indices to pick from the pools
    idx_am = 0
    idx_pm = 0
    
    for i in range(n_users):
        # Assign shift: first half of users -> AM, second half -> PM
        shift = SHIFT_AM if i < n_am else SHIFT_PM

        # Pick a destination zone from the balanced pool and choose a random node within it
        zone_name = balanced_zones[i]
        dest_node_idx = random.choice(ZONES[zone_name]) - 1 
        dest_node_id = dest_node_idx + 1
        origin_node_id = 1  # All users depart from the Hub (node 1)

        # Pick the appointment time from the corresponding smoothed pool
        if shift["label"] == "AM":
            y = times_am[idx_am]
            idx_am += 1
        else:
            y = times_pm[idx_pm]
            idx_pm += 1

        # Compute travel times (outbound and return) between origin and destination
        travel_out = REAL_TIME_MINUTES[origin_node_id-1][dest_node_id-1]
        travel_back = REAL_TIME_MINUTES[dest_node_id-1][origin_node_id-1]
        
        arrival_at_dest = y  # The user arrives at the destination at the appointment time

        # Compute the stay duration z: random between 30 min and the max feasible stay
        deadline_home = shift["hard_deadline"]
        latest_departure = deadline_home - travel_back - 10 
        max_stay = max(30, latest_departure - arrival_at_dest)
        z = random.randint(30, max_stay)

        # Store the request with all computed parameters
        raw_requests.append({
            'id': i, 'orig': origin_node_id, 'dest': dest_node_id,
            'zone': zone_name, 'shift_label': shift['label'],
            'y': y, 'z': z,
            'ret_start': arrival_at_dest + z,
            'travel_out': travel_out, 'travel_back': travel_back,
            'deadline': deadline_home,
            'garage_open': shift['garage_open'] # Needed for the Early Time
        })

    # CRUCIAL SORTING: order by shift, zone, destination for consistent event generation
    raw_requests.sort(key=lambda x: (x['shift_label'], x['zone'], x['dest']))
    
    node_locs, early, late, dem, serv = [], [], [], [], []
    
    # OUTBOUND PICKUP
    for r in raw_requests:
        node_locs.append(r['orig'])
        
        departure_time = r['y'] - r['travel_out']
        
        # EARLY: The vehicle can depart from when the garage opens (14:30 or 07:00)
        # But no earlier than 30 minutes before the required departure (reasonable window)
        # We use max(Garage Open, Departure - 30)
        early.append(max(r['garage_open'], departure_time - 30))
        
        # LATE: Must depart exactly on time to arrive at y
        late.append(departure_time) 
        
        dem.append(1); serv.append(0)

    # OUTBOUND DROP
    for r in raw_requests:
        node_locs.append(r['dest'])
        early.append(r['y'] - 30)
        late.append(r['y'])
        dem.append(-1); serv.append(0)

    # RETURN PICKUP
    for r in raw_requests:
        node_locs.append(r['dest'])
        early.append(r['ret_start'])
        max_pick = r['deadline'] - r['travel_back']
        late.append(min(r['ret_start'] + 30, max_pick)) 
        dem.append(1); serv.append(0)

    # RETURN DROP
    for r in raw_requests:
        node_locs.append(r['orig'])
        ideal_arr = r['ret_start'] + r['travel_back']
        early.append(ideal_arr)
        late.append(min(ideal_arr + 60, r['deadline']))
        dem.append(-1); serv.append(0)

    # VEHICLES (start + end events for each vehicle)
    for _ in range(k_vehicles * 2): 
        node_locs.append(1); early.append(0); late.append(1440); dem.append(0); serv.append(0)

    # WRITE OUTPUT FILE
    with open(filename, 'w') as f:
        f.write(f"% 3 Clusters - Safe Buffer (15:00 Start) - No Travel Conflicts\n")
        f.write(f"K = {k_vehicles}; N_USERS = {n_users}; C = {capacity};\n")
        f.write(f"real_dist = [|\n")
        for row in REAL_DIST_METERS: f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\nreal_time = [|\n")
        for row in REAL_TIME_MINUTES: f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        f.write(f"node_location = {str(node_locs)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(dem)};\n")
        f.write(f"service = {str(serv)};\n")

if __name__ == "__main__":

    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    # 2. Go to the parent directory (parent of 'scripts')
    parent_dir = os.path.dirname(script_dir)
    
    # 3. Define the output folder path inside it
    out_dir = os.path.join(parent_dir, "instances_buffer")

    # Create the folder if it doesn't exist
    if not os.path.exists(out_dir): 
        os.makedirs(out_dir)

    random.seed(42)
    
    # Test Generation
    
    for i in range(100):
        # N_USERS: Starts at 4 and increases by 1 every 2 instances.
        # i=0,1 -> n=4;  i=2,3 -> n=5; ... i=98,99 -> n=53
        n = 4 + (i // 2)
        
        # K_VEHICLES: Starts at 2 and goes up to 9, evenly distributed.
        # We have 8 possible values (2 to 9). We split 100 instances into 8 groups.
        k = 2 + (i * 8) // 100
        

            
        fname = f"{out_dir}/inst_{i+1:03d}.dzn"
        generate_dzn(fname, k, n)

    print("Instances generated. Appointments start 15:00 (PM) and 07:30 (AM). Buffer OK.")
