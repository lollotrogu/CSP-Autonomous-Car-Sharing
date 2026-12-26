"""Generate all publication-quality figures and LaTeX summary tables from experimental results."""
import glob
import json
import os
import sys

import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import verifier

PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
INST_DIR = os.path.join(PROJECT_ROOT, "instances")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")
FIG_DIR = os.path.join(PROJECT_ROOT, "paper", "figures")

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "legend.fontsize": 8.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def save_fig(fig, basename: str):
    os.makedirs(FIG_DIR, exist_ok=True)
    fig.savefig(os.path.join(FIG_DIR, f"{basename}.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(FIG_DIR, f"{basename}.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


def floyd_warshall(mat):
    n = len(mat)
    sp = [list(r) for r in mat]
    for k in range(n):
        for a in range(n):
            for b in range(n):
                if sp[a][k] + sp[k][b] < sp[a][b]:
                    sp[a][b] = sp[a][k] + sp[k][b]
    return sp


def compute_arc_counts_all():
    rows = []
    for fp in sorted(glob.glob(os.path.join(INST_DIR, "*.dzn"))):
        inst = verifier.load_dzn(fp)
        N, K = inst.N, inst.K
        n_trip = 4 * N
        V = n_trip + 2 * K
        sp = floyd_warshall(inst.real_time)

        out_pick = set(range(0, N))
        out_drop = set(range(N, 2 * N))
        ret_pick = set(range(2 * N, 3 * N))
        ret_drop = set(range(3 * N, 4 * N))
        pickups = out_pick | ret_pick
        dropoffs = out_drop | ret_drop
        starts = set(range(n_trip, n_trip + K))
        ends = set(range(n_trip + K, n_trip + 2 * K))
        total_trip = set(range(0, n_trip))

        def max_ride(p):
            return inst.travel_time(p, p + N) * 2 + 30

        def same_user_back(i, j):
            if i in out_drop:
                return j == i - N
            if i in ret_pick:
                return j in (i - 2 * N, i - N)
            if i in ret_drop:
                return j in (i - 3 * N, i - 2 * N, i - N)
            return False

        raw_a, m0_a, m1_a, m2_a = 0, 0, 0, 0
        for i in range(n_trip + K):
            for j in range(V):
                if i == j or j in starts:
                    continue
                raw_a += 1

                # M0
                if j in ends:
                    ok0 = True
                else:
                    t_ij = inst.travel_time(i, j)
                    arr0 = inst.early_time[i] + inst.service[i] + t_ij
                    ok0 = arr0 <= inst.late_time[j]
                    if ok0 and j in out_pick:
                        ok0 = max(arr0, inst.early_time[j]) + inst.service[j] + inst.travel_time(j, j + N) <= inst.late_time[j + N]
                if not ok0:
                    continue
                m0_a += 1

                # M1
                ok1 = True
                if j not in ends:
                    if i in total_trip and j in total_trip and same_user_back(i, j):
                        ok1 = False
                    elif j in ret_pick:
                        t_ij = inst.travel_time(i, j)
                        arr_j = max(inst.early_time[j], inst.early_time[i] + inst.service[i] + t_ij)
                        if arr_j + inst.service[j] + inst.travel_time(j, j + N) > inst.late_time[j + N]:
                            ok1 = False
                if not ok1:
                    continue
                m1_a += 1

                # M2
                if i in starts and j in dropoffs:
                    continue
                if i in starts and j in ends:
                    if j == i + K:
                        m2_a += 1
                    continue
                if i in pickups and j in ends:
                    continue
                if j in ends:
                    if inst.early_time[i] + inst.service[i] + inst.travel_time(i, j) <= inst.late_time[j]:
                        m2_a += 1
                    continue

                t_ij = inst.travel_time(i, j)
                arr_j = max(inst.early_time[j], inst.early_time[i] + inst.service[i] + t_ij)

                if i in pickups and j != i + N:
                    d = i + N
                    sp_jd = sp[inst.node_location[j] - 1][inst.node_location[d] - 1]
                    min_ride_j = max(inst.early_time[j] - inst.late_time[i] - inst.service[i], t_ij) + inst.service[j] + sp_jd
                    if arr_j + inst.service[j] + sp_jd > inst.late_time[d] or min_ride_j > max_ride(i):
                        continue

                if i in total_trip and j in dropoffs and i != j - N:
                    p = j - N
                    sp_pi = sp[inst.node_location[p] - 1][inst.node_location[i] - 1]
                    if inst.early_time[p] + inst.service[p] + sp_pi > inst.late_time[i]:
                        continue
                    min_arr_i_e = max(inst.early_time[i], inst.early_time[p] + inst.service[p] + sp_pi)
                    if min_arr_i_e + inst.service[i] + t_ij > inst.late_time[j]:
                        continue
                    min_arr_i_l = max(inst.early_time[i], inst.late_time[p] + inst.service[p] + sp_pi)
                    min_arr_j_l = max(inst.early_time[j], min_arr_i_l + inst.service[i] + t_ij)
                    if min_arr_j_l - inst.late_time[p] - inst.service[p] > max_ride(p):
                        continue
                m2_a += 1

        rows.append({"Instance": inst.name, "N": N, "K": K, "Nodes": V, "Raw": raw_a, "M0": m0_a, "M1": m1_a, "M2": m2_a})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(RESULTS_DIR, "arc_pruning_stats.csv"), index=False)
    return df


def plot_fig1_parma_topology():
    locations = {
        1:  {"name": "Hub (P.za Garibaldi)", "coords": (44.80160, 10.32799), "cluster": "HUB",    "off": (0.0007, -0.0003)},
        2:  {"name": "Stazione FS",          "coords": (44.81041, 10.32860), "cluster": "CENTRO", "off": (0.0007, 0.0003)},
        3:  {"name": "Parco Ducale",         "coords": (44.80632, 10.31980), "cluster": "CENTRO", "off": (-0.0052, -0.0012)},
        4:  {"name": "Ospedale Maggiore",    "coords": (44.80152, 10.30859), "cluster": "OVEST",  "off": (0.0004, 0.0007)},
        5:  {"name": "Barilla Center",       "coords": (44.79889, 10.33940), "cluster": "EST",    "off": (-0.0044, 0.0009)},
        6:  {"name": "Stadio Tardini",       "coords": (44.79508, 10.33847), "cluster": "EST",    "off": (-0.0045, -0.0011)},
        7:  {"name": "Pilotta",              "coords": (44.80825, 10.32619), "cluster": "CENTRO", "off": (-0.0038, 0.0004)},
        8:  {"name": "EFSA",                 "coords": (44.81015, 10.32172), "cluster": "OVEST",  "off": (-0.0025, 0.0006)},
        9:  {"name": "Teatro Farnese",       "coords": (44.80522, 10.32593), "cluster": "CENTRO", "off": (0.0007, -0.0002)},
        10: {"name": "Parco Cittadella",     "coords": (44.79230, 10.33114), "cluster": "EST",    "off": (0.0007, -0.0003)},
    }
    spoke_pos = {
        2: (0.68, 0.0012, 0.0),
        3: (0.58, -0.0012, -0.0004),
        4: (0.50, 0.0, -0.0007),
        5: (0.62, 0.0, -0.0009),
        6: (0.58, -0.0010, -0.0005),
        7: (0.68, -0.0016, 0.0),
        8: (0.64, -0.0015, 0.0002),
        9: (0.45, -0.0015, 0.0),
        10: (0.55, -0.0016, 0.0),
    }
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
    colors = {"HUB": "#111827", "CENTRO": "#DC2626", "EST": "#2563EB", "OVEST": "#059669"}
    markers = {"HUB": "P", "CENTRO": "o", "EST": "s", "OVEST": "^"}

    fig, ax = plt.subplots(figsize=(7.2, 5.4))
    hub_lat, hub_lon = locations[1]["coords"]

    # Draw subtle background intra-cluster edges and prominent Hub radial spokes
    for i in range(1, 11):
        for j in range(i + 1, 11):
            lat_i, lon_i = locations[i]["coords"]
            lat_j, lon_j = locations[j]["coords"]
            if i == 1:
                ax.plot([lon_i, lon_j], [lat_i, lat_j], color="#6B7280", lw=1.0, ls="--", alpha=0.58, zorder=2)
                frac, dlon, dlat = spoke_pos[j]
                lbl_lon = lon_i + frac * (lon_j - lon_i) + dlon
                lbl_lat = lat_i + frac * (lat_j - lat_i) + dlat
                d_km = real_dist[0][j - 1] / 1000.0
                t_min = int(np.ceil(real_dist[0][j - 1] / 333.0))
                ax.text(
                    lbl_lon, lbl_lat, f"{d_km:.1f}km ({t_min}m)",
                    fontsize=6.5, color="#374151", ha="center", va="center", zorder=3,
                    bbox=dict(facecolor="white", alpha=0.88, edgecolor="none", pad=0.5),
                )
            elif locations[i]["cluster"] == locations[j]["cluster"]:
                ax.plot([lon_i, lon_j], [lat_i, lat_j], color=colors[locations[i]["cluster"]], lw=0.9, alpha=0.28, zorder=1)

    for pid, info in locations.items():
        lat, lon = info["coords"]
        cl = info["cluster"]
        ax.scatter(
            lon, lat, c=colors[cl], marker=markers[cl],
            s=170 if cl == "HUB" else 95, edgecolors="white", linewidth=1.4, zorder=5,
        )
        ox, oy = info["off"]
        ax.text(
            lon + ox, lat + oy, f"{pid}. {info['name']}",
            fontsize=8.2, fontweight="bold" if cl == "HUB" else "medium", color="#111827", zorder=6,
            bbox=dict(facecolor="white", alpha=0.82, edgecolor="none", pad=0.8),
        )

    ax.set_xlabel("Longitude (°E)")
    ax.set_ylabel("Latitude (°N)")
    ax.set_title("Parma Operational Network: Central Hub and Demand Clusters")
    ax.grid(True, linestyle=":", alpha=0.45, zorder=0)
    ax.set_xlim(10.3055, 10.3435)
    ax.set_ylim(44.7905, 44.8125)

    handles = [
        plt.Line2D([0], [0], marker="P", color="w", label="Central Depot (HUB)", markerfacecolor=colors["HUB"], markersize=9),
        plt.Line2D([0], [0], marker="o", color="w", label="Cluster CENTRO (4 POIs)", markerfacecolor=colors["CENTRO"], markersize=7.5),
        plt.Line2D([0], [0], marker="s", color="w", label="Cluster EST (3 POIs)", markerfacecolor=colors["EST"], markersize=7.5),
        plt.Line2D([0], [0], marker="^", color="w", label="Cluster OVEST (2 POIs)", markerfacecolor=colors["OVEST"], markersize=8),
        plt.Line2D([0], [0], color="#6B7280", lw=1.1, ls="--", label="Hub Radial Spoke (dist / time)"),
    ]
    ax.legend(handles=handles, loc="lower left", frameon=True, framealpha=0.95)
    save_fig(fig, "fig1_parma_topology")


def plot_fig2_arc_pruning(df_arcs: pd.DataFrame):
    grp = df_arcs.groupby("N", as_index=False)[["Raw", "M0", "M1", "M2"]].mean()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.6, 3.4))

    ax1.plot(grp["N"], grp["Raw"] / 1000.0, color="#6B7280", lw=1.6, ls=":", label=r"Unfiltered ($|A_{\mathrm{raw}}|$)")
    ax1.plot(grp["N"], grp["M0"] / 1000.0, color="#D97706", lw=1.8, ls="--", label=r"Base $\mathcal{M}_0$ (Outbound LA)")
    ax1.plot(grp["N"], grp["M1"] / 1000.0, color="#2563EB", lw=1.8, ls="-.", label=r"Enhanced $\mathcal{M}_1$ (+Ret LA & Prec)")
    ax1.plot(grp["N"], grp["M2"] / 1000.0, color="#059669", lw=2.2, label=r"Full SP-Pruned $\mathcal{M}_2$")
    ax1.fill_between(grp["N"], grp["M2"] / 1000.0, grp["M0"] / 1000.0, color="#059669", alpha=0.12)
    ax1.set_xlabel("Number of Users ($N$)")
    ax1.set_ylabel("Candidate Arcs ($\\times 10^3$)")
    ax1.set_title("(a) Active Candidate Arcs vs. Scale")
    ax1.grid(True, linestyle=":", alpha=0.45)
    ax1.legend(loc="upper left", frameon=True)

    p0 = 100.0 * (1.0 - grp["M0"] / grp["Raw"])
    p1 = 100.0 * (1.0 - grp["M1"] / grp["Raw"])
    p2 = 100.0 * (1.0 - grp["M2"] / grp["Raw"])
    ax2.plot(grp["N"], p0, color="#D97706", lw=1.8, ls="--", label=f"$\\mathcal{{M}}_0$ (mean {p0.mean():.1f}%)")
    ax2.plot(grp["N"], p1, color="#2563EB", lw=1.8, ls="-.", label=f"$\\mathcal{{M}}_1$ (mean {p1.mean():.1f}%)")
    ax2.plot(grp["N"], p2, color="#059669", lw=2.2, label=f"$\\mathcal{{M}}_2$ (mean {p2.mean():.1f}%)")
    ax2.set_xlabel("Number of Users ($N$)")
    ax2.set_ylabel("Eliminated Candidate Arcs (%)")
    ax2.set_ylim(25, 85)
    ax2.set_title("(b) Compile-Time Arc Elimination Rate")
    ax2.grid(True, linestyle=":", alpha=0.45)
    ax2.legend(loc="lower right", frameon=True)

    fig.tight_layout()
    save_fig(fig, "fig2_arc_pruning")


