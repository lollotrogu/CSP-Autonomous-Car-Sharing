import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import os

# Ottieniamo la cartella corrente (scripts)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
STATS_DIR = os.path.join(SCRIPT_DIR, "statistics")
IMG_DIR = os.path.join(SCRIPT_DIR, "plots")

# Percorso del file CSV per Gecode
CSV_FILE = os.path.join(STATS_DIR, "gecode", "benchmark_results_gecode.csv")

# Colore per Gecode
SOLVER_COLOR = '#2ecc71'  # verde
SOLVER_NAME = 'gecode'

# Timeout value per i grafici
TIMEOUT_VAL = 60.0  # secondi

if not os.path.exists(IMG_DIR):
    os.makedirs(IMG_DIR)


def load_data():
    """Carica il CSV di Gecode."""
    if os.path.exists(CSV_FILE):
        df = pd.read_csv(CSV_FILE)
        print(f"✓ Caricato {SOLVER_NAME}: {len(df)} istanze")
        return df
    else:
        print(f"✗ File non trovato: {CSV_FILE}")
        return None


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


def compute_statistics(df):
    """Calcola statistiche dettagliate per Gecode."""
    stats = {
        'solver': SOLVER_NAME,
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
    
    stats['optimal_rate'] = (stats['optimal_count'] / stats['total_instances']) * 100
    stats['solution_rate'] = (stats['sat_count'] / stats['total_instances']) * 100
    
    return stats


def plot_gecode(df, output_dir):
    """Genera tutti i grafici per Gecode."""
    solver_dir = os.path.join(output_dir, SOLVER_NAME)
    if not os.path.exists(solver_dir):
        os.makedirs(solver_dir)
    
    df = df.copy()
    df['StatusCategory'] = df['Status'].apply(categorize_status)
    
    sns.set_theme(style="whitegrid")
    color = SOLVER_COLOR
    
    # 1. Tempo vs Numero di Utenti
    fig, ax = plt.subplots(figsize=(12, 6))
    for status, marker, alpha in [('OPTIMAL', 'o', 1.0), ('TIMEOUT(SAT)', 's', 0.7), ('SAT', '^', 0.8), ('TIMEOUT', 'x', 0.5)]:
        mask = df['StatusCategory'] == status
        if mask.any():
            ax.scatter(df.loc[mask, 'Users'], df.loc[mask, 'Time'], 
                      label=status, marker=marker, alpha=alpha, s=60)
    ax.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', alpha=0.7, label='Timeout')
    ax.set_xlabel('Numero di Utenti', fontsize=12)
    ax.set_ylabel('Tempo (s)', fontsize=12)
    ax.set_title(f'{SOLVER_NAME.upper()} - Tempo di Risoluzione vs Utenti', fontsize=14)
    ax.legend()
    ax.set_yscale('log')
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{SOLVER_NAME}_time_vs_users.png'), dpi=150)
    plt.close()
    
    # 2. Distribuzione Status
    fig, ax = plt.subplots(figsize=(10, 6))
    status_counts = df['StatusCategory'].value_counts()
    colors_status = ['#2ecc71', '#f39c12', '#3498db', '#e74c3c', '#95a5a6']
    ax.pie(status_counts.values, labels=status_counts.index, autopct='%1.1f%%', 
           colors=colors_status[:len(status_counts)], explode=[0.02]*len(status_counts))
    ax.set_title(f'{SOLVER_NAME.upper()} - Distribuzione degli Status', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{SOLVER_NAME}_status_distribution.png'), dpi=150)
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
    ax.set_title(f'{SOLVER_NAME.upper()} - Tempo Medio per Utenti', fontsize=14)
    ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{SOLVER_NAME}_avg_time_by_users.png'), dpi=150)
    plt.close()
    
    # 4. Distribuzione Objective (se presente)
    if df['Objective'].notna().any():
        fig, ax = plt.subplots(figsize=(12, 6))
        df_obj = df[df['Objective'].notna()]
        ax.scatter(df_obj['Users'], df_obj['Objective'], c=color, alpha=0.7, s=60)
        ax.set_xlabel('Numero di Utenti', fontsize=12)
        ax.set_ylabel('Valore Objective', fontsize=12)
        ax.set_title(f'{SOLVER_NAME.upper()} - Objective vs Utenti', fontsize=14)
        plt.tight_layout()
        plt.savefig(os.path.join(solver_dir, f'{SOLVER_NAME}_objective_vs_users.png'), dpi=150)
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
    ax.set_title(f'{SOLVER_NAME.upper()} - Distribuzione Tempi per Utenti', fontsize=14)
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{SOLVER_NAME}_boxplot_time.png'), dpi=150)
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
        ax.set_title(f'{SOLVER_NAME.upper()} - Distribuzione Tempi di Risoluzione', fontsize=14)
        ax.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(solver_dir, f'{SOLVER_NAME}_time_histogram.png'), dpi=150)
    plt.close()
    
    print(f"  → Grafici {SOLVER_NAME} salvati in: {solver_dir}")


def print_summary_statistics(df):
    """Stampa statistiche riassuntive per Gecode."""
    stats = compute_statistics(df)
    
    print("\n" + "="*70)
    print("STATISTICHE RIASSUNTIVE - GECODE")
    print("="*70)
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
    print("="*70)
    
    # Salva statistiche in CSV
    stats_df = pd.DataFrame([stats])
    stats_path = os.path.join(STATS_DIR, "gecode", "summary_statistics_gecode.csv")
    os.makedirs(os.path.dirname(stats_path), exist_ok=True)
    stats_df.to_csv(stats_path, index=False)
    print(f"\nStatistiche salvate in: {stats_path}")


def plot_benchmark():
    """Funzione principale per generare tutti i grafici Gecode."""
    print("\n" + "="*70)
    print("GENERAZIONE GRAFICI BENCHMARK - GECODE")
    print("="*70)
    
    df = load_data()
    
    if df is None:
        print("Errore: File CSV di Gecode non trovato!")
        return
    
    print(f"\nProcessando {SOLVER_NAME.upper()}...")
    plot_gecode(df, IMG_DIR)
    
    print_summary_statistics(df)
    
    print("\n" + "="*70)
    print(f"Tutti i grafici sono stati salvati in: {os.path.join(IMG_DIR, SOLVER_NAME)}")
    print("="*70 + "\n")


if __name__ == "__main__":
    plot_benchmark()
