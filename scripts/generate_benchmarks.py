import random  # Per generazione casuale controllata (con seed)
import os      # Per operazioni su filesystem (creazione cartelle)
import math    # Per ceil() nel calcolo tempi di percorrenza

# ==============================================================================
# DATI GEOGRAFICI (3 Cluster Urbani - Distanze Reali)
# ==============================================================================
# Matrice simmetrica 10x10 delle distanze in METRI tra le 10 zone di Parma.
# Indici: 1=Hub, 2=Stazione, 3=DUC, 4=Ospedale, 5=Barilla,
#         6=Stadio, 7=Pilotta, 8=EFSA, 9=Teatro, 10=Cittadella
# Esempio: REAL_DIST_METERS[0][3] = 2400m = distanza Hub -> Ospedale
REAL_DIST_METERS = [
    [0,    1600,  1800,  2400,  1400,  2000,  1000,  1800,  1200,  1700], # 1. Hub (deposito centrale)
    [1600,    0,   900,  2800,  1800,  2500,  1000,   900,  1200,  3000], # 2. Stazione (cluster CENTRO)
    [1800,  900,     0,  3500,  1200,  1500,  1100,  1900,  1300,  2500], # 3. DUC (cluster CENTRO)
    [2400, 2800,  3500,     0,  2600,  3500,  2000,  1500,  2200,  3200], # 4. Ospedale (cluster OVEST)
    [1400, 1800,  1200,  2600,     0,   900,  1500,  2500,  1600,  1500], # 5. Barilla (cluster EST)
    [2000, 2500,  1500,  3500,   900,     0,  1800,  2900,  2000,  1200], # 6. Stadio (cluster EST)
    [1000, 1000,  1100,  2000,  1500,  1800,     0,  1600,   500,  2200], # 7. Pilotta (cluster CENTRO)
    [1800,  900,  1900,  1500,  2500,  2900,  1600,     0,  1400,  3400], # 8. EFSA (cluster OVEST)
    [1200, 1200,  1300,  2200,  1600,  2000,   500,  1400,     0,  2400], # 9. Teatro (cluster CENTRO)
    [1700, 3000,  2500,  3200,  1500,  1200,  2200,  3400,  2400,     0]  # 10. Cittadella (cluster EST)
]

# Raggruppamento delle 10 zone in 3 cluster geografici di domanda.
# Le zone sono indicate con indice 1-based (come nel modello MiniZinc).
ZONES = {
    "OVEST": [4, 8],       # Ospedale, EFSA — polo sanitario/istituzionale
    "EST":   [5, 6, 10],   # Barilla, Stadio, Cittadella — polo industriale/sportivo
    "CENTRO": [2, 3, 7, 9] # Stazione, DUC, Pilotta, Teatro — centro storico
}

# Velocità media urbana: 20 km/h = 333 metri al minuto.
# Usata per convertire distanze in tempi di percorrenza.
SPEED_MPM = 333

def calculate_time_matrix(dist_matrix):
    """Converte la matrice distanze (metri) in matrice tempi (minuti interi, arrotondati per eccesso)."""
    size = len(dist_matrix)                          # 10 zone
    time_matrix = [[0] * size for _ in range(size)]  # Inizializza matrice 10x10 a zero
    for i in range(size):
        for j in range(size):
            if i == j: 
                time_matrix[i][j] = 0                # Distanza da sé stessi = 0 minuti
            else: 
                # ceil(distanza / velocità) = tempo minimo di percorrenza in minuti
                # Es: 1800m / 333 m/min = 5.4 -> ceil -> 6 minuti
                time_matrix[i][j] = int(math.ceil(dist_matrix[i][j] / SPEED_MPM))
    return time_matrix

# Calcolo una volta sola: matrice tempi usata in tutto il generatore
REAL_TIME_MINUTES = calculate_time_matrix(REAL_DIST_METERS)

# ==============================================================================
# CONFIGURAZIONE TURNI CON CUSCINETTO (BUFFER)
# ==============================================================================
# Ogni turno ha 4 parametri chiave:
#   garage_open: quando i veicoli possono iniziare a muoversi dall'Hub
#   appt_start:  quando iniziano i primi appuntamenti (= garage_open + 30 min buffer)
#   appt_end:    quando finiscono gli ultimi appuntamenti
#   hard_deadline: entro quando TUTTI gli utenti devono essere rientrati all'Hub
# Il buffer di 30 min tra garage_open e appt_start garantisce che il viaggio
# più lungo della rete (~11 min) sia sempre coperto con margine.

SHIFT_AM = { 
    "garage_open": 420,   # 07:00 — i veicoli partono dall'Hub
    "appt_start": 450,    # 07:30 — primi appuntamenti a destinazione
    "appt_end": 570,      # 09:30 — ultimi appuntamenti a destinazione
    "hard_deadline": 840,  # 14:00 — tutti rientrati all'Hub
    "label": "AM"          # Etichetta per il sorting
}