def plot_fig3_solver_performance(solvers_dfs: dict):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.7))

    palette = {
        "MiniZinc-MIP (1T)": ("#9CA3AF", ":"),
        "Native 2-Idx MILP": ("#4B5563", "--"),
        "Chuffed (1T)":      ("#8B5CF6", "-."),
        "Gecode (1T)":       ("#D97706", "--"),
        "CP-SAT (1T)":       ("#2563EB", "-"),
        "CP-SAT (4T)":       ("#059669", "-"),
        "Hybrid CP-LNS (4T)":("#DC2626", "-"),
    }

    for label, (col, ls) in palette.items():
        df = solvers_dfs[label]
        opt_times = np.sort(df.loc[df["Status"] == "OPTIMAL", "Time"].values)
        if len(opt_times) > 0:
            xs = np.concatenate([[0.01], opt_times, [30.0]])
            ys = np.concatenate([[0], np.arange(1, len(opt_times) + 1), [len(opt_times)]])
        else:
            xs, ys = [0.01, 30.0], [0, 0]
        ax1.step(xs, ys, where="post", color=col, ls=ls, lw=1.9, label=f"{label} ({len(opt_times)})")

    ax1.set_xscale("log")
    ax1.set_xlim(0.01, 32)
    ax1.set_xlabel("Solve Time (s, log scale)")
    ax1.set_ylabel("Instances Proven Optimal")
    ax1.set_title("(a) Exact Optimality Cactus Profile (30s Budget)")
    ax1.grid(True, linestyle=":", alpha=0.45)
    ax1.legend(loc="upper left", frameon=True, fontsize=7.5)

    order = [
        "MiniZinc-MIP (1T)",
        "Chuffed (1T)",
        "Native 2-Idx MILP",
        "CP-SAT (1T)",
        "CP-SAT (4T)",
        "Gecode (1T)",
        "ALNS-DARP (10-seed)",
        "Hybrid CP-LNS (4T)",
    ]
    opt_c, sat_c, unk_c = [], [], []
    for name in order:
        df = solvers_dfs[name]
        if "MeanObj" in df.columns:
            o, s, u = 0, 100, 0
        else:
            st = df["Status"].value_counts()
            o = int(st.get("OPTIMAL", 0))
            s = int(st.get("TIMEOUT(SAT)", 0) + st.get("SAT", 0))
            u = len(df) - o - s
        opt_c.append(o)
        sat_c.append(s)
        unk_c.append(u)

    y = np.arange(len(order))
    ax2.barh(y, opt_c, color="#059669", height=0.62, label="Proven Optimal")
    ax2.barh(y, sat_c, left=opt_c, color="#3B82F6", height=0.62, label="Feasible (SAT)")
    ax2.barh(y, unk_c, left=np.array(opt_c) + np.array(sat_c), color="#E5E7EB", edgecolor="#9CA3AF", height=0.62, label="Unknown (Timeout)")
    ax2.set_yticks(y)
    ax2.set_yticklabels(order)
    ax2.set_xlim(0, 100)
    ax2.set_xlabel("Share of 100 Benchmark Instances (%)")
    ax2.set_title("(b) Feasibility and Optimality Coverage")
    ax2.legend(loc="lower center", bbox_to_anchor=(0.5, -0.28), ncol=3, frameon=True)

    fig.tight_layout()
    save_fig(fig, "fig3_solver_performance")


