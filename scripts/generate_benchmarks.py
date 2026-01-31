import random
import os
import re

# --- CONFIGURAZIONE ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE_PATH = os.path.join(SCRIPT_DIR, "parma_live.dzn")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "instances")
NUM_INSTANCES = 50 

def load_dzn_data(filepath):
    if not os.path.exists(filepath):
        print(f"ERRORE: Non trovo {filepath}")
        return [], []

    with open(filepath, "r") as f:
        content = f.read()

    def parse_matrix(var_name, scale_factor=1):
        # Regex per trovare gli array
        pattern = f"{var_name}\\s*=\\s*\\[\\|(.*?)\\|\\];"
        match = re.search(pattern, content, re.DOTALL)
        if not match:
             pattern = f"{var_name}\\s*=\\s*\\[(.*?)\\];"
             match = re.search(pattern, content, re.DOTALL)
        
        if not match: return []
        
        raw_data = match.group(1).replace('|', '')
        values = [x.strip() for x in raw_data.replace('\n', ',').split(',') if x.strip()]
        
        matrix = []
        row = []
        for x in values:
            val = float(x)
            # QUI LA MAGIA: Scaliamo e convertiamo in INTERO
            val_int = int(round(val * scale_factor))
            row.append(val_int)
            
            if len(row) == 11:
                matrix.append(row)
                row = []
        return matrix

    # Moltiplichiamo le distanze per 100 (es. 12.55 -> 1255) per togliere la virgola
    dist_matrix = parse_matrix("dist", scale_factor=100)
    time_matrix = parse_matrix("travel_time", scale_factor=1) # Il tempo è già int
    return dist_matrix, time_matrix

def matrix_to_dzn(matrix):
    rows = []
    for row in matrix:
        rows.append(", ".join(str(x) for x in row))
    return "[| " + " | ".join(rows) + " |]"

# Caricamento dati 
REAL_DIST_INT, REAL_TIME = load_dzn_data(INPUT_FILE_PATH)

def generate_instance(filename, k_cars, t_users):
    node_locations = []
    early = []
    late = []
    demand = []
    service = []
    
    requests = []
    for _ in range(t_users):
        dest = random.randint(2, 11)   
        t_target = random.randint(480, 1000) 
        stay = random.randint(120, 360)     
        requests.append({"dest": dest, "time": t_target, "stay": stay})

    # 1. PICKUP ANDATA (1..N)
    for r in requests:
        node_locations.append(1)         
        pickup_time = r["time"] - 45     
        early.append(pickup_time - 30)
        late.append(pickup_time + 30)
        demand.append(1)                 
        service.append(2)

    # 2. DROP ANDATA (N+1..2N)
    for r in requests:
        node_locations.append(r["dest"]) 
        early.append(r["time"] - 15)
        late.append(r["time"] + 30)
        demand.append(-1)                
        service.append(2)

    # 3. PICKUP RITORNO (2N+1..3N)
    for r in requests:
        node_locations.append(r["dest"]) 
        start_return = r["time"] + r["stay"]
        early.append(start_return - 15)
        late.append(start_return + 45)
        demand.append(1)                 
        service.append(2)

    # 4. DROP RITORNO (3N+1..4N)
    for r in requests:
        node_locations.append(1)         
        arrival_hub = r["time"] + r["stay"] + 30 
        early.append(arrival_hub - 30)
        late.append(1440)                
        demand.append(-1)                
        service.append(2)

    # 5. STARTS
    for _ in range(k_cars):
        node_locations.append(1)         
        early.append(0)
        late.append(1440)
        demand.append(0)                 
        service.append(0)

    # 6. ENDS
    for _ in range(k_cars):
        node_locations.append(1)         
        early.append(0)
        late.append(1440)
        demand.append(0)                 
        service.append(0)

    with open(os.path.join(OUTPUT_DIR, filename), "w") as f:
        f.write(f"K = {k_cars};\n")
        f.write(f"N_USERS = {t_users};\n")
        f.write(f"C = 4;\n\n")
        
        # Ora scriviamo la matrice INT
        f.write(f"real_dist = {matrix_to_dzn(REAL_DIST_INT)};\n") 
        f.write(f"real_time = {matrix_to_dzn(REAL_TIME)};\n\n")
        
        f.write(f"node_location = {str(node_locations)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(demand)};\n")
        f.write(f"service = {str(service)};\n")

if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

print(f"Rigenerazione istanze con DISTANZE INTERE in: {OUTPUT_DIR}")

for i in range(1, NUM_INSTANCES + 1):
    k = 2 + int(i / 15)
    t = 2 + int(i / 5) 
    generate_instance(f"inst_{i:03d}.dzn", k, t)

print("Fatto.")