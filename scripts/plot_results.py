import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import os

# Ottieniamo la cartella corrente (scripts)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STATS_DIR = os.path.join(SCRIPT_DIR, "statistics")
IMG_DIR = os.path.join(SCRIPT_DIR, "plots")

# Percorsi dei file CSV per ogni solver
CSV_FILES = {
    'gecode': os.path.join(STATS_DIR, "gecode", "benchmark_results_gecode.csv"),
    'chuffed': os.path.join(STATS_DIR, "chuffed", "benchmark_results_chuffed.csv"),
    'ortools': os.path.join(STATS_DIR, "benchmark_results_ortools.csv")
}

# Colori per ogni solver
SOLVER_COLORS = {
    'gecode': '#2ecc71',    # verde
    'chuffed': '#3498db',   # blu
    'ortools': '#e74c3c'    # rosso
}

# Timeout value per i grafici
TIMEOUT_VAL = 60.0  # secondi

if not os.path.exists(IMG_DIR):
    os.makedirs(IMG_DIR)


def load_all_data():
    """Carica tutti i CSV e restituisce un dizionario di DataFrame e un DataFrame combinato."""
    dfs = {}
    all_data = []
    
    for solver, path in CSV_FILES.items():
        if os.path.exists(path):
            df = pd.read_csv(path)
            dfs[solver] = df
            all_data.append(df)
            print(f"✓ Caricato {solver}: {len(df)} istanze")
        else:
            print(f"✗ File non trovato: {path}")
    
    if all_data:
        combined_df = pd.concat(all_data, ignore_index=True)
        return dfs, combined_df
    return dfs, None


def categorize_status(status):
    """Categorizza lo status in modo più semplice."""
    status_str = str(status)
    if status_str == 'OPTIMAL':
        return 'OPTIMAL'
    elif 'TIMEOUT(SAT)' in status_str:
        return 'TIMEOUT(SAT)'
    elif status_str == 'SAT':
        return 'SAT'
    elif 'TIMEOUT' in status_str:
        return 'TIMEOUT'
    else:
        return 'OTHER'


def compute_statistics(df, solver_name):
    """Calcola statistiche dettagliate per un solver."""
    stats = {
        'solver': solver_name,
        'total_instances': len(df),
        'optimal_count': len(df[df['Status'] == 'OPTIMAL']),
        'sat_count': len(df[df['Status'].astype(str).str.contains('SAT')]),
        'timeout_count': len(df[df['Status'].astype(str).str.contains('TIMEOUT')]),
        'avg_time_optimal': df[df['Status'] == 'OPTIMAL']['Time'].mean() if len(df[df['Status'] == 'OPTIMAL']) > 0 else np.nan,
        'median_time_optimal': df[df['Status'] == 'OPTIMAL']['Time'].median() if len(df[df['Status'] == 'OPTIMAL']) > 0 else np.nan,
        'min_time': df['Time'].min(),
        'max_time': df['Time'].max(),
        'avg_objective': df['Objective'].mean() if 'Objective' in df.columns else np.nan,
        'min_objective': df['Objective'].min() if 'Objective' in df.columns else np.nan,
        'max_objective': df['Objective'].max() if 'Objective' in df.columns else np.nan,
    }
    
    # Calcola il tasso di successo
    stats['optimal_rate'] = (stats['optimal_count'] / stats['total_instances']) * 100
    stats['solution_rate'] = (stats['sat_count'] / stats['total_instances']) * 100
    
    return stats


