import random
import os
import re

# --- CONFIGURAZIONE ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE_PATH = os.path.join(SCRIPT_DIR, "parma_live.dzn")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "instances")
NUM_INSTANCES = 100 

def load_dzn_data(filepath):
    if not os.path.exists(filepath):
        print(f"ERRORE CRITICO: Non trovo il file {filepath}")
        return [], []

    with open(filepath, "r") as f:
        content = f.read()

    def parse_matrix(var_name, scale_factor=1):
        # Regex per trovare gli array 2D (formato Minizinc [| ... |])
        pattern = f"{var_name}\\s*=\\s*\\[\\|(.*?)\\|\\];"
        match = re.search(pattern, content, re.DOTALL)
        
        # Fallback per array semplici o formattazione diversa
        if not match:
             pattern = f"{var_name}\\s*=\\s*\\[(.*?)\\];"
             match = re.search(pattern, content, re.DOTALL)
        
        if not match: 
            print(f"ATTENZIONE: Variabile '{var_name}' non trovata nel file .dzn!")
            return []
        
        raw_data = match.group(1).replace('|', '')
        # Pulizia: rimuove newlines e divide per virgola
        values = [x.strip() for x in raw_data.replace('\n', ',').split(',') if x.strip()]
        
        matrix = []
        row = []
        # Ricostruiamo la matrice 11x11
        for x in values:
            val = float(x)
            val_int = int(round(val * scale_factor))
            row.append(val_int)
            
            if len(row) == 11: # Sappiamo che sono 11 nodi
                matrix.append(row)
                row = []
        return matrix

    # --- CORREZIONE QUI ---
    # 1. Usiamo i nomi corretti ("real_dist", "real_time")
    # 2. Scale factor = 1 perché i dati sono già interi (Metri e Minuti)
    print("Lettura matrice real_dist...")
    dist_matrix = parse_matrix("real_dist", scale_factor=1) 
    
    print("Lettura matrice real_time...")
    time_matrix = parse_matrix("real_time", scale_factor=1)
    
    return dist_matrix, time_matrix

def matrix_to_dzn(matrix):
    if not matrix: return "[| |]"
    rows = []
    for row in matrix:
        rows.append(", ".join(str(x) for x in row))
    return "[| " + " | ".join(rows) + " |]"

# Caricamento dati 
print(f"Caricamento dati da {INPUT_FILE_PATH}...")
REAL_DIST_INT, REAL_TIME = load_dzn_data(INPUT_FILE_PATH)

if not REAL_DIST_INT or not REAL_TIME:
    print("ERRORE: Impossibile caricare le matrici. Controlla parma_live.dzn")
    exit()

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
        stay = random.randint(60, 180) # Ho ridotto un po' lo stay per realismo
        requests.append({"dest": dest, "time": t_target, "stay": stay})

    # 1. PICKUP ANDATA (1..N)
    for r in requests:
        node_locations.append(1)         
        pickup_time = r["time"] - 15 # Stima viaggio andata
        early.append(pickup_time - 20)
        late.append(pickup_time + 10)
        demand.append(1)                 
        service.append(2)

    # 2. DROP ANDATA (N+1..2N)
    for r in requests:
        node_locations.append(r["dest"]) 
        early.append(r["time"] - 10)
        late.append(r["time"] + 15)
        demand.append(-1)                
        service.append(2)

    # 3. PICKUP RITORNO (2N+1..3N)
    for r in requests:
        node_locations.append(r["dest"]) 
        start_return = r["time"] + r["stay"]
        early.append(start_return - 10)
        late.append(start_return + 30)
        demand.append(1)                 
        service.append(2)

    # 4. DROP RITORNO (3N+1..4N)
    for r in requests:
        node_locations.append(1)         
        arrival_hub = r["time"] + r["stay"] + 15
        early.append(arrival_hub - 15)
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
        
        # Scriviamo le matrici caricate
        f.write(f"real_dist = {matrix_to_dzn(REAL_DIST_INT)};\n") 
        f.write(f"real_time = {matrix_to_dzn(REAL_TIME)};\n\n")
        
        f.write(f"node_location = {str(node_locations)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(demand)};\n")
        f.write(f"service = {str(service)};\n")

if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

print(f"Rigenerazione istanze con DISTANZE REALI (Metri/Minuti) in: {OUTPUT_DIR}")

for i in range(1, NUM_INSTANCES + 1):
    k = 2 + int(i / 15)
    t = 2 + int(i / 5) 
    generate_instance(f"inst_{i:03d}.dzn", k, t)

print("Fatto.")