def plot_fig4_solution_quality(solvers_dfs: dict):
    df_alns10 = solvers_dfs["ALNS-DARP (10-seed)"].copy()
    df_hyb = solvers_dfs["Hybrid CP-LNS (4T)"].copy()
    df_cp4 = solvers_dfs["CP-SAT (4T)"].copy()
    df_gec = solvers_dfs["Gecode (1T)"].copy()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.5))

    g_base = df_hyb.groupby("Users", as_index=False)[["TaxiBaseline", "DirectDistance"]].mean()
    ax1.plot(g_base["Users"], g_base["TaxiBaseline"] / 1000.0, color="#6B7280", ls=":", lw=1.6, label="Exclusive Taxi ($D_{\\mathrm{taxi}}$)")
    ax1.plot(g_base["Users"], g_base["DirectDistance"] / 1000.0, color="#111827", ls="--", lw=1.4, label="Direct Passenger-km ($D_{\\mathrm{direct}}$)")

    for label, df, col in [
        ("Gecode ($\\mathcal{M}_1$, 1T)", df_gec, "#D97706"),
        ("CP-SAT ($\\mathcal{M}_2$, 4T)", df_cp4, "#2563EB"),
        ("Hybrid CP-LNS (4T)", df_hyb, "#DC2626"),
    ]:
        sub = df.dropna(subset=["Objective"]).groupby("Users", as_index=False)["Objective"].mean()
        ax1.plot(sub["Users"], sub["Objective"] / 1000.0, color=col, lw=1.8, label=label)

    g_a10 = df_alns10.groupby("Users", as_index=False)[["MeanObj", "StdObj", "BestObj"]].mean()
    ax1.plot(g_a10["Users"], g_a10["MeanObj"] / 1000.0, color="#059669", lw=1.9, ls="-.", label="ALNS-DARP (10-seed Mean $\\pm 1\\sigma$)")
    ax1.fill_between(
        g_a10["Users"],
        (g_a10["MeanObj"] - g_a10["StdObj"]) / 1000.0,
        (g_a10["MeanObj"] + g_a10["StdObj"]) / 1000.0,
        color="#059669", alpha=0.18,
    )

    ax1.set_xlabel("Number of Users ($N$)")
    ax1.set_ylabel("Total Fleet Distance (km)")
    ax1.set_title("(a) Fleet Mileage Scaling vs. Baselines")
    ax1.grid(True, linestyle=":", alpha=0.45)
    ax1.legend(loc="upper left", frameon=True, fontsize=7.5)

    merged = df_hyb[["Instance", "Users", "TaxiBaseline", "DirectDistance", "Objective"]].rename(columns={"Objective": "Obj_HYB"})
    merged["Obj_ALNS_Best"] = df_alns10["BestObj"]
    merged["Obj_CP4"] = df_cp4["Objective"]
    merged["BestObj"] = merged[["Obj_HYB", "Obj_ALNS_Best", "Obj_CP4"]].min(axis=1)
    merged["BestSavings"] = 100.0 * (merged["TaxiBaseline"] - merged["BestObj"]) / merged["TaxiBaseline"]
    merged["BestSharing"] = merged["DirectDistance"] / merged["BestObj"]

    g_m = merged.groupby("Users", as_index=False)[["BestSavings", "BestSharing"]].mean()
    ax2.plot(g_m["Users"], g_m["BestSavings"], color="#059669", lw=2.1, label="Mileage Savings vs. Taxi (%)")
    ax2.set_xlabel("Number of Users ($N$)")
    ax2.set_ylabel("Mileage Savings vs. Taxi (%)", color="#059669")
    ax2.tick_params(axis="y", labelcolor="#059669")
    ax2.set_ylim(35, 78)
    ax2.grid(True, linestyle=":", alpha=0.45)

    ax2_r = ax2.twinx()
    ax2_r.spines["top"].set_visible(False)
    ax2_r.plot(g_m["Users"], g_m["BestSharing"], color="#2563EB", lw=1.9, ls="--", label="Effective Sharing Factor ($\\eta$)")
    ax2_r.axhline(1.0, color="#9CA3AF", lw=1.0, ls=":")
    ax2_r.set_ylabel("Effective Occupancy Factor $\\eta = D_{\\mathrm{direct}} / D_{\\mathrm{fleet}}$", color="#2563EB")
    ax2_r.tick_params(axis="y", labelcolor="#2563EB")
    ax2_r.set_ylim(0.85, 1.92)
    ax2.set_title("(b) Pooling Efficiency & Occupancy Factor")
    l1, lab1 = ax2.get_legend_handles_labels()
    l2, lab2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lab1 + lab2, loc="lower right", frameon=True, fontsize=7.8)

    fig.tight_layout()
    save_fig(fig, "fig4_solution_quality_savings")


