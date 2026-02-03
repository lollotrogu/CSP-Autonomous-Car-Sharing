include "globals.mzn";

% ==============================================================================
% 1. PARAMETRI DI INPUT (Dati forniti)
% ==============================================================================

int: K;        % Numero veicoli (4)
int: N_USERS;  % Numero utenti (8)
int: C;        % Capacità (4)

% Dati topologici reali (Matrice 11x11 landmark)
array[1..11, 1..11] of int: real_dist;
array[1..11, 1..11] of int: real_time;

% Il grafo degli eventi (Lunghezza 40 nelle tue istanze)
% Struttura presunta: 
% 1..N_USERS: Pickup Andata
% N_USERS+1..2*N_USERS: Drop Andata
% 2*N_USERS+1..3*N_USERS: Pickup Ritorno
% 3*N_USERS+1..4*N_USERS: Drop Ritorno
% ... Poi Start Depots e End Depots
int: N_TASKS = 4 * N_USERS;             % 32 task totali
int: N_NODES = N_TASKS + 2 * K;         % 40 nodi totali

set of int: NODES = 1..N_NODES;
set of int: TASKS = 1..N_TASKS;

array[NODES] of int: node_location;
array[NODES] of int: early_time;
array[NODES] of int: late_time;
array[NODES] of int: demand;
array[NODES] of int: service;

% --- Definizione Insiemi per Leggibilità ---
set of int: OutPickups = 1..N_USERS;
set of int: OutDrops   = (N_USERS + 1)..(2 * N_USERS);
set of int: InPickups  = (2 * N_USERS + 1)..(3 * N_USERS);
set of int: InDrops    = (3 * N_USERS + 1)..(4 * N_USERS);
set of int: Starts     = (N_TASKS + 1)..(N_TASKS + K);
set of int: Ends       = (N_TASKS + K + 1)..(N_TASKS + 2 * K);

set of int: Pickups = OutPickups union InPickups;
set of int: Drops   = OutDrops union InDrops;

% ==============================================================================
% 2. VARIABILI DECISIONALI (3-Index Formulation)
% ==============================================================================

% x[k, i, j]: Veicolo k viaggia da i a j
array[1..K, NODES, NODES] of var bool: x;

% B[k, i]: Orario di inizio servizio al nodo i col veicolo k
array[1..K, NODES] of var 0..1440: B;

% L[k, i]: Carico del veicolo k DOPO aver visitato il nodo i
array[1..K, NODES] of var 0..C: L;

% -----------------------------------------------------------------------------
% Arrival times (mappatura dalle variabili B per il nodo visitato)
% Definiamo `arrival[i]` per i TASK (pickup/drop) come il tempo effettivo di
% inizio servizio sul nodo i, indipendente dal veicolo che lo visita.
array[1..N_TASKS] of var 0..1440: arrival;

% Se il veicolo k entra nel task i (esiste un predecessore p con x[k,p,i]=true),
% allora l'arrival del task i corrisponde a B[k,i]. Poiché ogni task è visitato
% esattamente da un veicolo, questa mappatura è ben definita.
constraint forall(k in 1..K, i in TASKS) (
    sum(p in NODES)(x[k,p,i]) = 1 -> arrival[i] = B[k,i]
);

% ==============================================================================
% 3. VINCOLI
% ==============================================================================

% --- A. Flow Constraints (Percorso) ---

% 1. Ogni Task (Pickup/Drop) deve essere visitato esattamente una volta da un veicolo
constraint forall(i in TASKS) (
    sum(k in 1..K, j in NODES) (x[k, i, j]) = 1
);

% 2. Partenza dal Deposito specifico
% Il veicolo k DEVE partire dal suo nodo Start specifico (indice N_TASKS + k)
constraint forall(k in 1..K) (
    sum(j in NODES) (x[k, N_TASKS + k, j]) = 1
);

% 3. Arrivo al Deposito specifico
% Il veicolo k DEVE finire al suo nodo End specifico (indice N_TASKS + K + k)
constraint forall(k in 1..K) (
    sum(i in NODES) (x[k, i, N_TASKS + K + k]) = 1
);

% 4. Conservazione del Flusso (Kirchhoff) nei nodi Task
% Se entro in j, devo uscire da j.
constraint forall(k in 1..K, j in TASKS) (
    sum(i in NODES) (x[k, i, j]) = sum(i in NODES) (x[k, j, i])
);

% 5. Prevenzione Auto-anelli e Archi impossibili
constraint forall(k in 1..K, i in NODES) (x[k, i, i] = false);
% Non si può entrare in uno Start
constraint forall(k in 1..K, i in NODES, j in Starts) (x[k, i, j] = false);
% Non si può uscire da un End
constraint forall(k in 1..K, i in Ends, j in NODES) (x[k, i, j] = false);


% --- B. Pairing & Precedence (Coppie Pickup-Drop) ---

