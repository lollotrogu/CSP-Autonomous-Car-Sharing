import requests
import json

# ==============================================================================
# 1. COORDINATE CERTIFICATE (Prese manualmente da Google Maps)
# ==============================================================================
# Non usiamo più il Geocoder automatico per evitare errori di omonimia.

NODES = [
    # 1. HUB Piazza Garibaldi (Centro esatto)
    {"name": "HUB_Piazza_Garibaldi", "lat": 44.801485, "lon": 10.327904},
    
    # 2. Stazione FS (Piazzale Dalla Chiesa)
    {"name": "Stazione_FS",          "lat": 44.808575, "lon": 10.328464},
    
    # 3. Campus Scienze (Sud, Via Langhirano)
    {"name": "Campus_Scienze",       "lat": 44.765620, "lon": 10.308253},
    
    # 4. Ospedale Maggiore (Ovest, Via Gramsci)
    {"name": "Ospedale_Maggiore",    "lat": 44.804364, "lon": 10.306915},
    
    # 5. Stadio Tardini (Est)
    {"name": "Stadio_Tardini",       "lat": 44.796120, "lon": 10.337580},
    
    # 6. Barilla Center (Est)
    {"name": "Barilla_Center",       "lat": 44.795856, "lon": 10.339674},
    
    # 7. Aeroporto Verdi (Nord-Ovest)
    {"name": "Aeroporto",            "lat": 44.823485, "lon": 10.295280},
    
    # 8. Parco Ducale (Centro-Nord)
    {"name": "Parco_Ducale",         "lat": 44.806655, "lon": 10.321685},
    
    # 9. Centro Torri (Nord, Via San Leonardo)
    {"name": "Centro_Torri",         "lat": 44.825832, "lon": 10.335607},
    
    # 10. Cittadella (Sud, Viale Rimembranze)
    {"name": "Cittadella",           "lat": 44.790757, "lon": 10.330810},
    
    # 11. EFSA (Viale Piacenza/Stazione)
    {"name": "EFSA",                 "lat": 44.810500, "lon": 10.323500}
]

OUTPUT_FILENAME = "parma_live.dzn"

# ==============================================================================
# 2. FUNZIONI
# ==============================================================================

def get_osrm_matrix_fixed():
    print("--- Contatto OSRM per le distanze reali... ---")
    
    # Costruiamo la stringa coordinate: "lon,lat;lon,lat;..."
    coords_str = ";".join([f"{n['lon']},{n['lat']}" for n in NODES])
    
    url = f"http://router.project-osrm.org/table/v1/driving/{coords_str}?annotations=distance,duration"
    
    try:
        response = requests.get(url)
        data = response.json()
        
        if data.get('code') != 'Ok':
            print("Errore OSRM:", data.get('code'))
            return None, None

        raw_dist = data['distances'] # Metri (float)
        raw_dur = data['durations']  # Secondi (float)
        
        matrix_dist = []
        matrix_time = []
        
        for r in range(len(raw_dist)):
            row_d = []
            row_t = []
            for c in range(len(raw_dist[r])):
                val_d = raw_dist[r][c]
                val_t = raw_dur[r][c]
                
                # Conversione in Interi
                d_int = int(round(val_d))       # Metri
                t_int = int(round(val_t / 60))  # Minuti
                
                # Correzione minima: se c'è strada (>500m) metti almeno 1 min
                if d_int > 500 and t_int == 0:
                    t_int = 1
                
                row_d.append(d_int)
                row_t.append(t_int)
            
            matrix_dist.append(row_d)
            matrix_time.append(row_t)
            
        print("-> Matrice scaricata correttamente.")
        return matrix_dist, matrix_time

    except Exception as e:
        print("Errore connessione:", e)
        return None, None

def write_dzn_file(filename, dist_matrix, time_matrix):
    print(f"Scrittura file {filename}...")
    
    with open(filename, "w") as f:
        f.write(f"% File Dati Topologici Parma (Coordinate REALI Hardcoded)\n")
        f.write(f"num_locations = {len(NODES)};\n\n")
        
        f.write("% Locations:\n")
        for i, node in enumerate(NODES):
             f.write(f"% {i+1}: {node['name']}\n")
        f.write("\n")
        
        # Scrittura Distanze
        f.write("real_dist = [|\n")
        for row in dist_matrix:
            line = ", ".join(str(x) for x in row)
            f.write(f" {line} |\n")
        f.write("|];\n\n")
        
        # Scrittura Tempi
        f.write("real_time = [|\n")
        for row in time_matrix:
            line = ", ".join(str(x) for x in row)
            f.write(f" {line} |\n")
        f.write("|];\n")
        
    print("FATTO! File .dzn generato.")

# ==============================================================================
# 3. MAIN
# ==============================================================================

if __name__ == "__main__":
    d_mat, t_mat = get_osrm_matrix_fixed()
    
    if d_mat and t_mat:
        write_dzn_file(OUTPUT_FILENAME, d_mat, t_mat)
        
        # VERIFICA IMMEDIATA
        print("\n--- VERIFICA DATI ---")
        print(f"Hub -> Stazione: {d_mat[0][1]} metri (Dovrebbe essere ~1000-1500m)")
        print(f"Hub -> Campus:   {d_mat[0][2]} metri (Dovrebbe essere ~5000-6000m)")