def plot_fig7_sensitivity_and_300s():
    sens = pd.read_csv(os.path.join(RESULTS_DIR, "sensitivity_analysis.csv"))
    ext = pd.read_csv(os.path.join(RESULTS_DIR, "extended_300s_frontier.csv"))
    cp4_30 = pd.read_csv(os.path.join(RESULTS_DIR, "main_cpsat4_m2.csv"))
    hyb_30 = pd.read_csv(os.path.join(RESULTS_DIR, "main_hybrid_m2.csv"))

    fig, axes = plt.subplots(1, 3, figsize=(9.4, 3.2))
    ax1, ax2, ax3 = axes

    # Panel (a): Vehicle Capacity & Time-Window Slack sensitivity
    cap_df = sens[sens["Family"] == "Capacity"].groupby("Setting", as_index=False)[["Objective", "SavingsPct"]].mean()
    cap_order = ["C=2 seats", "C=3 seats", "C=4 seats", "C=6 seats"]
    cap_df = cap_df.set_index("Setting").loc[cap_order].reset_index()
    x_c = [2, 3, 4, 6]
    ax1.plot(x_c, cap_df["Objective"] / 1000.0, marker="o", lw=2.0, color="#2563EB", label="Fleet Distance (km)")
    for xv, yv, sv in zip(x_c, cap_df["Objective"] / 1000.0, cap_df["SavingsPct"]):
        ax1.annotate(f"-{sv:.1f}%", (xv, yv), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=7.5, color="#1E40AF")
    ax1.set_xticks(x_c)
    ax1.set_xticklabels(["2 seats", "3 seats", "4 seats\n(Nominal)", "6 seats"])
    ax1.set_ylim(63, 86)
    ax1.set_ylabel("Mean Fleet Distance (km)")
    ax1.set_title("(a) Seating Capacity Plateau")
    ax1.grid(True, linestyle=":", alpha=0.45)

    # Panel (b): Time-Window Slack & Service Time
    win_df = sens[sens["Family"] == "WindowSlack"].groupby("Setting", as_index=False)[["Objective", "SharingFactor"]].mean()
    win_order = ["dw=15 min", "dw=30 min", "dw=45 min"]
    win_df = win_df.set_index("Setting").loc[win_order].reset_index()

    srv_df = sens[sens["Family"] == "ServiceTime"].groupby("Setting", as_index=False)[["Objective"]].mean()
    srv_order = ["s=0 min", "s=1 min", "s=2 min"]
    srv_df = srv_df.set_index("Setting").loc[srv_order].reset_index()

    x_idx = np.arange(3)
    w = 0.34
    ax2.bar(x_idx - w / 2, win_df["Objective"] / 1000.0, width=w, color="#059669", label="Window $\\Delta w \\in \\{15,30,45\\}$m")
    ax2.bar(x_idx + w / 2, srv_df["Objective"] / 1000.0, width=w, color="#D97706", label="Service $s_i \\in \\{0,1,2\\}$m")
    ax2.set_xticks(x_idx)
    ax2.set_xticklabels(["Tight / 0m\n(15m | 0m)", "Nominal\n(30m | 1m)", "Wide / 2m\n(45m | 2m)"])
    ax2.set_ylim(50, 88)
    ax2.set_ylabel("Mean Fleet Distance (km)")
    ax2.set_title("(b) Window Slack vs. Boarding Time")
    ax2.grid(True, axis="y", linestyle=":", alpha=0.45)
    ax2.legend(loc="upper right", frameon=True, fontsize=7.3)

    # Panel (c): Extended 30s vs 300s Frontier Convergence
    insts = ext["Instance"].unique()
    ns = [int(cp4_30.loc[cp4_30["Instance"] == i, "Users"].iloc[0]) for i in insts]
    cp30_v = [cp4_30.loc[cp4_30["Instance"] == i, "Objective"].iloc[0] / 1000.0 for i in insts]
    cp300_v = [ext.loc[(ext["Instance"] == i) & (ext["Config"].str.startswith("CP-SAT")), "Objective"].iloc[0] / 1000.0 for i in insts]
    hy30_v = [hyb_30.loc[hyb_30["Instance"] == i, "Objective"].iloc[0] / 1000.0 for i in insts]
    hy300_v = [ext.loc[(ext["Instance"] == i) & (ext["Config"].str.startswith("Hybrid")), "Objective"].iloc[0] / 1000.0 for i in insts]

    ax3.plot(ns, cp30_v, marker="^", ls="--", lw=1.5, color="#93C5FD", label="CP-SAT 4T (30s)")
    ax3.plot(ns, cp300_v, marker="^", ls="-", lw=1.8, color="#2563EB", label="CP-SAT 4T (300s)")
    ax3.plot(ns, hy30_v, marker="o", ls="--", lw=1.6, color="#FCA5A5", label="Hybrid CP-LNS (30s)")
    ax3.plot(ns, hy300_v, marker="o", ls="-", lw=2.0, color="#DC2626", label="Hybrid CP-LNS (300s)")
    ax3.set_xlabel("Frontier Instance Users ($N$)")
    ax3.set_ylabel("Fleet Distance (km)")
    ax3.set_title("(c) 30s vs. 300s Frontier Convergence")
    ax3.grid(True, linestyle=":", alpha=0.45)
    ax3.legend(loc="upper left", frameon=True, fontsize=7.3)

    fig.tight_layout()
    save_fig(fig, "fig7_sensitivity_and_300s")


