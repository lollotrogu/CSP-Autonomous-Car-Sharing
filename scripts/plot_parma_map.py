import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

# 1. REAL COORDINATES - PARMA (Latitude, Longitude)

# Approximate coordinates of the points of interest.
locations = {
    1:  {"name": "Hub", "coords": (44.80159797359251, 10.327991996759533), "cluster": "HUB"},
    2:  {"name": "Stazione FS",    "coords": (44.81041347800161, 10.32859822559551), "cluster": "CENTRO"},
    3:  {"name": "Parco Ducale",   "coords": (44.80631843594602, 10.319801425595292), "cluster": "CENTRO"},
    4:  {"name": "Ospedale",       "coords": (44.80152499592491, 10.308594793710018), "cluster": "OVEST"},
    5:  {"name": "Barilla Center", "coords": (44.79888623144941, 10.33939591210147), "cluster": "EST"},
    6:  {"name": "Stadio Tardini", "coords": (44.79507925503285, 10.338465325594711), "cluster": "EST"},
    7:  {"name": "Pilotta",        "coords": (44.80824760341034, 10.326194391119008), "cluster": "CENTRO"},
    8:  {"name": "EFSA",           "coords": (44.81014620978087, 10.321721445835705), "cluster": "OVEST"},
    9:  {"name": "Teatro Farnese", "coords": (44.80522175891139, 10.325928030493351), "cluster": "CENTRO"},
    10: {"name": "Parco Cittadella", "coords": (44.792295198417634, 10.331137068615966), "cluster": "EST"}
}

#REAL DISTANCE MATRIX (in meters)
real_dist = [
    [   0, 1600, 1100, 2400, 1200, 2000,  900, 1900,  900, 1900],
    [1600,    0, 1500, 2300, 2000, 2500,  800,  700, 1700, 3000],
    [1100, 1500,    0, 1400, 2500, 2600,  500, 1000,  600, 3000],
    [2400, 2300, 1400,    0, 3500, 3400, 2000, 2500, 1500, 3400],
    [1200, 2000, 2500, 3500,    0,  500, 2000, 2600, 2600, 1500],
    [2000, 2500, 2600, 3400,  500,    0, 2000, 2900, 2500, 1000],
    [ 900,  800,  500, 2000, 2000, 2000,    0, 1000, 1500, 2200],
    [1900,  700, 1000, 2500, 2600, 2900, 1000,    0, 1700, 3400],
    [ 900, 1700,  600, 1500, 2600, 2500, 1500, 1700,    0, 2600],
    [1900, 3000, 3000, 3400, 1500, 1000, 2200, 3400, 2600,    0],
]

# GRAPHIC CONFIGURATION
cluster_colors = {
    "HUB":    "#000000", # Black
    "CENTRO": "#E74C3C", # Red
    "EST":    "#3498DB", # Blue
    "OVEST":  "#2ECC71"  # Green
}

cluster_markers = {
    "HUB":    "P", # Plus filled (Depot)
    "CENTRO": "o", # Circle
    "EST":    "s", # Square
    "OVEST":  "^"  # Triangle
}

plt.figure(figsize=(14, 11))
ax = plt.gca()


# PLOTTING


# Draw edges with distances
node_ids = sorted(locations.keys())
for i_idx, i in enumerate(node_ids):
    for j_idx, j in enumerate(node_ids):
        if j <= i:
            continue  # skip duplicates and self-loops
        d = real_dist[i_idx][j_idx]
        lat_i, lon_i = locations[i]["coords"]
        lat_j, lon_j = locations[j]["coords"]

        # Edge line
        plt.plot([lon_i, lon_j], [lat_i, lat_j],
                 color='#AAAAAA', linewidth=0.7, alpha=0.6, zorder=1)

        # Distance label at midpoint (with slight offset to avoid overlaps)
        mid_lon = (lon_i + lon_j) / 2
        mid_lat = (lat_i + lat_j) / 2

        # Small perpendicular offset to separate overlapping labels
        dx = lon_j - lon_i
        dy = lat_j - lat_i
        length = np.sqrt(dx**2 + dy**2)
        if length > 0:
            perp_x = -dy / length * 0.0003
            perp_y =  dx / length * 0.0003
        else:
            perp_x, perp_y = 0, 0

        plt.text(mid_lon + perp_x, mid_lat + perp_y,
                 f"{d}",
                 fontsize=5.5, color='#555555', ha='center', va='center',
                 zorder=2,
                 bbox=dict(facecolor='white', alpha=0.75, edgecolor='none', pad=0.3))

# Loop over points (nodes)
for pid, info in locations.items():
    lat, lon = info["coords"]
    cluster = info["cluster"]
    name = info["name"]
    
    # Draw the point
    plt.scatter(lon, lat, 
                c=cluster_colors[cluster], 
                marker=cluster_markers[cluster], 
                s=150 if cluster == "HUB" else 100, # Hub is larger
                edgecolors='white', 
                linewidth=1.5,
                zorder=5)
    
    # Add label (with slight offset to avoid covering the point)
    offset_x, offset_y = 0.0005, 0.0005
    
    # Manual adjustments to avoid label overlaps
    if name == "Teatro Farnese": offset_y = -0.0015
    if name == "Pilotta": offset_y = 0.0010
    if name == "EFSA": offset_x = -0.004
    
    plt.text(lon + offset_x, lat + offset_y, f"{pid}. {name}", 
             fontsize=9, fontweight='bold', zorder=10,
             bbox=dict(facecolor='white', alpha=0.7, edgecolor='none', pad=1))



# Title and Axes
plt.title("Operational Nodes Topology - Parma ACS", fontsize=14, fontweight='bold', pad=20)
plt.xlabel("Longitude", fontsize=10)
plt.ylabel("Latitude", fontsize=10)

# Map-style grid
plt.grid(True, linestyle='--', alpha=0.5, zorder=0)
plt.axis('equal') # Important to avoid distorting geographic distances

# Manual Legend
patches = [
    mpatches.Patch(color=cluster_colors["HUB"],    label="HUB"),
    mpatches.Patch(color=cluster_colors["CENTRO"], label="Cluster CENTRO"),
    mpatches.Patch(color=cluster_colors["EST"],    label="Cluster EST"),
    mpatches.Patch(color=cluster_colors["OVEST"],  label="Cluster OVEST")
]
plt.legend(handles=patches, loc='upper right', frameon=True, shadow=True)

# Save to file
output_file = "parma_nodes_map.png"
plt.savefig(output_file, dpi=300, bbox_inches='tight')
print(f"Map generated: {output_file}")

# Show on screen
plt.show()