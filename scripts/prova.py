import os
import subprocess
import time
import glob
import re
import csv

# ==============================================================================
# CONFIGURAZIONE
# ==============================================================================
SOLVER = "Gecode"
MODEL = "ACSsymmetry.mzn"           # Il tuo modello (aggiornato col parametro N_LOCS=5)
INSTANCES_DIR = "instances" # La cartella coi file .dzn
TIMEOUT_MS = 300000         # 5 minuti in millisecondi (per MiniZinc)
TIMEOUT_SEC = 305           # 5 min + 5 sec di buffer (per Python kill)
OUTPUT_FILE = "benchmark_results.csv"
MAX_CONSECUTIVE_TIMEOUTS = 3 # Si ferma dopo 3 timeout consecutivi

# ==============================================================================
# FUNZIONI
# ==============================================================================

def parse_filename(filename):
    """Estrae numero istanza, K e N dal nome file (es. inst_015_k3_n06.dzn)"""
    # Cerca pattern tipo: inst_015... o inst_15...
    # Se il generatore ha scritto k e n nel nome, li estraiamo
    match = re.search(r"inst_(\d+)_k(\d+)_n(\d+)", filename)
    if match:
        return int(match.group(1)), int(match.group(2)), int(match.group(3))
    
    # Fallback se il nome è solo inst_015.dzn
    match_simple = re.search(r"inst_(\d+)", filename)
    if match_simple:
        return int(match_simple.group(1)), -1, -1
    return 9999, -1, -1

def run_instance(instance_path):
    """Lancia MiniZinc e ritorna (tempo_impiegato, status)"""
    cmd = [
        "minizinc",
        "--solver", SOLVER,
        "--time-limit", str(TIMEOUT_MS),
        MODEL,
        instance_path
    ]

    start_time = time.time()
    try:
        # Esegue il comando
        result = subprocess.run(
            cmd, 
            capture_output=True, 
            text=True, 
            timeout=TIMEOUT_SEC
        )
        duration = time.time() - start_time
        output = result.stdout

        if "==========" in output:
            status = "OPTIMAL"
        elif "----------" in output:
            status = "SAT" # Trovata soluzione ma forse non ottima (interrotto)
        elif "UNSATISFIABLE" in output:
            status = "UNSAT"
        else:
            # Se MiniZinc finisce il tempo senza output conclusivo
            if duration >= (TIMEOUT_MS / 1000) - 1: 
                status = "TIMEOUT_MZN"
            else:
                status = "UNKNOWN/ERROR"
                print(f"Errore output:\n{result.stderr}")

    except subprocess.TimeoutExpired:
        duration = time.time() - start_time
        status = "TIMEOUT_KILL" # Python ha dovuto uccidere il processo
    
    return duration, status

# ==============================================================================
# MAIN
# ==============================================================================

if __name__ == "__main__":
    print(f"--- AVVIO BENCHMARK SU {SOLVER} ---")
    print(f"Modello: {MODEL}")
    print(f"Directory: {INSTANCES_DIR}")
    print("-" * 60)
    print(f"{'ID':<5} | {'Filename':<25} | {'K':<3} | {'N':<3} | {'Time (s)':<10} | {'Status'}")
    print("-" * 60)

    # 1. Trova e ordina i file
    files = glob.glob(os.path.join(INSTANCES_DIR, "*.dzn"))
    
    # Ordina in base al numero progressivo nell'istanza
    files.sort(key=lambda x: parse_filename(os.path.basename(x))[0])

    results = []
    consecutive_timeouts = 0

    for f_path in files:
        f_name = os.path.basename(f_path)
        inst_id, k, n = parse_filename(f_name)

        # 2. Esegui il test
        duration, status = run_instance(f_path)
        
        # 3. Stampa a video
        print(f"{inst_id:<5} | {f_name:<25} | {k:<3} | {n:<3} | {duration:<10.2f} | {status}")

        # 4. Salva dati in memoria
        results.append([inst_id, f_name, k, n, round(duration, 4), status])

        # 5. Controllo Timeout consecutivi
        if "TIMEOUT" in status:
            consecutive_timeouts += 1
        else:
            consecutive_timeouts = 0
            
        if consecutive_timeouts >= MAX_CONSECUTIVE_TIMEOUTS:
            print("\n!!! Rilevati 3 Timeout consecutivi. Interruzione Benchmark. !!!")
            print("Il flesso esponenziale è stato superato.")
            break

    # 6. Scrittura CSV finale
    with open(OUTPUT_FILE, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["InstanceID", "Filename", "K_Vehicles", "N_Users", "Time_Seconds", "Status"])
        writer.writerows(results)

    print("-" * 60)
    print(f"Risultati salvati in: {OUTPUT_FILE}")