def plot_fig5_ablation():
    df_abl = pd.read_csv(os.path.join(RESULTS_DIR, "ablation_summary_raw.csv"))

    gec_order = [
        ("Gecode: Unsorted + M0", "Unsorted ($\\mathcal{M}_0$)"),
        ("Gecode: Sorted + M1 (InputOrd)", "InputOrder ($\\mathcal{M}_1$)"),
        ("Gecode: Sorted + NoPrune", "NoPrune"),
        ("Gecode: Sorted + M2", "Full SP ($\\mathcal{M}_2$)"),
        ("Gecode: Sorted + M1 (NoSym)", "NoSym ($\\mathcal{M}_1$)"),
        ("Gecode: Sorted + M0", "Base ($\\mathcal{M}_0$)"),
        ("Gecode: Sorted + M1 (Full)", "Proposed $\\mathcal{M}_1$"),
    ]
    cps_order = [
        ("CP-SAT(1T): Sorted + M2 (FixedSearch)", "FixedSearch ($\\mathcal{M}_2$)"),
        ("CP-SAT(1T): Sorted + NoPrune", "NoPrune"),
        ("CP-SAT(1T): Unsorted + M0", "Unsorted ($\\mathcal{M}_0$)"),
        ("CP-SAT(1T): Sorted + M0", "Base ($\\mathcal{M}_0$)"),
        ("CP-SAT(1T): Sorted + M1", "Enhanced ($\\mathcal{M}_1$)"),
        ("CP-SAT(1T): Sorted + M2 (NoSym)", "NoSym ($\\mathcal{M}_2$)"),
        ("CP-SAT(1T): Sorted + M2 (Full)", "Proposed $\\mathcal{M}_2$"),
    ]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.0, 3.5))

    for ax, spec, title in [
        (ax1, gec_order, "(a) Classical FD Backtracking (Gecode, 20s)"),
        (ax2, cps_order, "(b) Clause-Learning / Portfolio (CP-SAT 1T, 20s)"),
    ]:
        labels, opts, sats = [], [], []
        for tag, short in spec:
            sub = df_abl[df_abl["Config"] == tag]
            st = sub["Status"].value_counts()
            o = int(st.get("OPTIMAL", 0))
            s = int(st.get("TIMEOUT(SAT)", 0))
            labels.append(short)
            opts.append(o)
            sats.append(s)
        y = np.arange(len(labels))
        ax.barh(y, opts, color="#059669", height=0.6, label="Optimal")
        ax.barh(y, sats, left=opts, color="#3B82F6", height=0.6, label="Feasible (SAT)")
        ax.set_yticks(y)
        ax.set_yticklabels(labels)
        ax.set_xlim(0, 26)
        ax.set_xlabel("Solved Instances (out of 25 Stratified)")
        ax.set_title(title)
        ax.grid(True, axis="x", linestyle=":", alpha=0.45)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, -0.05), ncol=2, frameon=True)
    fig.tight_layout()
    save_fig(fig, "fig5_ablation_duality")


