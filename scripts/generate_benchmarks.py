import random
import os
import re

# --- CONFIGURAZIONE ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE_PATH = os.path.join(SCRIPT_DIR, "parma_live.dzn")
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "instances")
NUM_INSTANCES = 50  # Puoi metterne 100 se vuoi

# --- FUNZIONI DI LETTURA E FORMATTAZIONE ---
def load_dzn_data(filepath):
    if not os.path.exists(filepath):
        print(f"ERRORE: Non trovo {filepath}")
        return [], []

    with open(filepath, "r") as f:
        content = f.read()

    def parse_matrix(var_name, is_float=False):
        # Regex robusta per trovare array 2D in formato MiniZinc
        pattern = f"{var_name}\\s*=\\s*\\[\\|(.*?)\\|\\];"
        match = re.search(pattern, content, re.DOTALL)
        if not match:
             pattern = f"{var_name}\\s*=\\s*\\[(.*?)\\];"
             match = re.search(pattern, content, re.DOTALL)
        
        if not match: return []
        
        raw_data = match.group(1).replace('|', '')
        # Pulisce e splitta
        values = [x.strip() for x in raw_data.replace('\n', ',').split(',') if x.strip()]
        
        # Ricostruisce la matrice 11x11
        matrix = []
        row = []
        for x in values:
            row.append(float(x) if is_float else int(x))
            if len(row) == 11:
                matrix.append(row)
                row = []
        return matrix

    dist_matrix = parse_matrix("dist", is_float=True)
    time_matrix = parse_matrix("travel_time", is_float=False)
    return dist_matrix, time_matrix

def matrix_to_dzn(matrix):
    """Formatta la matrice per il file .dzn [| ... | ... |]"""
    rows = []
    for row in matrix:
        rows.append(", ".join(str(x) for x in row))
    return "[| " + " | ".join(rows) + " |]"

# Caricamento dati statici (Mappa Parma)
REAL_DIST, REAL_TIME = load_dzn_data(INPUT_FILE_PATH)

# --- GENERAZIONE ISTANZA ---
def generate_instance(filename, k_cars, t_users):
    
    # Strutture dati
    node_locations = []
    early = []
    late = []
    demand = []
    service = []
    
    # Generiamo le richieste astratte per ogni utente
    requests = []
    for _ in range(t_users):
        dest = random.randint(2, 11)   # Destinazione casuale (non Hub)
        t_target = random.randint(480, 1000) # Orario target andata (es. 08:00 - 16:00)
        stay = random.randint(120, 360)      # Durata permanenza (2h - 6h)
        requests.append({"dest": dest, "time": t_target, "stay": stay})

    # =========================================================================
    # COSTRUZIONE ARRAY SEQUENZIALI (Deve matchare 1..N, N+1..2N, ecc.)
    # =========================================================================

    # 1. PICKUP ANDATA (Indices 1..N) - Presso Hub
    for r in requests:
        node_locations.append(1)         # Hub
        # Deve essere pronto un po' prima dell'arrivo target
        pickup_time = r["time"] - 45     
        early.append(pickup_time - 30)
        late.append(pickup_time + 30)
        demand.append(1)                 # Sale
        service.append(2)

    # 2. DROP ANDATA (Indices N+1..2N) - Presso Destinazione
    for r in requests:
        node_locations.append(r["dest"]) # Destinazione
        # Target time
        early.append(r["time"] - 15)
        late.append(r["time"] + 30)
        demand.append(-1)                # Scende
        service.append(2)

    # 3. PICKUP RITORNO (Indices 2N+1..3N) - Presso Destinazione
    for r in requests:
        node_locations.append(r["dest"]) # Destinazione
        # Tempo di ripartenza = Arrivo + Sosta
        start_return = r["time"] + r["stay"]
        early.append(start_return - 15)
        late.append(start_return + 45)
        demand.append(1)                 # Sale
        service.append(2)

    # 4. DROP RITORNO (Indices 3N+1..4N) - Presso Hub
    for r in requests:
        node_locations.append(1)         # Hub
        # Arrivo previsto all'Hub
        arrival_hub = r["time"] + r["stay"] + 30 # Stima viaggio ritorno
        early.append(arrival_hub - 30)
        late.append(1440)                # Fine giornata (largo)
        demand.append(-1)                # Scende
        service.append(2)

    # 5. STARTS (Indices 4N+1 .. 4N+K)
    for _ in range(k_cars):
        node_locations.append(1)         # Hub
        early.append(0)
        late.append(1440)
        demand.append(0)                 # Carico nullo alla creazione
        service.append(0)

    # 6. ENDS (Indices 4N+K+1 .. 4N+2K)
    for _ in range(k_cars):
        node_locations.append(1)         # Hub
        early.append(0)
        late.append(1440)
        demand.append(0)                 # Carico nullo alla fine
        service.append(0)

    # --- SCRITTURA FILE .DZN ---
    with open(os.path.join(OUTPUT_DIR, filename), "w") as f:
        f.write(f"K = {k_cars};\n")
        f.write(f"N_USERS = {t_users};\n")
        f.write(f"C = 4;\n\n")
        
        # Matrici statiche
        f.write(f"real_dist = {matrix_to_dzn(REAL_DIST)};\n")
        f.write(f"real_time = {matrix_to_dzn(REAL_TIME)};\n\n")
        
        # Array dinamici
        f.write(f"node_location = {str(node_locations)};\n")
        f.write(f"early_time = {str(early)};\n")
        f.write(f"late_time = {str(late)};\n")
        f.write(f"demand = {str(demand)};\n")
        f.write(f"service = {str(service)};\n")

# --- MAIN LOOP ---
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

print(f"Generazione istanze allineate al modello in: {OUTPUT_DIR}")

for i in range(1, NUM_INSTANCES + 1):
    # Logica complessità incrementale
    # K (auto) aumenta ogni 15 istanze
    # T (utenti) aumenta gradualmente
    k = 2 + int(i / 15)
    t = 2 + int(i / 5)  # Parte da 2 utenti, sale piano
    
    filename = f"inst_{i:03d}.dzn"
    generate_instance(filename, k, t)
    
    # Debug print per la prima istanza
    if i == 1:
        print(f" -> Generata {filename}: K={k}, Users={t} (Totale Eventi attesi: {4*t + 2*k})")

print("Fatto. Ora puoi lanciare il benchmark.")