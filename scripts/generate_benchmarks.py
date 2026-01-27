import random
import os
import re # Modulo per le espressioni regolari (necessario per il parsing)

# --- CONFIGURAZIONE FILE INPUT ---
INPUT_FILE_PATH = os.path.join("scripts", "parma_live.dzn")
OUTPUT_DIR = "instances"
NUM_INSTANCES = 100

def load_dzn_data(filepath):
    """
    Legge il file .dzn generato dallo script precedente e estrae 
    le matrici dist e travel_time convertendole in liste Python.
    """
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Errore: Il file {filepath} non esiste. Generalo prima!")

    with open(filepath, "r") as f:
        content = f.read()

    # Funzione helper per parsare una matrice MiniZinc 2D [| ... | ... |]
    def parse_matrix(var_name, is_float=False):
        # Cerca: var_name = [| contenuto |];
        # re.DOTALL permette al . di catturare anche le nuove righe
        pattern = f"{var_name}\\s*=\\s*\\[\\|(.*?)\\|\\];"
        match = re.search(pattern, content, re.DOTALL)
        
        if not match:
            raise ValueError(f"Impossibile trovare la variabile '{var_name}' nel file {filepath}")

        raw_data = match.group(1)
        # In MiniZinc le righe sono separate da '|'
        # Rimuoviamo eventuali spazi extra
        rows_str = raw_data.split('|')
        
        matrix = []
        for row_str in rows_str:
            if not row_str.strip(): continue # Salta righe vuote
            
            # Divide per virgola e converte
            values = []
            for x in row_str.split(','):
                x = x.strip()
                if x:
                    if is_float:
                        values.append(float(x))
                    else:
                        values.append(int(x))
            if values:
                matrix.append(values)
        return matrix

    print(f"Lettura dati da: {filepath}...")
    # Parsing delle due matrici
    # Nel file input si chiamano 'dist' e 'travel_time'
    dist_matrix = parse_matrix("dist", is_float=True)
    time_matrix = parse_matrix("travel_time", is_float=False)
    
    print(f" -> Caricata matrice distanze: {len(dist_matrix)}x{len(dist_matrix[0])}")
    print(f" -> Caricata matrice tempi: {len(time_matrix)}x{len(time_matrix[0])}")
    
    return dist_matrix, time_matrix

# --- CARICAMENTO DATI ---
# Ora le variabili non sono più hardcoded, ma lette dal file
REAL_DIST, REAL_TIME = load_dzn_data(INPUT_FILE_PATH)


def generate_instance(filename, k_cars, t_users):
    """Genera un file .dzn con richieste casuali"""
    
    node_locations = []
    early = []
    late = []
    demand = []
    service = []
    
    user_requests = [] 

    # --- 1. Genera e Salva le Richieste Utente (y e z) ---
    for _ in range(t_users):
        dest_loc = random.randint(2, 11) # Da 2 a 11 (Hub escluso)
        
        # y: Orario arrivo richiesto (es. 09:00 = 540 min)
        req_arrival_time = random.randint(480, 1140) 
        
        # z: Durata sosta (es. 2 ore = 120 min)
        stay_duration = random.randint(60, 240)
        
        user_requests.append({
            "dest": dest_loc,
            "y": req_arrival_time,
            "z": stay_duration
        })

    # --- 2. Costruisci TASK OUTBOUND (Andata) ---
    for req in user_requests:
        y = req["y"]
        node_locations.append(req["dest"]) 
        early.append(y - 30)
        late.append(y)
        demand.append(-1)
        service.append(2)

    # --- 3. Costruisci TASK INBOUND (Ritorno) ---
    for req in user_requests:
        y = req["y"]
        z = req["z"]
        departure_time = y + z
        
        node_locations.append(req["dest"]) 
        early.append(departure_time)       
        late.append(departure_time + 30)   
        demand.append(1)  
        service.append(2) 

    # --- 4. DEPOSITI START ---
    for _ in range(k_cars):
        node_locations.append(1) # Hub
        early.append(0)
        late.append(1440)
        demand.append(0)
        service.append(0)

    # --- 5. DEPOSITI END ---
    for _ in range(k_cars):
        node_locations.append(1) # Hub
        early.append(0)
        late.append(1440)
        demand.append(0)
        service.append(0)

    # Scrittura file
    with open(os.path.join(OUTPUT_DIR, filename), "w") as f:
        f.write(f"K = {k_cars};\n")
        f.write(f"N_USERS = {t_users};\n")
        f.write(f"C = 4;\n\n")
        
        # Scriviamo le matrici lette dal file input
        # Nota: nel modello MiniZinc si chiamano real_dist e real_time
        f.write(f"real_dist = {str(REAL_DIST).replace('[', '|').replace(']', '|')};\n")
        f.write(f"real_time = {str(REAL_TIME).replace('[', '|').replace(']', '|')};\n\n")
        
        f.write(f"node_location = {str(node_locations)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(demand)};\n")
        f.write(f"service = {str(service)};\n")

# --- MAIN ---
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

print(f"Inizio generazione {NUM_INSTANCES} istanze nella cartella '{OUTPUT_DIR}'...")
for i in range(1, NUM_INSTANCES + 1):
    k = 2 + int(i / 15)
    t = 3 + int(i / 3.5)
    generate_instance(f"inst_{i:03d}.dzn", k, t)

print("Generazione completata con successo!")