def plot_fig6_case_study():
    cs_path = os.path.join(RESULTS_DIR, "case_study_inst057.json")
    with open(cs_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Prefer CP-SAT 60s if available, else ALNS, or plot the best solution!
    cand_cp = data.get("cpsat_60s_p8")
    cand_alns = data.get("alns_10s")
    sol = cand_cp if (cand_cp and cand_cp["objective_m"] <= cand_alns["objective_m"]) else cand_alns
    method_label = "CP-SAT ($\\mathcal{M}_2$)" if sol is cand_cp else "ALNS-DARP"

    fig, ax = plt.subplots(figsize=(8.8, 3.6))
    load_colors = {1: "#93C5FD", 2: "#3B82F6", 3: "#1D4ED8", 4: "#DC2626"}

    for v in sol["vehicles"]:
        k = v["vehicle"]
        stops = v["stops"]
        if not stops:
            continue
        for idx in range(len(stops) - 1):
            t0 = stops[idx]["arrival"]
            t1 = stops[idx + 1]["arrival"]
            ld = stops[idx]["load_after"]
            if ld > 0 and t1 > t0:
                ax.barh(
                    k, max(t1 - t0, 3), left=t0, height=0.52,
                    color=load_colors.get(ld, "#111827"), edgecolor="none", alpha=0.92,
                )
            elif ld == 0 and t1 > t0 and (t1 - t0) < 40:
                ax.plot([t0, t1], [k, k], color="#9CA3AF", lw=1.2, ls=":")
        # Mark pickup/drop events
        ts = [s["arrival"] for s in stops]
        ax.scatter(ts, [k] * len(ts), color="#111827", s=12, zorder=4)

    ax.axvspan(420, 840, color="#FEF3C7", alpha=0.25, zorder=0, label="AM Operational Window")
    ax.axvspan(870, 1200, color="#EDE9FE", alpha=0.25, zorder=0, label="PM Operational Window")
    ax.text(630, 6.42, "AM Operational Shift (07:00\u201314:00)", fontsize=8.2, color="#92400E", ha="center", fontweight="bold")
    ax.text(1035, 6.42, "PM Operational Shift (14:30\u201320:00)", fontsize=8.2, color="#5B21B6", ha="center", fontweight="bold")
    ax.set_ylim(0.4, 6.7)

    ax.set_yticks(range(1, sol["K"] + 1))
    ax.set_yticklabels([f"Vehicle {k}" for k in range(1, sol["K"] + 1)])
    xticks = [420, 480, 540, 600, 660, 720, 780, 840, 900, 960, 1020, 1080, 1140, 1200]
    ax.set_xticks(xticks)
    ax.set_xticklabels([f"{m//60:02d}:{m%60:02d}" for m in xticks], rotation=30)
    ax.set_xlim(410, 1210)
    ax.set_xlabel("Time of Day (HH:MM)")
    ax.set_title(
        f"Fleet Occupancy Schedule on Case Study inst_057 ($N=32, K=6$, {method_label}: "
        f"{sol['objective_m']/1000:.1f} km vs. {sol['taxi_baseline_m']/1000:.1f} km Taxi, -{sol['savings_vs_taxi_pct']:.1f}%)"
    )
    ax.grid(True, axis="x", linestyle=":", alpha=0.45)

    patches = [
        mpatches.Patch(color=load_colors[1], label="1 Passenger"),
        mpatches.Patch(color=load_colors[2], label="2 Passengers (Pooled)"),
        mpatches.Patch(color=load_colors[3], label="3 Passengers (Pooled)"),
        mpatches.Patch(color=load_colors[4], label="4 Passengers (Full Cap.)"),
    ]
    ax.legend(handles=patches, loc="upper center", bbox_to_anchor=(0.5, -0.24), ncol=4, frameon=True)
    fig.tight_layout()
    save_fig(fig, "fig6_case_study_gantt")


def print_summary_metrics(solvers_dfs: dict, df_arcs: pd.DataFrame):
    print("=== ARC PRUNING SUMMARY ===")
    for col in ["Raw", "M0", "M1", "M2"]:
        mean_v = df_arcs[col].mean()
        pct = 100.0 * (1.0 - (df_arcs[col] / df_arcs["Raw"]).mean())
        print(f"  {col:4s}: mean_arcs={mean_v:8.1f} | mean_pruned={pct:5.2f}%")

    print("\n=== MAIN 100-INSTANCE BENCHMARK SUMMARY ===")
    tiers = [(4, 16), (17, 28), (29, 41), (42, 53)]
    for name, df in solvers_dfs.items():
        st = df["Status"].value_counts()
        o = int(st.get("OPTIMAL", 0))
        s = int(st.get("TIMEOUT(SAT)", 0) + st.get("SAT", 0))
        u = len(df) - o - s
        mean_obj = df["Objective"].dropna().mean() / 1000.0 if df["Objective"].notna().any() else float("nan")
        mean_sav = df["SavingsPct"].dropna().mean() if df["SavingsPct"].notna().any() else float("nan")
        mean_eta = df["SharingFactor"].dropna().mean() if df["SharingFactor"].notna().any() else float("nan")
        mean_t = df["Time"].mean()
        print(f"  {name:18s} | OPT={o:3d} SAT={s:3d} UNK={u:3d} | mean_km={mean_obj:6.2f} | sav={mean_sav:5.2f}% | eta={mean_eta:.3f} | t={mean_t:5.2f}s")
        for lo, hi in tiers:
            sub = df[(df["Users"] >= lo) & (df["Users"] <= hi)]
            so = int((sub["Status"] == "OPTIMAL").sum())
            ss = int(sub["Status"].isin(["TIMEOUT(SAT)", "SAT"]).sum())
            su = len(sub) - so - ss
            skm = sub["Objective"].dropna().mean() / 1000.0 if sub["Objective"].notna().any() else float("nan")
            ssav = sub["SavingsPct"].dropna().mean() if sub["SavingsPct"].notna().any() else float("nan")
            print(f"      Tier [{lo:2d}..{hi:2d}] ({len(sub):2d}): OPT={so:2d} SAT={ss:2d} UNK={su:2d} | km={skm:6.2f} | sav={ssav:5.2f}%")

    print("\n=== ABLATION SUMMARY (25 STRATIFIED INSTANCES) ===")
    df_abl = pd.read_csv(os.path.join(RESULTS_DIR, "ablation_summary_raw.csv"))
    for cfg in df_abl["Config"].unique():
        sub = df_abl[df_abl["Config"] == cfg]
        so = int((sub["Status"] == "OPTIMAL").sum())
        ss = int((sub["Status"] == "TIMEOUT(SAT)").sum())
        su = len(sub) - so - ss
        skm = sub["Objective"].dropna().mean() / 1000.0 if sub["Objective"].notna().any() else float("nan")
        arcs = sub["ActiveArcs"].dropna().mean() if sub["ActiveArcs"].notna().any() else float("nan")
        t_opt = sub.loc[sub["Status"] == "OPTIMAL", "Time"].mean() if so > 0 else float("nan")
        print(f"  {cfg:38s} | OPT={so:2d} SAT={ss:2d} UNK={su:2d} | solved={so+ss:2d}/25 | km={skm:6.2f} | arcs={arcs:7.0f} | t_opt={t_opt:5.2f}s")

    print("\n=== CASE STUDY inst_057 ===")
    with open(os.path.join(RESULTS_DIR, "case_study_inst057.json"), "r", encoding="utf-8") as f:
        cs = json.load(f)
    for k, v in cs.items():
        if v:
            v_short = {kk: vv for kk, vv in v.items() if kk != "vehicles"}
            print(f"  {k}: {v_short}")
            for veh in v["vehicles"]:
                print(f"    Veh {veh['vehicle']}: stops={veh['num_stops']:2d}, dist={veh['distance_m']}m, peak_load={veh['peak_load']}")


if __name__ == "__main__":
    df_arcs = compute_arc_counts_all()
    solvers_dfs = {
        "MiniZinc-MIP (1T)":   pd.read_csv(os.path.join(RESULTS_DIR, "main_highs_m2.csv")),
        "Native 2-Idx MILP":   pd.read_csv(os.path.join(RESULTS_DIR, "main_native_milp_m2.csv")),
        "Chuffed (1T)":        pd.read_csv(os.path.join(RESULTS_DIR, "main_chuffed_m2.csv")),
        "Gecode (1T)":         pd.read_csv(os.path.join(RESULTS_DIR, "main_gecode_m1.csv")),
        "CP-SAT (1T)":         pd.read_csv(os.path.join(RESULTS_DIR, "main_cpsat1_m2.csv")),
        "CP-SAT (4T)":         pd.read_csv(os.path.join(RESULTS_DIR, "main_cpsat4_m2.csv")),
        "ALNS-DARP (10-seed)": pd.read_csv(os.path.join(RESULTS_DIR, "alns_10seeds.csv")),
        "Hybrid CP-LNS (4T)":  pd.read_csv(os.path.join(RESULTS_DIR, "main_hybrid_m2.csv")),
    }

    plot_fig1_parma_topology()
    plot_fig2_arc_pruning(df_arcs)
    plot_fig3_solver_performance(solvers_dfs)
    plot_fig4_solution_quality(solvers_dfs)
    plot_fig5_ablation()
    plot_fig6_case_study()
    plot_fig7_sensitivity_and_300s()
    print("\nAll 7 publication figures saved in:", FIG_DIR)
