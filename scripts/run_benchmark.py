import os
import subprocess
import time
import re
import pandas as pd
import glob
import sys

# --- PATH CONFIGURATION ---
# Get the folder where THIS script is located (i.e. ".../scripts")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# The model is in the parent directory
MODEL_FILE = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "ACS.mzn"))

# Instances are in the same folder as the script, subfolder "instances"
INSTANCES_DIR = os.path.join(SCRIPT_DIR, "instances")

# Output file (saved inside scripts for convenience)
OUT_CSV = os.path.join(SCRIPT_DIR, "benchmark_results.csv")

TIMEOUT_MS = 300000  # 5 Minuti

# Solvers to test
# "ortools" is the command-line ID for OR Tools CP-SAT
SOLVERS = ["gecode", "chuffed", "ortools"] 

def get_instance_info(filepath):
    """Reads K and N_USERS from the .dzn file"""
    try:
        with open(filepath, "r") as f:
            content = f.read()
            k = int(re.search(r"K\s*=\s*(\d+);", content).group(1))
            n_users = int(re.search(r"N_USERS\s*=\s*(\d+);", content).group(1))
            return k, n_users
    except Exception as e:
        print(f"Warn: Unable to read info from {os.path.basename(filepath)}")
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
    
    # Search for objective value
    obj_match = re.search(r"Distanza Totale:\s*([0-9.]+)", output_str)
    if obj_match:
        obj_val = float(obj_match.group(1))
        if status == "UNKNOWN": status = "SAT"

    # Search for solve time
    time_match = re.search(r"solveTime=([0-9.]+)", output_str)
    if time_match:
        solve_time = float(time_match.group(1))
    
    return status, obj_val, solve_time

def check_paths():
    print(f"--- PATH VERIFICATION ---")
    print(f"Script Folder:   {SCRIPT_DIR}")
    print(f"Model .mzn:      {MODEL_FILE}")
    print(f"Data Folder:     {INSTANCES_DIR}")
    
    if not os.path.exists(MODEL_FILE):
        print("CRITICAL ERROR: Cannot find ACS.mzn in the parent folder!")
        sys.exit(1)
        
    files = glob.glob(os.path.join(INSTANCES_DIR, "*.dzn"))
    print(f"Instances found: {len(files)}")
    
    if len(files) == 0:
        print("ERROR: No .dzn instances found in scripts/instances.")
        sys.exit(1)
    
    print("-------------------------\n")
    return sorted(files)

def run_tests():
    instance_files = check_paths()
    results = []

    print(f"Starting Benchmark with solvers: {SOLVERS}")

    for filepath in instance_files:
        filename = os.path.basename(filepath)
        cars, users = get_instance_info(filepath)
        
        for solver_name in SOLVERS:
            print(f"[{solver_name.upper()}] su {filename} (U:{users})... ", end="", flush=True)
            
            cmd = [
                "minizinc",
                "--solver", solver_name,
                "--time-limit", str(TIMEOUT_MS),
                "--statistics",
                MODEL_FILE,
                filepath
            ]
            
            try:
                # Execution
                process = subprocess.run(cmd, capture_output=True, text=True)
                status, obj, solve_time = parse_output(process.stdout)
                
                # Handle real timeout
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

    # Save results
    df = pd.DataFrame(results)
    df.to_csv(OUT_CSV, index=False)
    print(f"\nDone! Results saved in: {OUT_CSV}")

if __name__ == "__main__":
    run_tests()