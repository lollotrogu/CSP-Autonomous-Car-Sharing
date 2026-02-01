import os
import subprocess
import time
import re
import pandas as pd
import glob
import sys

# --- CONFIGURAZIONE PERCORSI ---
# Ottieniamo la cartella dove si trova QUESTO script (cioè ".../scripts")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Il modello è nella cartella superiore (parent directory)
MODEL_FILE = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "ACS.mzn"))

# Le istanze sono nella stessa cartella dello script, sottocartella "instances"
INSTANCES_DIR = os.path.join(SCRIPT_DIR, "instances")

# File di output (lo salviamo dentro scripts per comodità)
OUTPUT_CSV = os.path.join(SCRIPT_DIR, "benchmark_results.csv")

TIMEOUT_MS = 60000   # 60 Secondi (Consigliato)

# I solver da testare (in base al tuo screenshot)
# "ortools" è l'ID da riga di comando per OR Tools CP-SAT
SOLVERS = ["chuffed"] 

def get_instance_info(filepath):
    """Legge K e N_USERS dal file .dzn"""
    try:
        with open(filepath, "r") as f:
            content = f.read()
            k = int(re.search(r"K\s*=\s*(\d+);", content).group(1))
            n_users = int(re.search(r"N_USERS\s*=\s*(\d+);", content).group(1))
            return k, n_users
    except Exception as e:
        print(f"Warn: Impossibile leggere info da {os.path.basename(filepath)}")
        return 0, 0

def parse_output(output_str):
    status = "UNKNOWN"
    obj_val = None
    solve_time = TIMEOUT_MS / 1000.0 

    if "=====UNSATISFIABLE=====" in output_str:
        status = "UNSAT"
    elif "==========" in output_str:
        status = "OPTIMAL"
    elif "----------" in output_str:
        status = "SAT"
    
    # Cerca obiettivo
    obj_match = re.search(r"Distanza Totale:\s*([0-9.]+)", output_str)
    if obj_match:
        obj_val = float(obj_match.group(1))
        if status == "UNKNOWN": status = "SAT"

    # Cerca tempo
    time_match = re.search(r"solveTime=([0-9.]+)", output_str)
    if time_match:
        solve_time = float(time_match.group(1))
    
    return status, obj_val, solve_time

def check_paths():
    print(f"--- VERIFICA PERCORSI ---")
    print(f"Cartella Script: {SCRIPT_DIR}")
    print(f"Modello .mzn:    {MODEL_FILE}")
    print(f"Cartella Dati:   {INSTANCES_DIR}")
    
    if not os.path.exists(MODEL_FILE):
        print("ERRORE CRITICO: Non trovo ACS.mzn nella cartella superiore!")
        sys.exit(1)
        
    files = glob.glob(os.path.join(INSTANCES_DIR, "*.dzn"))
    print(f"Istanze trovate: {len(files)}")
    
    if len(files) == 0:
        print("ERRORE: Nessuna istanza .dzn trovata in scripts/instances.")
        sys.exit(1)
    
    print("-------------------------\n")
    return sorted(files)

def run_tests():
    instance_files = check_paths()
    results = []

    print(f"Inizio Benchmark con solver: {SOLVERS}")

    for filepath in instance_files:
        filename = os.path.basename(filepath)
        cars, users = get_instance_info(filepath)
        
        for solver_name in SOLVERS:
            print(f"[{solver_name.upper()}] su {filename} (U:{users})... ", end="", flush=True)
            
            '''
            Configurazione con gecode
            cmd = [
                "minizinc",
                "--solver", solver_name,
                "--time-limit", str(TIMEOUT_MS),
                "--statistics",
                MODEL_FILE,
                filepath
            ]
            '''
            #Configurazione chuffed
            cmd = [
                "minizinc",
                "--solver", solver_name,
                "--time-limit", str(TIMEOUT_MS),
                "-f",  # Abilita free search per Chuffed
                "--statistics",
                MODEL_FILE,
                filepath
            ]
            
            try:
                # Esecuzione
                process = subprocess.run(cmd, capture_output=True, text=True)
                status, obj, solve_time = parse_output(process.stdout)
                
                # Gestione timeout reale
                if solve_time >= (TIMEOUT_MS/1000) - 1:
                    status = "TIMEOUT"
                    if obj is not None: status = "TIMEOUT(SAT)" 
                
                print(f"-> {status} ({solve_time:.2f}s)")
                
                results.append({
                    "Instance": filename,
                    "Solver": solver_name,
                    "Users": users,
                    "Cars": cars,
                    "Time": solve_time,
                    "Objective": obj,
                    "Status": status
                })

            except Exception as e:
                print(f"ERROR: {e}")

    # Salvataggio
    df = pd.DataFrame(results)
    df.to_csv(OUTPUT_CSV, index=False)
    print(f"\nFinito! Risultati salvati in: {OUTPUT_CSV}")

if __name__ == "__main__":
    run_tests()