def plot_individual_solver(df, solver_name, output_dir):
    """Genera grafici individuali per un singolo solver."""
    solver_dir = os.path.join(output_dir, solver_name)
    if not os.path.exists(solver_dir):
        os.makedirs(solver_dir)
    
    df = df.copy()
    df['StatusCategory'] = df['Status'].apply(categorize_status)
    
    sns.set_theme(style="whitegrid")
    color = SOLVER_COLORS.get(solver_name, '#333333')
    
    # 1. Tempo vs Numero di Utenti
    fig, ax = plt.subplots(figsize=(12, 6))
    
    # Separare i dati per status
    for status, marker, alpha in [('OPTIMAL', 'o', 1.0), ('TIMEOUT(SAT)', 's', 0.7), ('SAT', '^', 0.8), ('TIMEOUT', 'x', 0.5)]:
        mask = df['StatusCategory'] == status
        if mask.any():
            ax.scatter(df.loc[mask, 'Users'], df.loc[mask, 'Time'], 
                      label=status, marker=marker, alpha=alpha, s=60)
    
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo (s)', fontsize=12)
    ax.set_title(f'{solver_name.upper()} - Tempo di Risoluzione vs Utenti', fontsize=14)
    ax.legend()
    ax.set_yscale('log')
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{solver_name}_time_vs_users.png'), dpi=150)
    plt.close()
    
    # 2. Distribuzione Status
    fig, ax = plt.subplots(figsize=(10, 6))
    status_counts = df['StatusCategory'].value_counts()
    colors_status = ['#2ecc71', '#f39c12', '#3498db', '#e74c3c', '#95a5a6']
    ax.pie(status_counts.values, labels=status_counts.index, autopct='%1.1f%%', 
           colors=colors_status[:len(status_counts)], explode=[0.02]*len(status_counts))
    ax.set_title(f'{solver_name.upper()} - Distribuzione degli Status', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{solver_name}_status_distribution.png'), dpi=150)
    plt.close()
    
    # 3. Tempo medio per numero di utenti
    fig, ax = plt.subplots(figsize=(12, 6))
    time_by_users = df.groupby('Users')['Time'].agg(['mean', 'std', 'min', 'max']).reset_index()
    ax.errorbar(time_by_users['Users'], time_by_users['mean'], 
                yerr=time_by_users['std'], fmt='-o', color=color, capsize=5, 
                label='Media ± Std')
    ax.fill_between(time_by_users['Users'], time_by_users['min'], time_by_users['max'],
                   alpha=0.2, color=color, label='Min-Max range')
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo (s)', fontsize=12)
    ax.set_title(f'{solver_name.upper()} - Tempo Medio per Utenti', fontsize=14)
    ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{solver_name}_avg_time_by_users.png'), dpi=150)
    plt.close()
    
    # 4. Distribuzione Objective (se presente)
    if df['Objective'].notna().any():
        fig, ax = plt.subplots(figsize=(12, 6))
        df_obj = df[df['Objective'].notna()]
        ax.scatter(df_obj['Users'], df_obj['Objective'], c=color, alpha=0.7, s=60)
        ax.set_xlabel('Numero di Utenti', fontsize=12)
        ax.set_ylabel('Valore Objective', fontsize=12)
        ax.set_title(f'{solver_name.upper()} - Objective vs Utenti', fontsize=14)
        plt.tight_layout()
        plt.savefig(os.path.join(solver_dir, f'{solver_name}_objective_vs_users.png'), dpi=150)
        plt.close()
    
    # 5. Box plot tempo per numero di utenti
    fig, ax = plt.subplots(figsize=(14, 6))
    users_unique = sorted(df['Users'].unique())
    data_for_box = [df[df['Users'] == u]['Time'].values for u in users_unique]
    bp = ax.boxplot(data_for_box, labels=users_unique, patch_artist=True)
    for patch in bp['boxes']:
        patch.set_facecolor(color)
        patch.set_alpha(0.6)
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo (s)', fontsize=12)
    ax.set_title(f'{solver_name.upper()} - Distribuzione Tempi per Utenti', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{solver_name}_boxplot_time.png'), dpi=150)
    plt.close()
    
    # 6. Istogramma tempi (solo per soluzioni trovate)
    fig, ax = plt.subplots(figsize=(12, 6))
    times_solved = df[df['StatusCategory'].isin(['OPTIMAL', 'SAT', 'TIMEOUT(SAT)'])]['Time']
    if len(times_solved) > 0:
        ax.hist(times_solved, bins=30, color=color, edgecolor='white', alpha=0.7)
        ax.axvline(x=times_solved.mean(), color='red', linestyle='--', label=f'Media: {times_solved.mean():.3f}s')
        ax.axvline(x=times_solved.median(), color='orange', linestyle='--', label=f'Mediana: {times_solved.median():.3f}s')
        ax.set_xlabel('Tempo (s)', fontsize=12)
        ax.set_ylabel('Frequenza', fontsize=12)
        ax.set_title(f'{solver_name.upper()} - Distribuzione Tempi di Risoluzione', fontsize=14)
        ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{solver_name}_time_histogram.png'), dpi=150)
    plt.close()
    
    print(f"  → Grafici {solver_name} salvati in: {solver_dir}")


def plot_comparison(combined_df, output_dir):
    """Genera grafici comparativi tra tutti i solver."""
    comparison_dir = os.path.join(output_dir, "comparison")
    if not os.path.exists(comparison_dir):
        os.makedirs(comparison_dir)
    
    combined_df = combined_df.copy()
    combined_df['StatusCategory'] = combined_df['Status'].apply(categorize_status)
    
    sns.set_theme(style="whitegrid")
    
    # 1. Confronto Tempo vs Utenti - Line Plot con media
    fig, ax = plt.subplots(figsize=(14, 7))
    for solver in combined_df['Solver'].unique():
        df_solver = combined_df[combined_df['Solver'] == solver]
        time_by_users = df_solver.groupby('Users')['Time'].mean().reset_index()
        ax.plot(time_by_users['Users'], time_by_users['Time'], 
               marker='o', label=solver.upper(), color=SOLVER_COLORS.get(solver, '#333333'),
               linewidth=2, markersize=8)
    
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo Medio (s)', fontsize=12)
    ax.set_title('Confronto Solver - Tempo Medio vs Numero di Utenti', fontsize=14)
    ax.legend(fontsize=11)
    ax.set_yscale('log')
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_time_vs_users.png'), dpi=150)
    plt.close()
    
    # 2. Confronto Tempo vs Utenti - Scala lineare
    fig, ax = plt.subplots(figsize=(14, 7))
    for solver in combined_df['Solver'].unique():
        df_solver = combined_df[combined_df['Solver'] == solver]
        time_by_users = df_solver.groupby('Users')['Time'].mean().reset_index()
        ax.plot(time_by_users['Users'], time_by_users['Time'], 
               marker='o', label=solver.upper(), color=SOLVER_COLORS.get(solver, '#333333'),
               linewidth=2, markersize=8)
    
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo Medio (s)', fontsize=12)
    ax.set_title('Confronto Solver - Tempo Medio vs Numero di Utenti (Scala Lineare)', fontsize=14)
    ax.legend(fontsize=11)
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_time_vs_users_linear.png'), dpi=150)
    plt.close()
    
    # 3. Confronto Status per Solver (Stacked Bar)
    fig, ax = plt.subplots(figsize=(12, 7))
    status_by_solver = combined_df.groupby(['Solver', 'StatusCategory']).size().unstack(fill_value=0)
    status_order = ['OPTIMAL', 'SAT', 'TIMEOUT(SAT)', 'TIMEOUT', 'OTHER']
    status_by_solver = status_by_solver.reindex(columns=[c for c in status_order if c in status_by_solver.columns])
    
    status_colors = {'OPTIMAL': '#2ecc71', 'SAT': '#3498db', 'TIMEOUT(SAT)': '#f39c12', 
                     'TIMEOUT': '#e74c3c', 'OTHER': '#95a5a6'}
    status_by_solver.plot(kind='bar', stacked=True, ax=ax, 
                          color=[status_colors.get(c, '#333') for c in status_by_solver.columns],
                          edgecolor='white', linewidth=1)
    ax.set_xlabel('Solver', fontsize=12)
    ax.set_ylabel('Numero di Istanze', fontsize=12)
    ax.set_title('Confronto Solver - Distribuzione Status', fontsize=14)
    ax.legend(title='Status', fontsize=10)
    ax.set_xticklabels([s.upper() for s in status_by_solver.index], rotation=0)
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_status_stacked.png'), dpi=150)
    plt.close()
    
    # 4. Box Plot Confronto Tempi
    fig, ax = plt.subplots(figsize=(12, 7))
    solvers = combined_df['Solver'].unique()
    data_for_box = [combined_df[combined_df['Solver'] == s]['Time'].values for s in solvers]
    bp = ax.boxplot(data_for_box, labels=[s.upper() for s in solvers], patch_artist=True)
    for i, patch in enumerate(bp['boxes']):
        patch.set_facecolor(SOLVER_COLORS.get(solvers[i], '#333333'))
        patch.set_alpha(0.7)
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Solver', fontsize=12)
    ax.set_ylabel('Tempo (s)', fontsize=12)
    ax.set_title('Confronto Solver - Distribuzione Tempi', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_boxplot_time.png'), dpi=150)
    plt.close()
    
    # 5. Tasso di Successo (Soluzioni Ottimali)
    fig, ax = plt.subplots(figsize=(10, 6))
    optimal_rates = []
    sat_rates = []
    timeout_rates = []
    solver_names = []
    
    for solver in solvers:
        df_solver = combined_df[combined_df['Solver'] == solver]
        total = len(df_solver)
        optimal_rates.append(len(df_solver[df_solver['StatusCategory'] == 'OPTIMAL']) / total * 100)
        sat_rates.append(len(df_solver[df_solver['StatusCategory'].isin(['SAT', 'TIMEOUT(SAT)'])]) / total * 100)
        timeout_rates.append(len(df_solver[df_solver['StatusCategory'] == 'TIMEOUT']) / total * 100)
        solver_names.append(solver.upper())
    
    x = np.arange(len(solver_names))
    width = 0.25
    
    ax.bar(x - width, optimal_rates, width, label='OPTIMAL', color='#2ecc71')
    ax.bar(x, sat_rates, width, label='SAT/TIMEOUT(SAT)', color='#f39c12')
    ax.bar(x + width, timeout_rates, width, label='TIMEOUT', color='#e74c3c')
    
    ax.set_xlabel('Solver', fontsize=12)
    ax.set_ylabel('Percentuale (%)', fontsize=12)
    ax.set_title('Confronto Solver - Tasso di Successo', fontsize=14)
    ax.set_xticks(x)
    ax.set_xticklabels(solver_names)
    ax.legend()
    ax.set_ylim(0, 100)
    
    # Aggiungi valori sopra le barre
    for i, v in enumerate(optimal_rates):
        ax.text(i - width, v + 1, f'{v:.1f}%', ha='center', fontsize=9)
    for i, v in enumerate(sat_rates):
        ax.text(i, v + 1, f'{v:.1f}%', ha='center', fontsize=9)
    for i, v in enumerate(timeout_rates):
        ax.text(i + width, v + 1, f'{v:.1f}%', ha='center', fontsize=9)
    
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_success_rate.png'), dpi=150)
    plt.close()
    
    # 6. Heatmap Tempo per Utenti e Solver
    fig, ax = plt.subplots(figsize=(14, 8))
    pivot_table = combined_df.pivot_table(values='Time', index='Users', columns='Solver', aggfunc='mean')
    sns.heatmap(pivot_table, annot=True, fmt='.2f', cmap='RdYlGn_r', ax=ax, 
                linewidths=0.5, cbar_kws={'label': 'Tempo Medio (s)'})
    ax.set_title('Heatmap - Tempo Medio per Utenti e Solver', fontsize=14)
    ax.set_xlabel('Solver', fontsize=12)
    ax.set_ylabel('Numero di Utenti', fontsize=12)
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_heatmap_time.png'), dpi=150)
    plt.close()
    
    # 7. Confronto Objective (se disponibile)
    if combined_df['Objective'].notna().any():
        fig, ax = plt.subplots(figsize=(14, 7))
        for solver in combined_df['Solver'].unique():
            df_solver = combined_df[(combined_df['Solver'] == solver) & (combined_df['Objective'].notna())]
            if len(df_solver) > 0:
                obj_by_users = df_solver.groupby('Users')['Objective'].mean().reset_index()
                ax.plot(obj_by_users['Users'], obj_by_users['Objective'], 
                       marker='o', label=solver.upper(), color=SOLVER_COLORS.get(solver, '#333333'),
                       linewidth=2, markersize=8)
        
        ax.set_xlabel('Numero di Utenti', fontsize=12)
        ax.set_ylabel('Objective Medio', fontsize=12)
        ax.set_title('Confronto Solver - Objective Medio vs Numero di Utenti', fontsize=14)
        ax.legend(fontsize=11)
        plt.tight_layout()
        plt.savefig(os.path.join(comparison_dir, 'comparison_objective_vs_users.png'), dpi=150)
        plt.close()
    
    # 8. Scatter Plot comparativo per istanza (solo soluzioni trovate)
    fig, ax = plt.subplots(figsize=(14, 7))
    df_solutions = combined_df[combined_df['StatusCategory'].isin(['OPTIMAL', 'SAT', 'TIMEOUT(SAT)'])]
    
    for solver in df_solutions['Solver'].unique():
        df_solver = df_solutions[df_solutions['Solver'] == solver]
        ax.scatter(df_solver['Users'], df_solver['Time'], 
                  label=solver.upper(), color=SOLVER_COLORS.get(solver, '#333333'),
                  alpha=0.6, s=50)
    
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo (s)', fontsize=12)
    ax.set_title('Confronto Solver - Tempi di Risoluzione (solo soluzioni trovate)', fontsize=14)
    ax.legend(fontsize=11)
    ax.set_yscale('log')
    plt.tight_layout()
    plt.savefig(os.path.join(comparison_dir, 'comparison_scatter_time.png'), dpi=150)
    plt.close()
    
    print(f"  → Grafici comparativi salvati in: {comparison_dir}")


def print_summary_statistics(dfs, combined_df):
    """Stampa statistiche riassuntive."""
    print("\n" + "="*70)
    print("STATISTICHE RIASSUNTIVE")
    print("="*70)
    
    for solver_name, df in dfs.items():
        stats = compute_statistics(df, solver_name)
        print(f"\n{'─'*50}")
        print(f"║ SOLVER: {solver_name.upper()}")
        print(f"{'─'*50}")
        print(f"  Istanze totali:         {stats['total_instances']}")
        print(f"  Soluzioni OPTIMAL:      {stats['optimal_count']} ({stats['optimal_rate']:.1f}%)")
        print(f"  Soluzioni SAT:          {stats['sat_count']} ({stats['solution_rate']:.1f}%)")
        print(f"  TIMEOUT:                {stats['timeout_count']}")
        print(f"  Tempo medio (OPTIMAL):  {stats['avg_time_optimal']:.4f}s" if not np.isnan(stats['avg_time_optimal']) else "  Tempo medio (OPTIMAL):  N/A")
        print(f"  Tempo mediano (OPTIMAL):{stats['median_time_optimal']:.4f}s" if not np.isnan(stats['median_time_optimal']) else "  Tempo mediano (OPTIMAL):N/A")
        print(f"  Tempo min:              {stats['min_time']:.4f}s")
        print(f"  Tempo max:              {stats['max_time']:.4f}s")
        if not np.isnan(stats['avg_objective']):
            print(f"  Objective medio:        {stats['avg_objective']:.2f}")
            print(f"  Objective min:          {stats['min_objective']:.2f}")
            print(f"  Objective max:          {stats['max_objective']:.2f}")
    
    print("\n" + "="*70)
    
    # Salva statistiche in CSV
    stats_summary = []
    for solver_name, df in dfs.items():
        stats_summary.append(compute_statistics(df, solver_name))
    
    stats_df = pd.DataFrame(stats_summary)
    stats_path = os.path.join(STATS_DIR, "summary_statistics.csv")
    stats_df.to_csv(stats_path, index=False)
    print(f"\nStatistiche salvate in: {stats_path}")


def plot_benchmark():
    """Funzione principale per generare tutti i grafici."""
    print("\n" + "="*70)
    print("GENERAZIONE GRAFICI BENCHMARK")
    print("="*70)
    
    # Carica tutti i dati
    dfs, combined_df = load_all_data()
    
    if not dfs:
        print("Errore: Nessun file CSV trovato!")
        return
    
    print("\n--- Generazione grafici individuali per solver ---")
    for solver_name, df in dfs.items():
        print(f"\nProcessando {solver_name.upper()}...")
        plot_individual_solver(df, solver_name, IMG_DIR)
    
    if combined_df is not None and len(dfs) > 1:
        print("\n--- Generazione grafici comparativi ---")
        plot_comparison(combined_df, IMG_DIR)
    
    # Stampa statistiche
    print_summary_statistics(dfs, combined_df)
    
    print("\n" + "="*70)
    print(f"Tutti i grafici sono stati salvati in: {IMG_DIR}")
    print("="*70 + "\n")


if __name__ == "__main__":
    plot_benchmark()