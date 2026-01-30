import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import os

# Ottieniamo la cartella corrente (scripts)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_CSV = os.path.join(SCRIPT_DIR, "benchmark_results.csv")
IMG_DIR = os.path.join(SCRIPT_DIR, "plots")

if not os.path.exists(IMG_DIR):
    os.makedirs(IMG_DIR)

def plot_benchmark():
    if not os.path.exists(INPUT_CSV):
        print(f"Errore: File {INPUT_CSV} non trovato. Esegui prima run_benchmark.py")
        return
        
    df = pd.read_csv(INPUT_CSV)
    
    # Per i grafici, impostiamo il timeout visuale a 300s
    TIMEOUT_VAL = 300.0
    df.loc[df['Status'].astype(str).str.contains('TIMEOUT'), 'Time'] = TIMEOUT_VAL

    sns.set_theme(style="whitegrid")
    
    # 1. Performance Temporale
    plt.figure(figsize=(12, 6))
    sns.lineplot(data=df, x="Users", y="Time", hue="Solver", marker="o")
    plt.axhline(y=TIMEOUT_VAL, color='r', linestyle='--', label="Timeout")
    plt.title("Tempo di Risoluzione vs Complessità (Utenti)")
    plt.savefig(os.path.join(IMG_DIR, "1_time_vs_users.png"))
    plt.close()
    
    # 2. Affidabilità (Chi risolve di più?)
    plt.figure(figsize=(10, 6))
    df['SimpleStatus'] = df['Status'] # Copia per semplificare se necessario
    status_counts = df.groupby(['Solver', 'SimpleStatus']).size().reset_index(name='Count')
    
    sns.barplot(data=status_counts, x="Solver", y="Count", hue="SimpleStatus", palette="viridis")
    plt.title("Numero di Soluzioni trovate per Solver")
    plt.savefig(os.path.join(IMG_DIR, "2_solver_reliability.png"))
    plt.close()

    print(f"Grafici generati nella cartella: {IMG_DIR}")

if __name__ == "__main__":
    plot_benchmark()