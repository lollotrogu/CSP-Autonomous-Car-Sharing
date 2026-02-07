import random
import os
import math

# ==============================================================================
# DATI REALI PARMA (5 Punti - Metri)
# ==============================================================================
REAL_DIST_METERS = [
    [   0,  1600,   4500,     2400,    1400], # 1. Hub
    [1600,     0,   5500,     2800,    1800], # 2. Stazione
    [4500,  5500,      0,     3500,    4100], # 3. Campus
    [2400,  2800,   3500,        0,    2600], # 4. Ospedale
    [1400,  1800,   4100,     2600,       0]  # 5. Barilla Center
]

SHARED_SEED = 2

SPEED_MPM = 333 # 20 km/h

def calculate_time_matrix(dist_matrix):
    size = len(dist_matrix)
    time_matrix = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            if i == j: 
                time_matrix[i][j] = 0
            else:
                minutes = math.ceil(dist_matrix[i][j] / SPEED_MPM) 
                time_matrix[i][j] = int(minutes)
    return time_matrix

REAL_TIME_MINUTES = calculate_time_matrix(REAL_DIST_METERS)

# ==============================================================================
# GENERATORE SINGOLA ISTANZA
# ==============================================================================
def generate_dzn(filename, k_vehicles, n_users, capacity=4):
    requests = []
    
    for _ in range(n_users):
        origin = 1 
        dest = random.choice([2, 3, 4, 5])
        y = random.randint(450, 600) # 07:30 - 10:00
        z = random.randint(120, 360) # Sosta 2-6 ore
        
        requests.append({
            'orig': origin, 'dest': dest,
            'y': y, 'z': z, 'ret_start': y + z
        })

    node_locs, early, late, dem, serv = [], [], [], [], []
    
    # 1. Pickup Andata
    for r in requests:
        node_locs.append(r['orig'])
        travel_t = REAL_TIME_MINUTES[r['orig']-1][r['dest']-1]
        earliest_pickup = r['y'] - travel_t - 30
        
        # Sicurezza: mai scendere sotto zero
        if earliest_pickup < 0:
            earliest_pickup = 0
        early.append(earliest_pickup); #in questo modo il solver non prova a prendere l'utente a 00:01, cosa che poi viene tolta dal max_ride_time
        
        late.append(r['y'] - travel_t)
        dem.append(1); serv.append(2)

    # 2. Drop Andata
    for r in requests:
        node_locs.append(r['dest'])
        early.append(r['y'] - 30); 
        late.append(r['y'])
        dem.append(-1); serv.append(2)

    # 3. Pickup Ritorno
    for r in requests:
        node_locs.append(r['dest'])
        early.append(r['ret_start']); late.append(r['ret_start'] + 30)
        dem.append(1); serv.append(2)

    # 4. Drop Ritorno (MODIFICA FONDAMENTALE QUI)
    for r in requests:
        node_locs.append(r['orig'])
        travel_t = REAL_TIME_MINUTES[r['dest']-1][r['orig']-1]
        
        # Calcolo orario ideale arrivo
        ideal_arrival = r['ret_start'] + travel_t
        
        # Early: Arrivo non prima del tempo fisico necessario
        early.append(ideal_arrival)
        
        # Late: Invece di 1440, mettiamo un buffer di 60 minuti extra.
        # Significa: "Ti porto a casa, posso fare un giro un po' più lungo per caricare altri,
        # ma entro un'ora devi essere a casa".
        late.append(ideal_arrival + 60) 
        
        dem.append(-1); serv.append(2)

    # 5. Start & End Veicoli
    for _ in range(k_vehicles): # Start
        node_locs.append(1); early.append(0); late.append(1440); dem.append(0); serv.append(0)
    for _ in range(k_vehicles): # End
        node_locs.append(1); early.append(0); late.append(1440); dem.append(0); serv.append(0)

    # Scrittura
    with open(filename, 'w') as f:
        f.write(f"% Linear Benchmark: K={k_vehicles}, Users={n_users}\n")
        f.write(f"K = {k_vehicles};\n")
        f.write(f"N_USERS = {n_users};\n")
        f.write(f"C = {capacity};\n\n")
        
        f.write("real_dist = [|\n")
        for row in REAL_DIST_METERS:
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        
        f.write("real_time = [|\n")
        for row in REAL_TIME_MINUTES:
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        
        f.write(f"node_location = {str(node_locs)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(dem)};\n")
        f.write(f"service = {str(serv)};\n")

# ==============================================================================
# MAIN - CRESCITA LINEARE
# ==============================================================================
if __name__ == "__main__":
    output_dir = "instances"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    print(f"Generazione 100 istanze lineari in '{output_dir}'...")
    random.seed(SHARED_SEED) 

    for i in range(100):
        # LOGICA LINEARE (i parte da 0)
        
        # N_USERS: Aumenta di 1 ogni 3 istanze.
        n = 2 + (i // 3)
        
        # K_VEHICLES: A gradini fissi
        if i < 30:   k = 2  # Fino a N=11 circa
        elif i < 60: k = 3  # Fino a N=21 circa
        elif i < 85: k = 4  # Fino a N=30 circa
        else:        k = 5
            
        fname = f"{output_dir}/inst_{i+1:03d}.dzn"
        generate_dzn(fname, k, n)
        
    generate_dzn("inst_34_users_fixed.dzn", k_vehicles=8, n_users=34)
        
    print("Fatto. Istanze ottimizzate generate.")
