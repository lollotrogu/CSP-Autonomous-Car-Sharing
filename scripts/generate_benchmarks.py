import random
import os
import math

# ==============================================================================
# 1. DATI REALI PARMA (5 Punti - Metri)
# ==============================================================================

# 1. Hub (Garibaldi)
# 2. Stazione
# 3. Campus
# 4. Ospedale
# 5. Barilla Center

REAL_DIST_METERS = [
    [   0,  1600,   4500,     2400,    1400], # 1. Hub
    [1600,     0,   5500,     2800,    1800], # 2. Stazione
    [4500,  5500,      0,     3500,    4100], # 3. Campus
    [2400,  2800,   3500,        0,    2600], # 4. Ospedale
    [1400,  1800,   4100,     2600,       0]  # 5. Barilla Center
]

# Velocità media: 20 km/h = ~333 metri al minuto
SPEED_MPM = 333 

def calculate_time_matrix(dist_matrix):
    """Calcola i minuti necessari + overhead traffico."""
    size = len(dist_matrix)
    time_matrix = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            if i == j: 
                time_matrix[i][j] = 0
            else:
                # Distanza / Velocità + 2 minuti fissi di traffico/parcheggio
                minutes = math.ceil(dist_matrix[i][j] / SPEED_MPM) + 2
                time_matrix[i][j] = int(minutes)
    return time_matrix

REAL_TIME_MINUTES = calculate_time_matrix(REAL_DIST_METERS)

# ==============================================================================
# 2. GENERATORE ISTANZE
# ==============================================================================

def generate_dzn(filename, k_vehicles, n_users, capacity=4):
    
    # --- A. Generazione Richieste ---
    requests = []
    
    for _ in range(n_users):
        origin = 1 # Hub (Indice MiniZinc 1)
        # Destinazione: casuale tra 2, 3, 4, 5
        dest = random.choice([2, 3, 4, 5])
        
        # Orario richiesto di arrivo (y): Mattina (07:30 - 10:00)
        # 450 min = 07:30, 600 min = 10:00
        y = random.randint(450, 600)
        
        # Durata sosta (z): tra 2 ore (120m) e 6 ore (360m)
        z = random.randint(120, 360)
        
        requests.append({
            'orig': origin, 'dest': dest,
            'y': y, 'z': z,
            'ret_start': y + z
        })

    # --- B. Costruzione Array Eventi ---
    node_locs = []
    early = []
    late = []
    dem = []
    serv = []
    
    # 1. PICKUP ANDATA (All'Hub -> Sale +1)
    for r in requests:
        node_locs.append(r['orig'])
        travel_t = REAL_TIME_MINUTES[r['orig']-1][r['dest']-1]
        # Deve partire in tempo per arrivare a y.
        # Window: [Apertura servizio, y - tempo_viaggio]
        early.append(0) 
        late.append(r['y'] - travel_t)
        dem.append(1); serv.append(2)

    # 2. DROP ANDATA (A Destinazione -> Scende -1)
    for r in requests:
        node_locs.append(r['dest'])
        # Window rigida consegna: [y - 30, y]
        early.append(r['y'] - 30)
        late.append(r['y'])
        dem.append(-1); serv.append(2)

    # 3. PICKUP RITORNO (A Destinazione -> Sale +1)
    for r in requests:
        node_locs.append(r['dest'])
        # Window rigida ripartenza: [y+z, y+z+30]
        base = r['ret_start']
        early.append(base)
        late.append(base + 30)
        dem.append(1); serv.append(2)

    # 4. DROP RITORNO (All'Hub -> Scende -1)
    for r in requests:
        node_locs.append(r['orig'])
        # Window lasca: arrivare a casa entro fine giornata
        travel_t = REAL_TIME_MINUTES[r['dest']-1][r['orig']-1]
        early.append(r['ret_start'] + travel_t)
        late.append(1440)
        dem.append(-1); serv.append(2)

    # 5. START VEICOLI (Hub)
    for _ in range(k_vehicles):
        node_locs.append(1)
        early.append(0); late.append(1440); dem.append(0); serv.append(0)

    # 6. END VEICOLI (Hub)
    for _ in range(k_vehicles):
        node_locs.append(1)
        early.append(0); late.append(1440); dem.append(0); serv.append(0)

    # --- C. Scrittura File .dzn ---
    with open(filename, 'w') as f:
        f.write(f"% Instance: K={k_vehicles}, Users={n_users} (5 Locations)\n")
        f.write(f"K = {k_vehicles};\n")
        f.write(f"N_USERS = {n_users};\n")
        f.write(f"C = {capacity};\n\n")
        
        # Scrittura Matrici 5x5 (Interi)
        f.write("real_dist = [|\n")
        for row in REAL_DIST_METERS:
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        
        f.write("real_time = [|\n")
        for row in REAL_TIME_MINUTES:
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        
        # Scrittura Array
        f.write(f"node_location = {str(node_locs)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(dem)};\n")
        f.write(f"service = {str(serv)};\n")

# ==============================================================================
# MAIN - GENERAZIONE 100 ISTANZE
# ==============================================================================
if __name__ == "__main__":
    output_dir = "instances"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        
    print(f"Generazione 100 istanze in '{output_dir}'...")
    
    for i in range(1, 101):
        # Logica Crescente
        if i <= 20:   # Facili
            k = random.randint(2, 3)
            n = random.randint(2, 5)
        elif i <= 70: # Medie
            k = random.randint(4, 5)
            n = random.randint(6, 12)
        else:         # Difficili
            k = random.randint(6, 8)
            n = random.randint(13, 25)
            
        fname = f"{output_dir}/inst_{i:03d}.dzn"
        generate_dzn(fname, k, n)
        
    print("Completato.")