SHIFT_PM = { 
    "garage_open": 870,    # 14:30 — i veicoli partono dall'Hub
    "appt_start": 900,    # 15:00 — primi appuntamenti a destinazione
    "appt_end": 1020,     # 17:00 — ultimi appuntamenti a destinazione
    "hard_deadline": 1200, # 20:00 — tutti rientrati all'Hub
    "label": "PM"          # Etichetta per il sorting
}

# ==============================================================================
# BILANCIAMENTO ZONE
# ==============================================================================
def get_balanced_zone_pool(n_users):
    """
    Crea una lista di n_users assegnazioni di zona, distribuite equamente
    tra i 3 cluster (OVEST, EST, CENTRO) per ciascun turno (AM, PM).
    
    Esempio con 12 utenti: 6 AM + 6 PM, ciascun gruppo ha 2 OVEST + 2 EST + 2 CENTRO.
    Questo evita che un cluster venga sovraccaricato per puro caso.
    """
    zones = list(ZONES.keys())   # ["OVEST", "EST", "CENTRO"]
    n_zones = len(zones)         # 3 cluster
    n_am = n_users // 2          # Metà utenti nel turno mattina
    n_pm = n_users - n_am        # L'altra metà (o +1 se dispari) nel pomeriggio
    
    def create_sub_pool(count):
        """Crea un pool di 'count' zone bilanciate tra i 3 cluster."""
        pool = []
        base = count // n_zones       # Quanti utenti garantiti per cluster (es. 6//3 = 2)
        remainder = count % n_zones   # Utenti extra da distribuire (es. 7%3 = 1)
        # Assegna 'base' utenti a ciascun cluster
        for z in zones: 
            pool.extend([z] * base)
        # Distribuisce gli extra scegliendo cluster casuali senza ripetizione
        if remainder > 0: 
            pool.extend(random.sample(zones, remainder))
        # Mescola per non dare sempre lo stesso ordine
        random.shuffle(pool)
        return pool

    # Concatena pool AM + pool PM: i primi n_am elementi saranno per il turno AM
    return create_sub_pool(n_am) + create_sub_pool(n_pm)

