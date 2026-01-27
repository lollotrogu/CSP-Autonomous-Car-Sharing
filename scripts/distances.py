import math
import time
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut

# --- 1. CONFIGURAZIONE ---

# Indirizzi esatti per garantire il successo del Geocoding
ADDRESSES = [
    "Piazza Garibaldi, Parma, Italy",            # 1. HUB
    "Piazzale Carlo Alberto Dalla Chiesa, Parma, Italy", # 2. Stazione FS
    "Parco Area delle Scienze, 59/A, Parma, Italy", # 3. Campus (Ingegneria/Scienze)
    "Via Antonio Gramsci, 14, Parma, Italy",     # 4. Ospedale Maggiore
    "Viale Partigiani d'Italia, 1, Parma, Italy", # 5. Stadio Tardini
    "Largo Piero Calamandrei, Parma, Italy",     # 6. Barilla Center
    "Via Licinio Ferretti, 50A, Parma, Italy",   # 7. Aeroporto Verdi
    "Parco Ducale, Parma, Italy",                # 8. Parco Ducale
    "Via San Leonardo, 69/A, Parma, Italy",      # 9. Centro Torri
    "Viale delle Rimembranze, 5, Parma, Italy",  # 10. Cittadella
    "Via Carlo Magno, 1A, Parma, Italy"          # 11. EFSA
]

# Nomi brevi per i commenti nel DZN
NAMES = [
    "HUB_Piazza_Garibaldi", "Stazione_FS", "Campus_Scienze", 
    "Ospedale_Maggiore", "Stadio_Tardini", "Barilla_Center", 
    "Aeroporto", "Parco_Ducale", "Centro_Torri", "Cittadella", "EFSA"
]

SPEED_KMH = 20.0  # Velocità media car sharing urbano
OUTPUT_FILENAME = "parma_live.dzn"

# --- 2. FUNZIONI ---

def get_coordinates():
    """Scarica le coordinate usando l'API Nominatim"""
    geolocator = Nominatim(user_agent="parma_car_sharing_project_student_v1")
    coords = []
    
    print("--- INIZIO CHIAMATE API GEOCONDING ---")
    for i, addr in enumerate(ADDRESSES):
        print(f"Ricerca coordinate per: {NAMES[i]}...")
        try:
            location = geolocator.geocode(addr)
            if location:
                coords.append((location.latitude, location.longitude))
                print(f"   -> Trovato: {location.latitude:.5f}, {location.longitude:.5f}")
            else:
                print(f"   -> ERRORE: Indirizzo non trovato! Uso coordinate Hub.")
                coords.append((44.8015, 10.3280)) # Fallback su Garibaldi
            
            # Pausa per rispettare la policy di Nominatim (massimo 1 req/sec)
            time.sleep(1.2) 
            
        except (GeocoderTimedOut, Exception) as e:
            print(f"   -> ERRORE API: {e}. Uso coordinate Hub.")
            coords.append((44.8015, 10.3280))
            
    print("--- FINE API ---\n")
    return coords

def haversine(lat1, lon1, lat2, lon2):
    """Calcola distanza km con formula di Haversine + correzione stradale"""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c * 1.3 # Fattore 1.3 per stimare percorso stradale

# --- 3. MAIN ---

if __name__ == "__main__":
    # 1. Prendi Coordinate (API)
    coordinates = get_coordinates()
    n = len(coordinates)
    
    # 2. Prepara stringhe DZN
    dist_str_list = []
    time_str_list = []
    
    for i in range(n):
        row_d = []
        row_t = []
        for j in range(n):
            if i == j:
                d, t = 0.0, 0
            else:
                d = haversine(coordinates[i][0], coordinates[i][1], 
                              coordinates[j][0], coordinates[j][1])
                t = int(round((d / SPEED_KMH) * 60))
                if t < 2: t = 2 # Minimo tecnico
            
            row_d.append(f"{d:.2f}")
            row_t.append(f"{t}")
        
        # Formattazione riga MiniZinc
        separator = " |" if i < n-1 else " |];"
        dist_str_list.append(", ".join(row_d) + separator)
        time_str_list.append(", ".join(row_t) + separator)

    # 3. Scrivi File
    with open(OUTPUT_FILENAME, "w") as f:
        f.write(f"% Generato automaticamente dallo script Python con API Nominatim\n")
        f.write(f"num_locations = {n};\n\n")
        
        f.write("% Locations:\n")
        for i, name in enumerate(NAMES):
             f.write(f"% {i+1}: {name} ({ADDRESSES[i]})\n")
        f.write("\n")
        
        f.write("dist = [| " + "\n        ".join(dist_str_list) + "\n\n")
        f.write("travel_time = [| " + "\n               ".join(time_str_list) + "\n")
    
    print(f"File '{OUTPUT_FILENAME}' creato con successo!")