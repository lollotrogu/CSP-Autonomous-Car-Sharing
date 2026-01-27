import random
import os
import re

# --- CONFIGURAZIONE FILE INPUT ---
INPUT_FILE_PATH = os.path.join("scripts", "parma_live.dzn")
OUTPUT_DIR = "instances" # As""sicuriamoci che vada nella cartella corretta
NUM_INSTANCES = 100

def load_dzn_data(filepath):
    """Legge i dati dal file parma_live.dzn"""
    if not os.path.exists(filepath):
        # Fallback: se lo script è nella stessa cartella di parma_live
        filepath = "parma_live.dzn"
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Errore: Impossibile trovare {filepath}")

    with open(filepath, "r") as f:
        content = f.read()

    def parse_matrix(var_name, is_float=False):
        pattern = f"{var_name}\\s*=\\s*\\[\\|(.*?)\\|\\];"
        match = re.search(pattern, content, re.DOTALL)
        if not match:
            raise ValueError(f"Variabile '{var_name}' non trovata.")
        
        raw_data = match.group(1)
        rows_str = raw_data.split('|')
        matrix = []
        for row_str in rows_str:
            if not row_str.strip(): continue
            values = []
            for x in row_str.split(','):
                x = x.strip()
                if x:
                    values.append(float(x) if is_float else int(x))
            if values:
                matrix.append(values)
        return matrix

    dist_matrix = parse_matrix("dist", is_float=True)
    time_matrix = parse_matrix("travel_time", is_float=False)
    return dist_matrix, time_matrix

def matrix_to_dzn(matrix):
    """
    Formatta correttamente una lista di liste Python in formato MiniZinc 2D.
    Input: [[1, 2], [3, 4]]
    Output: "[| 1, 2 | 3, 4 |]"
    """
    rows = []
    for row in matrix:
        # Converte ogni elemento in stringa e unisce con virgola
        rows.append(", ".join(str(x) for x in row))
    # Unisce le righe con il separatore verticale
    return "[| " + " | ".join(rows) + " |]"

# --- CARICAMENTO DATI ---
REAL_DIST, REAL_TIME = load_dzn_data(INPUT_FILE_PATH)

def generate_instance(filename, k_cars, t_users):
    node_locations = []
    early = []
    late = []
    demand = []
    service = []
    
    user_requests = [] 

    # 1. Genera Richieste
    for _ in range(t_users):
        dest_loc = random.randint(2, 11) 
        req_arrival_time = random.randint(480, 1140) 
        stay_duration = random.randint(60, 240)
        user_requests.append({"dest": dest_loc, "y": req_arrival_time, "z": stay_duration})

    # 2. Outbound
    for req in user_requests:
        y = req["y"]
        node_locations.append(req["dest"]) 
        early.append(y - 30)
        late.append(y)
        demand.append(-1)
        service.append(2)

    # 3. Inbound
    for req in user_requests:
        y = req["y"]
        z = req["z"]
        departure_time = y + z
        node_locations.append(req["dest"]) 
        early.append(departure_time)       
        late.append(departure_time + 30)   
        demand.append(1)  
        service.append(2) 

    # 4. Start Depots
    for _ in range(k_cars):
        node_locations.append(1)
        early.append(0)
        late.append(1440)
        demand.append(0)
        service.append(0)

    # 5. End Depots
    for _ in range(k_cars):
        node_locations.append(1)
        early.append(0)
        late.append(1440)
        demand.append(0)
        service.append(0)

    # Scrittura file
    with open(os.path.join(OUTPUT_DIR, filename), "w") as f:
        f.write(f"K = {k_cars};\n")
        f.write(f"N_USERS = {t_users};\n")
        f.write(f"C = 4;\n\n")
        
        # USA LA NUOVA FUNZIONE DI FORMATTAZIONE QUI:
        f.write(f"real_dist = {matrix_to_dzn(REAL_DIST)};\n")
        f.write(f"real_time = {matrix_to_dzn(REAL_TIME)};\n\n")
        
        f.write(f"node_location = {str(node_locations)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(demand)};\n")
        f.write(f"service = {str(service)};\n")

# --- MAIN ---
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

print(f"Rigenerazione istanze corrette in {OUTPUT_DIR}...")
for i in range(1, NUM_INSTANCES + 1):
    k = 2 + int(i / 15)
    t = 3 + int(i / 3.5)
    generate_instance(f"inst_{i:03d}.dzn", k, t)

print("Fatto! Ora puoi rilanciare MiniZinc.")