# ==============================================================================
# BILANCIAMENTO ORARI
# ==============================================================================
def get_smoothed_time_slots(n_users, start_min, end_min, step=15):
    """
    Distribuisce n_users orari in modo uniforme nella finestra [start_min, end_min].
    
    Problema: con random.randint, molti utenti finirebbero nello stesso minuto,
    creando colli di bottiglia artificiali che bloccano il solver.
    
    Soluzione: creiamo slot ogni 'step' minuti (default 15) e assegniamo
    un numero uguale di utenti per slot. Es. con 9 utenti e 9 slot:
    1 utente alle 15:00, 1 alle 15:15, 1 alle 15:30, ecc.
    """
    duration = end_min - start_min                    # Durata totale della finestra (es. 120 min)
    n_slots = (duration // step) + 1                  # Numero di slot (es. 120/15 + 1 = 9 slot)
    
    users_per_slot = n_users // n_slots               # Utenti garantiti per slot (es. 25//9 = 2)
    remainder = n_users % n_slots                     # Utenti extra (es. 25%9 = 7)
    
    time_pool = []
    current_time = start_min                          # Partiamo dal primo slot (es. 900 = 15:00)
    
    for _ in range(n_slots):
        # Aggiungi 'count' copie di questo orario al pool
        # I primi 'remainder' slot ricevono un utente in più
        count = users_per_slot + (1 if remainder > 0 else 0)
        if remainder > 0: 
            remainder -= 1
        
        time_pool.extend([current_time] * count)      # Es: [900, 900, 900] = 3 utenti alle 15:00
        current_time += step                           # Avanza al prossimo slot (es. 900 -> 915)
        
        if current_time > end_min: 
            break  # Non superare la fine della finestra
        
    # Mescola per evitare correlazione ordine utente <-> orario
    random.shuffle(time_pool)
    
    # Taglia alla lunghezza esatta (sicurezza contro arrotondamenti)
    return time_pool[:n_users]

# ==============================================================================
# GENERATORE PRINCIPALE
# ==============================================================================
def generate_dzn(filename, k_vehicles, n_users, capacity=4):
    """
    Genera un file .dzn completo per il modello ACS MiniZinc.
    
    Parametri:
        filename:   percorso del file di output
        k_vehicles: numero di veicoli (K)
        n_users:    numero di utenti (N)
        capacity:   posti per veicolo (C), default 4
    
    Il file conterrà: K, N_USERS, C, real_dist, real_time,
    node_location, early_time, late_time, demand, service.
    """
    raw_requests = []                                  # Lista di tutte le richieste utente
    balanced_zones = get_balanced_zone_pool(n_users)   # Pool zone bilanciate [AM..., PM...]
    
    # --- Creiamo i pool di orari bilanciati PRIMA del ciclo ---
    n_am = n_users // 2                                # Utenti turno mattina
    n_pm = n_users - n_am                              # Utenti turno pomeriggio
    
    # Pool di orari spalmati per ciascun turno
    times_am = get_smoothed_time_slots(n_am, SHIFT_AM["appt_start"], SHIFT_AM["appt_end"], step=15)
    times_pm = get_smoothed_time_slots(n_pm, SHIFT_PM["appt_start"], SHIFT_PM["appt_end"], step=15)
    
    # Contatori per pescare sequenzialmente dai pool
    idx_am = 0
    idx_pm = 0
    
    # --- CICLO PRINCIPALE: genera una richiesta per ogni utente ---
    for i in range(n_users):
        # I primi n_am utenti vanno nel turno AM, gli altri nel PM
        shift = SHIFT_AM if i < n_users / 2 else SHIFT_PM
        
        # Pesca la zona dal pool bilanciato (il pool è già mescolato)
        zone_name = balanced_zones[i]
        # Sceglie una zona specifica all'interno del cluster
        # Es: cluster CENTRO -> scelta casuale tra [2, 3, 7, 9]
        dest_node_idx = random.choice(ZONES[zone_name]) - 1  # Indice 0-based per la matrice
        dest_node_id = dest_node_idx + 1                      # Indice 1-based per MiniZinc
        origin_node_id = 1                                     # Tutti partono dall'Hub (zona 1)
        
        # --- Assegnazione orario dal pool spalmato ---
        if shift["label"] == "AM":
            y = times_am[idx_am]   # Orario appuntamento a destinazione (es. 480 = 08:00)
            idx_am += 1
        else:
            y = times_pm[idx_pm]   # Orario appuntamento a destinazione (es. 945 = 15:45)
            idx_pm += 1
        
        # Tempi di viaggio Hub->destinazione e destinazione->Hub (dalla matrice precalcolata)
        travel_out = REAL_TIME_MINUTES[origin_node_id-1][dest_node_id-1]   # Andata
        travel_back = REAL_TIME_MINUTES[dest_node_id-1][origin_node_id-1]  # Ritorno (simmetrico)
        
        # L'utente arriva a destinazione all'istante y (il suo appuntamento)
        arrival_at_dest = y 
        
        # --- RITORNO: Backward Scheduling ---
        # Calcoliamo quando l'utente può ripartire, dato che deve rientrare entro deadline
        deadline_home = shift["hard_deadline"]                  # Es: 1200 = 20:00 per turno PM
        latest_departure = deadline_home - travel_back - 10     # Ultima partenza possibile (-10 min margine)
        max_stay = max(30, latest_departure - arrival_at_dest)  # Sosta massima (almeno 30 min)
        z = random.randint(30, max_stay)                        # Durata sosta casuale [30, max_stay]
        
        # Salva tutti i dati della richiesta
        raw_requests.append({
            'id': i,                          # Indice utente
            'orig': origin_node_id,           # Sempre Hub (1)
            'dest': dest_node_id,             # Zona destinazione (2-10)
            'zone': zone_name,                # Nome cluster (per sorting)
            'shift_label': shift['label'],    # "AM" o "PM" (per sorting)
            'y': y,                           # Orario appuntamento a destinazione
            'z': z,                           # Durata sosta a destinazione
            'ret_start': arrival_at_dest + z, # Istante inizio ritorno = arrivo + sosta
            'travel_out': travel_out,         # Tempo viaggio andata (minuti)
            'travel_back': travel_back,       # Tempo viaggio ritorno (minuti)
            'deadline': deadline_home,        # Deadline rientro Hub
            'garage_open': shift['garage_open']  # Apertura garage (per early_time pickup)
        })

    # --- SORTING CRUCIALE ---
    # Ordina per turno, poi cluster, poi destinazione.
    # Utenti con stessa destinazione finiscono adiacenti -> favorisce ride-sharing nel solver.
    raw_requests.sort(key=lambda x: (x['shift_label'], x['zone'], x['dest']))
    
    # Array di output: verranno scritti nel .dzn
    node_locs, early, late, dem, serv = [], [], [], [], []
    
    # ===================== BLOCCO 1: PICKUP ANDATA (indici 1..N) =====================
    # L'utente sale sul veicolo all'Hub per andare a destinazione
    for r in raw_requests:
        node_locs.append(r['orig'])                    # Posizione: Hub (1)
        
        # Orario di partenza necessario: deve arrivare a y, quindi parte y - viaggio
        departure_time = r['y'] - r['travel_out']
        
        # EARLY: il veicolo può partire da quando apre il garage,
        # ma non troppo presto (al max 30 min prima della partenza necessaria)
        early.append(max(r['garage_open'], departure_time - 30))
        
        # LATE: deve partire AL PIÙ TARDI a departure_time per arrivare puntuale
        late.append(departure_time) 
        
        dem.append(1)   # Demand +1: un passeggero sale
        serv.append(0)  # Nessun tempo di servizio extra

    # ===================== BLOCCO 2: DROP ANDATA (indici N+1..2N) =====================
    # L'utente scende dal veicolo a destinazione
    for r in raw_requests:
        node_locs.append(r['dest'])         # Posizione: zona destinazione
        early.append(r['y'] - 30)           # Può arrivare fino a 30 min prima dell'appuntamento
        late.append(r['y'])                 # Ma non dopo l'orario dell'appuntamento
        dem.append(-1)                      # Demand -1: un passeggero scende
        serv.append(0)

    # ===================== BLOCCO 3: PICKUP RITORNO (indici 2N+1..3N) =====================
    # L'utente risale sul veicolo a destinazione per tornare all'Hub
    for r in raw_requests:
        node_locs.append(r['dest'])                    # Posizione: zona destinazione (stessa del drop andata)
        early.append(r['ret_start'])                   # Non prima della fine della sosta
        # LATE: al più tardi 30 min dopo ret_start, ma deve poter rientrare entro deadline
        max_pick = r['deadline'] - r['travel_back']    # Ultima partenza utile per rientrare in tempo
        late.append(min(r['ret_start'] + 30, max_pick)) 
        dem.append(1)                                  # Demand +1: risale
        serv.append(0)

    # ===================== BLOCCO 4: DROP RITORNO (indici 3N+1..4N) =====================
    # L'utente scende all'Hub, concludendo il suo ciclo giornaliero
    for r in raw_requests:
        node_locs.append(r['orig'])                    # Posizione: Hub (1)
        ideal_arr = r['ret_start'] + r['travel_back']  # Arrivo ideale = partenza ritorno + viaggio
        early.append(ideal_arr)                        # Non prima dell'arrivo ideale
        late.append(min(ideal_arr + 60, r['deadline']))# Al più tardi 60 min dopo, ma entro deadline
        dem.append(-1)                                 # Demand -1: scende
        serv.append(0)

    # ===================== BLOCCO 5: NODI VEICOLO (indici 4N+1..4N+2K) =====================
    # K nodi Start + K nodi End, tutti posizionati all'Hub
    for _ in range(k_vehicles * 2): 
        node_locs.append(1)      # Posizione: Hub
        early.append(0)          # Disponibili da mezzanotte (nessun vincolo)
        late.append(1440)        # Fino a mezzanotte (24h * 60min)
        dem.append(0)            # Nessuna variazione di carico
        serv.append(0)

    # ===================== SCRITTURA FILE .dzn =====================
    with open(filename, 'w') as f:
        # Commento descrittivo in testa al file
        f.write(f"% 3 Clusters - Safe Buffer (15:00 Start) - No Travel Conflicts\n")
        # Parametri scalari su una riga
        f.write(f"K = {k_vehicles}; N_USERS = {n_users}; C = {capacity};\n")
        # Matrice distanze 10x10 in formato MiniZinc [| riga1 | riga2 | ... |]
        f.write(f"real_dist = [|\n")
        for row in REAL_DIST_METERS: 
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        # Matrice tempi 10x10 nello stesso formato
        f.write("real_time = [|\n")
        for row in REAL_TIME_MINUTES: 
            f.write("  " + ", ".join(map(str, row)) + " |\n")
        f.write("|];\n\n")
        # I 5 array paralleli di lunghezza 4N+2K
        f.write(f"node_location = {str(node_locs)};\n")  # Zone fisiche
        f.write(f"early_time = {str(early)};\n")          # Inizio finestre temporali
        f.write(f"late_time = {str(late)};\n")            # Fine finestre temporali
        f.write(f"demand = {str(dem)};\n")                # Variazioni carico (+1/-1/0)
        f.write(f"service = {str(serv)};\n")              # Tempi di servizio (tutti 0)

# ==============================================================================
# ENTRY POINT
# ==============================================================================
if __name__ == "__main__":
    out_dir = "instances_buffer"                        # Cartella di output
    if not os.path.exists(out_dir): 
        os.makedirs(out_dir)                            # Crea la cartella se non esiste
    random.seed(42)                                     # Seed fisso per riproducibilità
    
    # Genera una singola istanza di test: 50 utenti, 7 veicoli
    generate_dzn(f"{out_dir}/inst_60u_6k_buffer.dzn", 7, 50)
    print("Istanze generate. Appuntamenti start 15:00 (PM) e 07:30 (AM). Buffer OK.")