% 6. Coupling: Se il veicolo k fa il Pickup 'i', deve fare il Drop associato.
% Mapping: 
% Outbound: Pickup i (1..8) -> Drop i+8
% Inbound: Pickup i (17..24) -> Drop i+8
constraint forall(k in 1..K, i in OutPickups) (
    sum(j in NODES)(x[k, i, j]) = sum(j in NODES)(x[k, i + N_USERS, j])
);
constraint forall(k in 1..K, i in InPickups) (
    sum(j in NODES)(x[k, i, j]) = sum(j in NODES)(x[k, i + N_USERS, j])
);

% 7. Precedence: Pickup deve avvenire PRIMA del Drop (temporalmente)
% Nota: questo è gestito implicitamente dai vincoli temporali (Time Consistency), 
% ma se necessario si può forzare B[pick] < B[drop].


% --- C. Time Consistency & Windows ---

% 8. Time Consistency (Eq. 6 Paper)
% Se viaggio da i a j, il tempo deve scorrere coerentemente.
% Usiamo la matrice real_time mappata sui node_location.
constraint forall(k in 1..K, i in NODES, j in NODES) (
    x[k, i, j] -> 
    B[k, j] >= B[k, i] + service[i] + real_time[node_location[i], node_location[j]]
);

% 9. Time Windows (Hard Constraints da input)
% Arrival (B) deve rispettare early e late time.
constraint forall(k in 1..K, i in NODES) (
    B[k, i] >= early_time[i] /\
    B[k, i] <= late_time[i]
);


% --- D. Load Constraints ---

% 10. Load Consistency (Eq. 7 Paper)
% Aggiornamento del carico lungo il percorso.
constraint forall(k in 1..K, i in NODES, j in NODES) (
    x[k, i, j] -> L[k, j] = L[k, i] + demand[j]
);

% 11. Carico ai depositi
% Si parte vuoti e si finisce vuoti (teoricamente, ma il vincolo precedente lo gestisce se demand è 0).
constraint forall(k in 1..K, s in Starts)(L[k, s] = 0);
% Il carico non deve mai superare C (definito nel dominio, ma esplicitiamo).
constraint forall(k in 1..K, i in NODES)(L[k, i] <= C);

% ------------------------------------------------------------------------------
% E. QUALITÀ DEL SERVIZIO (Max Ride Time)
% ------------------------------------------------------------------------------

% Parametro: Massimo tempo in minuti che un passeggero può passare a bordo.
% Per Parma (città media), 30 o 45 minuti sono valori realistici.
int: MaxRideTime = 30; 

constraint forall(i in 1..N_USERS)(
    % 1. VIAGGIO DI ANDATA
    % Orario Arrivo al Drop - (Orario Arrivo al Pickup + Tempo Servizio per salire)
    arrival[i + N_USERS] - (arrival[i] + service[i]) <= MaxRideTime
    
    /\
    
    % 2. VIAGGIO DI RITORNO
    % Orario Arrivo al Drop - (Orario Arrivo al Pickup + Tempo Servizio per salire)
    arrival[i + 3*N_USERS] - (arrival[i + 2*N_USERS] + service[i+2*N_USERS]) <= MaxRideTime
);

% ------------------------------------------------------------------------------
% F. TIGHTENING DELLE FINESTRE TEMPORALI (Ottimizzazione)
% ------------------------------------------------------------------------------
% Sfruttiamo il MaxRideTime per restringere le finestre temporali PRIMA della ricerca.
% Se devo scendere entro le 10:00 e il viaggio dura max 30 min, devo salire entro le 9:30.

constraint forall(i in 1..N_USERS)(
    % ANDATA: Il pickup non può avvenire troppo presto rispetto al drop reale
    arrival[i] >= arrival[i + N_USERS] - MaxRideTime - service[i]
    /\
    % RITORNO
    arrival[i + 2*N_USERS] >= arrival[i + 3*N_USERS] - MaxRideTime - service[i+2*N_USERS]
);

% ==============================================================================
% 4. FUNZIONE OBIETTIVO
% ==============================================================================

% Minimizzare la distanza totale percorsa.
% Usiamo la matrice real_dist.
var int: total_distance = sum(k in 1..K, i in NODES, j in NODES) (
    if x[k, i, j] then real_dist[node_location[i], node_location[j]] else 0 endif
);

solve minimize total_distance;

% ==============================================================================
% 5. OUTPUT
% ==============================================================================
output [
    "Total Distance: " ++ show(total_distance) ++ "\n"
] ++
[
    if i == N_TASKS + k then % Se è il nodo Start del veicolo k
        "\nVehicle " ++ show(k) ++ ": Start(" ++ show(node_location[i]) ++ ")"
    else "" endif ++
    if fix(x[k, i, j]) then
        " -> " ++ show(j) ++ " [Loc:" ++ show(node_location[j]) ++ 
        ", Time:" ++ show(B[k,j]) ++ 
        ", Load:" ++ show(L[k,j]) ++ "]"
    else "" endif
    | k in 1..K, i in NODES, j in NODES
    where fix(x[k, i, j])
];