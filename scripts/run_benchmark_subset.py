import os
import subprocess
import time
import re
import pandas as pd
import glob
import sys

# --- CONFIGURAZIONE PERCORSI ---
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_FILE = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "ACS_chuffed.mzn"))
INSTANCES_DIR = os.path.join(SCRIPT_DIR, "instances")
OUTPUT_CSV = os.path.join(SCRIPT_DIR, "statistics", "benchmark_chuffed_results_subset.csv")

TIMEOUT_MS = 300000  # 5 Minuti (istanze grandi)

# Istanze da testare
INSTANCES_TO_TEST = [98, 99, 100]

SOLVERS = ["chuffed"]

# Debug mode
DEBUG = True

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

def parse_output(output_str, stderr_str=""):
    status = "UNKNOWN"
    obj_val = None
    solve_time = TIMEOUT_MS / 1000.0
    
    # Se c'è errore nel stderr, lo reportiamo
    if "Error" in stderr_str or "error" in stderr_str:
        if DEBUG:
            print(f"\n[DEBUG] STDERR: {stderr_str[:200]}")
        return "ERROR", None, solve_time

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

    # Cerca tempo - prova vari pattern
    time_match = re.search(r"solveTime=([0-9.]+)", output_str)
    if not time_match:
        # Prova pattern alternativo
        time_match = re.search(r"solve\s+time:\s*([0-9.]+)", output_str, re.IGNORECASE)
    if not time_match:
        # Prova a cercare nel stderr
        time_match = re.search(r"([0-9.]+)s", stderr_str)
    
    if time_match:
        solve_time = float(time_match.group(1))
    
    if DEBUG and solve_time >= (TIMEOUT_MS/1000 - 5):
        print(f"[DEBUG] Possibile timeout o istanza non completata")
        print(f"[DEBUG] Status: {status}, Obj: {obj_val}, Time: {solve_time}s")
    
    return status, obj_val, solve_time

def check_paths():
    print(f"--- VERIFICA PERCORSI ---")
    print(f"Cartella Script:   {SCRIPT_DIR}")
    print(f"Modello .mzn:      {MODEL_FILE}")
    print(f"Cartella Dati:     {INSTANCES_DIR}")
    print(f"Istanze da testare: {INSTANCES_TO_TEST}")
    
    if not os.path.exists(MODEL_FILE):
        print("ERRORE CRITICO: Non trovo ACS_chuffed.mzn nella cartella superiore!")
        sys.exit(1)
    
    # Cerca solo le istanze specificate
    selected_files = []
    for num in INSTANCES_TO_TEST:
        filepath = os.path.join(INSTANCES_DIR, f"inst_{num:03d}.dzn")
        if os.path.exists(filepath):
            selected_files.append(filepath)
        else:
            print(f"AVVISO: Istanza inst_{num:03d}.dzn non trovata!")
    
    print(f"Istanze trovate: {len(selected_files)}")
    print("-------------------------\n")
    return sorted(selected_files)

def run_tests():
    instance_files = check_paths()
    results = []

    print(f"Inizio Benchmark SUBSET con solver: {SOLVERS}\n")

    for filepath in instance_files:
        filename = os.path.basename(filepath)
        cars, users = get_instance_info(filepath)
        
        for solver_name in SOLVERS:
            print(f"[{solver_name.upper()}] su {filename} (Cars:{cars}, Users:{users})... ", end="", flush=True)
            
            cmd = [
                "minizinc",
                "--solver", solver_name,
                "--time-limit", str(TIMEOUT_MS),
                "--statistics",
                MODEL_FILE,
                filepath
            ]
            
            try:
                # Esecuzione
                process = subprocess.run(cmd, capture_output=True, text=True, timeout=(TIMEOUT_MS/1000)+10)
                status, obj, solve_time = parse_output(process.stdout, process.stderr)
                
                # Gestione timeout reale
                if solve_time >= (TIMEOUT_MS/1000) - 1:
                    status = "TIMEOUT"
                    if obj is not None: status = "TIMEOUT(SAT)"
                
                print(f"-> {status} ({solve_time:.2f}s, obj={obj})")
                
                results.append({
                    "Instance": filename,
                    "Solver": solver_name,
                    "Users": users,
                    "Cars": cars,
                    "Time": solve_time,
                    "Objective": obj,
                    "Status": status
                })

            except subprocess.TimeoutExpired:
                print(f"-> TIMEOUT (processo)")
                results.append({
                    "Instance": filename,
                    "Solver": solver_name,
                    "Users": users,
                    "Cars": cars,
                    "Time": TIMEOUT_MS/1000,
                    "Objective": None,
                    "Status": "TIMEOUT"
                })
            except Exception as e:
                print(f"ERROR: {e}")
                results.append({
                    "Instance": filename,
                    "Solver": solver_name,
                    "Users": users,
                    "Cars": cars,
                    "Time": None,
                    "Objective": None,
                    "Status": "ERROR"
                })

    # Salvataggio
    df = pd.DataFrame(results)
    os.makedirs(os.path.dirname(OUTPUT_CSV), exist_ok=True)
    df.to_csv(OUTPUT_CSV, index=False)
    print(f"\n{'='*60}")
    print(f"Benchmark completato!")
    print(f"Risultati salvati in: {OUTPUT_CSV}")
    print(f"Istanze testate: {len(instance_files)}")
    print(f"{'='*60}\n")
    print(df.to_string(index=False))

if __name__ == "__main__":
    run_tests()
