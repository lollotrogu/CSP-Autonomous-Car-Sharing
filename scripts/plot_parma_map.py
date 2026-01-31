import matplotlib.pyplot as plt
import math

# --- DATI (Coordinate Reali di Parma) ---
# Copiate dai risultati del tuo script di geocoding per velocità
LOCATIONS = {
    1:  {"name": "HUB (Garibaldi)", "coords": (44.80147, 10.32798), "type": "hub"},
    2:  {"name": "Stazione FS",     "coords": (44.80836, 10.32986), "type": "poi"},
    3:  {"name": "Campus",          "coords": (44.76566, 10.31154), "type": "poi"},
    4:  {"name": "Ospedale",        "coords": (44.80486, 10.30932), "type": "poi"},
    5:  {"name": "Stadio",          "coords": (44.79478, 10.33798), "type": "poi"},
    6:  {"name": "Barilla Center",  "coords": (44.79840, 10.33923), "type": "poi"},
    7:  {"name": "Aeroporto",       "coords": (44.82367, 10.29654), "type": "poi"},
    8:  {"name": "Parco Ducale",    "coords": (44.80628, 10.32185), "type": "poi"},
    9:  {"name": "Centro Torri",    "coords": (44.81989, 10.33989), "type": "poi"},
    10: {"name": "Cittadella",      "coords": (44.79155, 10.32840), "type": "poi"},
    11: {"name": "EFSA",            "coords": (44.81157, 10.32283), "type": "poi"},
}

def plot_map():
    # Setup del grafico
    plt.figure(figsize=(10, 8))
    plt.title("Topologia Nodi - Parma Autonomous Car Sharing", fontsize=14)
    plt.xlabel("Longitudine")
    plt.ylabel("Latitudine")
    plt.grid(True, linestyle='--', alpha=0.5)

    # Separazione coordinate per il plot
    lats = [info["coords"][0] for info in LOCATIONS.values()]
    longs = [info["coords"][1] for info in LOCATIONS.values()]
    names = [info["name"] for info in LOCATIONS.values()]
    ids = list(LOCATIONS.keys())

    # Disegna i punti
    # Hub in Rosso, altri in Blu
    colors = ['red' if info["type"] == 'hub' else 'dodgerblue' for info in LOCATIONS.values()]
    sizes = [150 if info["type"] == 'hub' else 80 for info in LOCATIONS.values()]

    plt.scatter(longs, lats, c=colors, s=sizes, edgecolors='black', zorder=2)

    # Etichette (Nomi)
    for i, txt in enumerate(names):
        # Sposta leggermente l'etichetta per non coprire il punto
        offset_y = 0.0005
        offset_x = 0.0005
        
        # Aggiustamenti manuali per evitare sovrapposizioni (estetica)
        if "HUB" in txt: offset_y = -0.0015
        if "Stazione" in txt: offset_y = 0.001
        
        plt.annotate(f"{ids[i]}. {txt}", 
                     (longs[i] + offset_x, lats[i] + offset_y),
                     fontsize=9, weight='bold')

    # Disegna connessioni "virtuali" (Stella) dall'Hub per mostrare la centralità
    hub_lon = LOCATIONS[1]["coords"][1]
    hub_lat = LOCATIONS[1]["coords"][0]
    
    for i in range(1, len(LOCATIONS)): # Salta l'hub stesso
        target_lon = longs[i]
        target_lat = lats[i]
        # Linea grigia sottile tratteggiata
        plt.plot([hub_lon, target_lon], [hub_lat, target_lat], 
                 c='gray', linestyle=':', alpha=0.3, zorder=1)

    # Salvataggio
    output_path = "plots/parma_topology.png"
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    print(f"Mappa generata salvata in: {output_path}")
    plt.show()

if __name__ == "__main__":
    plot_map()