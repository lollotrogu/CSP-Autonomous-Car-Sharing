import random
import os
import math

# ==============================================================================
# DATI GEOGRAFICI (3 Cluster Urbani - Distanze Reali)
# ==============================================================================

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
# CLUSTER AD ALTA DENSITÀ
ZONES = {
    "OVEST": [4, 8],      # Ospedale, EFSA
    "EST":   [5, 6, 10],  # Barilla, Stadio, Cittadella
    "CENTRO": [2, 3, 7, 9]# Stazione, DUC, Pilotta, Teatro
}

SPEED_MPM = 333 # ~20 km/h

def calculate_time_matrix(dist_matrix):
    size = len(dist_matrix)
    time_matrix = [[0] * size for _ in range(size)]
    for i in range(size):
        for j in range(size):
            if i == j: time_matrix[i][j] = 0
            else: time_matrix[i][j] = int(math.ceil(dist_matrix[i][j] / SPEED_MPM))
    return time_matrix

REAL_TIME_MINUTES = calculate_time_matrix(REAL_DIST_METERS)

# ==============================================================================
# CONFIGURAZIONE TURNI CON CUSCINETTO (BUFFER)
# ==============================================================================
# Garage Open: Quando i veicoli possono iniziare a muoversi dalla Hub
# Appt Start: Quando iniziano i primi appuntamenti dai clienti
# Differenza 30 min = Sicurezza totale per il viaggio di andata.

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

