include "globals.mzn";

% ==========================================
% 1. PARAMETRI DI INPUT
% ==========================================

int: N_LOCS = 5; 
array[1..N_LOCS, 1..N_LOCS] of int: real_dist; 
array[1..N_LOCS, 1..N_LOCS] of int: real_time;

int: K;          % Veicoli
int: N_USERS;    % Utenti
int: C;          % Capacità

% Definizione Grafo
int: N_TotalTrip = 4 * N_USERS; 
int: N_EVENTS = N_TotalTrip + 2*K; 

set of int: TotalTrip = 1..N_TotalTrip; 
set of int: STARTS = N_TotalTrip+1 .. N_TotalTrip+K; 
set of int: ENDS = N_TotalTrip+K+1 .. N_TotalTrip+2*K;
set of int: EVENTS = 1..N_EVENTS; 

array[EVENTS] of int: node_location; 
array[EVENTS] of int: early_time;    
array[EVENTS] of int: late_time;     
array[EVENTS] of int: demand;        
array[EVENTS] of int: service;       

% ==========================================
% 2. VARIABILI DECISIONALI
% ==========================================

array[EVENTS] of var EVENTS: next;        
array[EVENTS] of var 1..K: vehicle;       
array[EVENTS] of var 0..1440: arrival;    
array[EVENTS] of var 0..C: load;          

% --- Variabili per Reporting (Coerenza con Paper DARP) ---
array[1..N_USERS] of var int: ride_time_outbound;
array[1..N_USERS] of var int: ride_time_inbound;

% ==========================================
% 3. OTTIMIZZAZIONE 1: ARC CONSISTENCY (Il "Taglia-Rami")
% ==========================================
% Eliminiamo a priori gli archi impossibili per tempo.

function bool: is_feasible(int: i, int: j) =
    if i == j then false               % No auto-anelli (tranne ENDS)
    elseif j in STARTS then false      % Mai entrare in uno Start
    elseif i in ENDS then false        % Mai uscire da un End
    else
        % CONTROLLO TEMPO:
        % Posso arrivare a j entro il suo orario di chiusura?
        early_time[i] + service[i] + real_time[node_location[i], node_location[j]] <= late_time[j]
    endif;

% Applicazione del filtro al dominio di 'next'
constraint forall(i in TotalTrip union STARTS)(
    let {
        % Insieme dei successori validi
        set of int: valid_successors = { j | j in EVENTS where is_feasible(i, j) } 
        union 
        % Gli Start devono poter andare al proprio End (caso veicolo inutilizzato)
        (if i in STARTS then { i + K } else {} endif)
        union
        % Gli End devono essere raggiungibili dai nodi serviti dallo stesso veicolo
        { j | j in ENDS } 
    } in 
    next[i] in valid_successors
);

% ==========================================
% 4. OTTIMIZZAZIONE 2: SYMMETRY BREAKING (Best Practice)
% ==========================================
% I veicoli sono identici. Imponiamo un ordine di utilizzo.
% Se il veicolo k non viene usato (va diretto da Start a End),
% allora il veicolo k+1 NON può essere usato.

constraint forall(k in 1..K-1)(
    (next[N_TotalTrip + k] == N_TotalTrip + K + k) -> 
    (next[N_TotalTrip + k+1] == N_TotalTrip + K + k+1)
);

% ==========================================
% 5. VINCOLI BASE
% ==========================================

% Routing
constraint alldifferent([next[i] | i in TotalTrip union STARTS]);
constraint forall(i in ENDS)(next[i] = i);
constraint forall(i in TotalTrip union STARTS)(not (next[i] in STARTS));

% Veicoli
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\          
    vehicle[N_TotalTrip + K + k] = k         
);
constraint forall(i in TotalTrip union STARTS)(
    vehicle[next[i]] = vehicle[i]
);

% Stesso veicolo per le coppie di eventi (Coupling)
constraint forall(i in 1..N_USERS)(
    vehicle[i] = vehicle[i + N_USERS] /\          % Andata
    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS] % Ritorno
);

% Time Windows
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% Propagazione Tempo
constraint forall(i in TotalTrip union STARTS)(
    arrival[next[i]] >= arrival[i] + service[i] + 
        real_time[node_location[i], node_location[next[i]]]
);

% Precedenze Temporali Logiche
constraint forall(i in 1..N_USERS)(
    % Drop Andata > Pickup Andata
    arrival[i + N_USERS] >= arrival[i] + service[i] + real_time[node_location[i], node_location[i+N_USERS]] /\ 
    % Drop Ritorno > Pickup Ritorno
    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]
);

% --- MAX RIDE TIME (Anti-Sequestro & Coerenza Paper) ---
constraint forall(i in 1..N_USERS)(
    % Andata
    arrival[i + N_USERS] <= 
    arrival[i] + service[i] + (real_time[node_location[i], node_location[i+N_USERS]] * 2) + 30 
    /\
    % Ritorno
    arrival[i + 3*N_USERS] <= 
    arrival[i + 2*N_USERS] + service[i+2*N_USERS] + (real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]] * 2) + 30
);

% Calcolo Variabili Report (Ride Time effettivo)
constraint forall(i in 1..N_USERS)(
    ride_time_outbound[i] = arrival[i + N_USERS] - arrival[i] - service[i] /\
    ride_time_inbound[i] = arrival[i + 3*N_USERS] - arrival[i + 2*N_USERS] - service[i+2*N_USERS]
);

% Capacità
constraint forall(k in STARTS)(load[k] = 0);
constraint forall(i in TotalTrip union STARTS)(
    load[next[i]] = load[i] + demand[next[i]]
);
constraint forall(i in ENDS)(load[i] = 0);

% Precedenza Temporale Giornaliera (Andata < Ritorno)
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] < arrival[i + 2*N_USERS]
);

% ==========================================
% 6. OBIETTIVO E STRATEGIA DI RICERCA
% ==========================================

var float: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);

solve 
    :: seq_search([
        % STRATEGIA OTTIMIZZATA:
        % 1. first_fail su next: trova i colli di bottiglia (nodi difficili da collegare)
        % 2. indomain_split: taglia lo spazio di ricerca a metà (binario) invece di tentare valori a caso.
        int_search(next, first_fail, indomain_split, complete),
        int_search(vehicle, first_fail, indomain_min, complete),
        int_search(arrival, first_fail, indomain_min, complete)
    ])
    minimize total_dist;

output [
    "Distanza Totale: \(total_dist)\n" ++
    "Max Ride Time Rispettato: SI\n" ++
    "Ride Times Andata: \(ride_time_outbound)\n" ++
    "Ride Times Ritorno: \(ride_time_inbound)\n" ++
    "Percorsi (next): \(next)\n" ++
    "Veicoli: \(vehicle)\n"
];