# ==============================================================================
# BILANCIAMENTO ZONE
# ==============================================================================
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
# ==============================================================================
# BILANCIAMENTO ORARI
# ==============================================================================
def get_smoothed_time_slots(n_users, start_min, end_min, step=15):
    """
    Crea una lista di orari distribuiti equamente.
    Invece di 50 persone a caso (che potrebbero finire tutte alle 15:00),
    crea slot garantiti: 5 alle 15:00, 5 alle 15:15, ecc.
    """
    duration = end_min - start_min
    n_slots = (duration // step) + 1 # Es. 120 min / 15 = 8 slot + 1 finale
    
    # Quanti utenti per ogni slot temporale?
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
        
    # Mescoliamo il mazzo così non diamo i primi orari solo ai primi utenti
    random.shuffle(time_pool)
    
    # Se per arrotondamenti la lista è più corta/lunga, aggiustiamo
    return time_pool[:n_users]

# ==============================================================================
# GENERATORE
# ==============================================================================
def generate_dzn(filename, k_vehicles, n_users, capacity=4):
    raw_requests = []
    balanced_zones = get_balanced_zone_pool(n_users)
    
    # --- NOVITÀ: Creiamo i pool di orari bilanciati PRIMA del ciclo ---
    n_am = n_users // 2
    n_pm = n_users - n_am
    
    # Pool Mattina (es. 07:30 - 09:30)
    times_am = get_smoothed_time_slots(n_am, SHIFT_AM["appt_start"], SHIFT_AM["appt_end"], step=15)
    
    # Pool Pomeriggio (es. 15:00 - 17:00)
    times_pm = get_smoothed_time_slots(n_pm, SHIFT_PM["appt_start"], SHIFT_PM["appt_end"], step=15)
    
    # Indici per pescare dai pool
    idx_am = 0
    idx_pm = 0
    
    for i in range(n_users):

        shift = SHIFT_AM if i < n_am else SHIFT_PM

        
        # ... (scelta zona resta uguale) ...
        zone_name = balanced_zones[i]
        dest_node_idx = random.choice(ZONES[zone_name]) - 1 
        dest_node_id = dest_node_idx + 1
        origin_node_id = 1 
        
        # --- ASSEGNAZIONE ORARIO SPALMATO ---
        if shift["label"] == "AM":
            y = times_am[idx_am]
            idx_am += 1
        else:
            y = times_pm[idx_pm]
            idx_pm += 1
            
        
        travel_out = REAL_TIME_MINUTES[origin_node_id-1][dest_node_id-1]
        travel_back = REAL_TIME_MINUTES[dest_node_id-1][origin_node_id-1]
        
        arrival_at_dest = y 
        
        # 2. RITORNO (Backward Scheduling)
        deadline_home = shift["hard_deadline"]
        latest_departure = deadline_home - travel_back - 10 
        max_stay = max(30, latest_departure - arrival_at_dest)
        z = random.randint(30, max_stay)
        
        raw_requests.append({
            'id': i, 'orig': origin_node_id, 'dest': dest_node_id,
            'zone': zone_name, 'shift_label': shift['label'],
            'y': y, 'z': z,
            'ret_start': arrival_at_dest + z,
            'travel_out': travel_out, 'travel_back': travel_back,
            'deadline': deadline_home,
            'garage_open': shift['garage_open'] # Ci serve per l'Early Time
        })

    # SORTING CRUCIALE
    raw_requests.sort(key=lambda x: (x['shift_label'], x['zone'], x['dest']))
    
    node_locs, early, late, dem, serv = [], [], [], [], []
    
    # PICKUP ANDATA
    for r in raw_requests:
        node_locs.append(r['orig'])
        
        departure_time = r['y'] - r['travel_out']
        
        # EARLY: Il veicolo può partire dal momento in cui apre il garage (14:30 o 07:00)
        # Ma non prima di 30 minuti dalla partenza necessaria (finestra ragionevole)
        # Usiamo max(Garage Open, Partenza - 30)
        early.append(max(r['garage_open'], departure_time - 30))
        
        # LATE: Deve partire esattamente per arrivare a y
        late.append(departure_time) 
        
        dem.append(1); serv.append(0)

    # DROP ANDATA
    for r in raw_requests:
        node_locs.append(r['dest'])
        early.append(r['y'] - 30)
        late.append(r['y'])
        dem.append(-1); serv.append(0)

    # PICKUP RITORNO
    for r in raw_requests:
        node_locs.append(r['dest'])
        early.append(r['ret_start'])
        max_pick = r['deadline'] - r['travel_back']
        late.append(min(r['ret_start'] + 30, max_pick)) 
        dem.append(1); serv.append(0)

    # DROP RITORNO
    for r in raw_requests:
        node_locs.append(r['orig'])
        ideal_arr = r['ret_start'] + r['travel_back']
        early.append(ideal_arr)
        late.append(min(ideal_arr + 60, r['deadline']))
        dem.append(-1); serv.append(0)

    # VEICOLI
    for _ in range(k_vehicles * 2): 
        node_locs.append(1); early.append(0); late.append(1440); dem.append(0); serv.append(0)

    # SCRITTURA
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
    
    # 2. Vai alla cartella superiore (il genitore di 'scripts')
    parent_dir = os.path.dirname(script_dir)
    
    # 3. Definisci il percorso della cartella di output lì dentro
    out_dir = os.path.join(parent_dir, "instances_buffer")

    # Crea la cartella se non esiste
    if not os.path.exists(out_dir): 
        os.makedirs(out_dir)

    random.seed(42)
    
    # Generazione Test
    
    for i in range(100):
        # N_USERS: Parte da 4 e aumenta di 1 ogni 2 istanze.
        # i=0,1 -> n=4;  i=2,3 -> n=5; ... i=98,99 -> n=53
        n = 4 + (i // 2)
        
        # K_VEHICLES: Parte da 2 e arriva a 9, distribuito equamente.
        # Abbiamo 8 valori possibili (da 2 a 9). Dividiamo 100 istanze in 8 gruppi.
        k = 2 + (i * 8) // 100
        

            
        fname = f"{out_dir}/inst_{i+1:03d}.dzn"
        generate_dzn(fname, k, n)

    print("Istanze generate. Appuntamenti start 15:00 (PM) e 07:30 (AM). Buffer OK.")
