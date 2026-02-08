include "globals.mzn";


% ==============================================================================
% 1. PARAMETRI DI INPUT
% ==============================================================================
int: N_LOCS =10; 
array[1..N_LOCS, 1..N_LOCS] of int: real_dist; 
array[1..N_LOCS, 1..N_LOCS] of int: real_time;

int: K;          % Numero Veicoli
int: N_USERS;    % Numero Utenti
int: C;          % Capacità Veicolo

% --- Definizione Insiemi e Indici ---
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

% ==============================================================================
% 2. VARIABILI DECISIONALI
% ==============================================================================
array[EVENTS] of var EVENTS: next;        
array[EVENTS] of var 1..K: vehicle;       
array[EVENTS] of var 0..1440: arrival;    
array[EVENTS] of var 0..C: load;          

array[1..N_USERS] of var int: ride_time_outbound; 
array[1..N_USERS] of var int: ride_time_inbound;

% ==============================================================================
% 3. PRE-PROCESSING
% ==============================================================================
function bool: is_feasible(int: i, int: j) =
    if i == j then false               
    elseif j in STARTS then false
    elseif i in ENDS then false
    else
        let {
            % Tempo minimo di arrivo a J partendo "il prima possibile" da I
            int: travel_time = real_time[node_location[i], node_location[j]];
            int: arrival_at_j = early_time[i] + service[i] + travel_time;
        } in
        % 1. Controllo base: Arrivo a J in tempo?
        arrival_at_j <= late_time[j] 
        /\
        % 2. LOOK-AHEAD: Se J è un Pickup, ho tempo poi di andare al suo Dropoff?
        if j <= N_USERS then 
            let {
                int: dest_travel = real_time[node_location[j], node_location[j+N_USERS]];
                int: dest_arrival = max(arrival_at_j, early_time[j]) + service[j] + dest_travel;
            } in
            dest_arrival <= late_time[j+N_USERS]
        else 
            true 
        endif
    endif;

constraint forall(i in TotalTrip union STARTS)(
    let {
        % Nota: permettiamo di andare agli ENDS, sarà il vincolo vehicle a filtrare quello giusto
        set of int: valid_successors = { j | j in EVENTS where is_feasible(i, j) } 
        union { j | j in ENDS } 
    } in 
    next[i] in valid_successors
);

% ==============================================================================
% 4. ROUTING GIANT TOUR (MODIFICATO)
% ==============================================================================

% [NUOVO] 1. Struttura a Circuito Unico
constraint circuit(next);

% [NUOVO] 2. Ponti tra i veicoli (Link Virtuali)
% La fine del veicolo k punta all'inizio del veicolo k+1
constraint forall(k in 1..K-1)(
    next[N_TotalTrip + K + k] = N_TotalTrip + k + 1
);
% Chiudi il cerchio: Fine ultimo veicolo -> Inizio primo veicolo
constraint next[N_TotalTrip + 2*K] = N_TotalTrip + 1;

% 3. Assegnamento Veicoli ai Depositi (Fisso)
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\          
    vehicle[N_TotalTrip + K + k] = k         
);

% [MODIFICATO] 4. Coerenza Veicolo lungo il percorso
% Se non sono alla fine del viaggio, il mio successore deve essere sullo stesso veicolo.
constraint forall(i in EVENTS)(
    if not (i in ENDS) then
        vehicle[next[i]] = vehicle[i]
    else
        true % Se sono su END, il successore cambia veicolo (gestito dai ponti sopra)
    endif
);

% 5. Coupling (Pickup e Drop sullo stesso veicolo)
constraint forall(i in 1..N_USERS)(
    vehicle[i] = vehicle[i + N_USERS] /\            
    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS] 
);

constraint forall(i in TotalTrip union STARTS)(
    not (next[i] in STARTS)
);

% ==============================================================================
% 5. VINCOLI TEMPORALI (MODIFICATO CON RESET)
% ==============================================================================

% Time Windows base
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% [MODIFICATO] Time Consistency con RESET ai depositi
constraint forall(i in EVENTS)(
    if i in ENDS then
        % STO CAMBIANDO VEICOLO (Ponte Virtuale)
        % Non propago il tempo precedente. Il nuovo veicolo riparte quando vuole (>= early_time)
        arrival[next[i]] >= early_time[next[i]]
    else
        % STESSO VEICOLO: Propago il tempo normalmente
        arrival[next[i]] >= arrival[i] + service[i] + real_time[node_location[i], node_location[next[i]]]
    endif
);

% Precedenze e Ride Time (Invariati rispetto al tuo codice)
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] >= arrival[i] + service[i] + real_time[node_location[i], node_location[i+N_USERS]] /\ 
    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]
);

constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] < arrival[i + 2*N_USERS]
);

% Max Ride Time Dinamico
constraint forall(i in 1..N_USERS)(
    % Andata
    arrival[i + N_USERS] <= 
    arrival[i] + service[i] + (real_time[node_location[i], node_location[i+N_USERS]] * 2) + 30 
    /\
    % Ritorno
    arrival[i + 3*N_USERS] <= 
    arrival[i + 2*N_USERS] + service[i+2*N_USERS] + (real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]] * 2) + 30
);

% Reporting
constraint forall(i in 1..N_USERS)(
    ride_time_outbound[i] = arrival[i + N_USERS] - arrival[i] - service[i] /\
    ride_time_inbound[i] = arrival[i + 3*N_USERS] - arrival[i + 2*N_USERS] - service[i+2*N_USERS]
);

% ==============================================================================
% 6. CAPACITÀ E CARICO (MODIFICATO CON RESET)
% ==============================================================================

constraint forall(k in STARTS)(load[k] = 0);

% [MODIFICATO] Load Consistency con RESET
constraint forall(i in EVENTS)(
    if i in ENDS then
        % STO CAMBIANDO VEICOLO: Il nuovo veicolo parte vuoto
        load[next[i]] = 0 
    else
        % STESSO VEICOLO: Accumulo carico
        load[next[i]] = load[i] + demand[next[i]]
    endif
);


% ==============================================================================
% 7. SYMMETRY BREAKING
% ==============================================================================
% Nota: Col Giant Tour, l'ordine dei veicoli è già fissato dalla struttura (1->2->3...)
% Quindi molte simmetrie sono già rotte strutturalmente. 
% Manteniamo vehicle[1]=1 per sicurezza se le richieste sono identiche.

constraint vehicle[1] = 1;

constraint value_precede_chain([i | i in 1..K], [vehicle[i] | i in TotalTrip]);
% ==============================================================================
% 8. OBIETTIVO E SOLVE
% ==============================================================================

var int: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);

solve 
    :: seq_search([
        % 1. PRIORITÀ ASSOLUTA A 'NEXT'
        % 'first_fail': prova prima i nodi che hanno meno destinazioni possibili (quelli con time windows strette)
        % 'indomain_split': taglia il dominio a metà invece di provare valore per valore (velocizza l'esplorazione)
        int_search(next, first_fail,indomain_min, complete),
        
        % 2. POI FISSA I TEMPI (per potare rami impossibili temporalmente)
        int_search(arrival, first_fail, indomain_min, complete),
        
        % 3. I VEICOLI SONO SOLO UNA CONSEGUENZA
        % Non serve nemmeno cercarli attivamente, verranno fissati dai vincoli sopra
        int_search(vehicle, input_order, indomain_min, complete)
    ])
:: restart_luby(500)
    minimize total_dist;

output [
    "==========================================================\n",
    "RISULTATI DARP (GIANT TOUR)\n",
    "==========================================================\n",
    "Distanza Totale: " ++ show(total_dist) ++ "m\n\n",
    
    "--- DETTAGLIO UTENTI ---\n"
] ++
[ 
    "Utente " ++ show(i) ++ ":\n" ++
    "  Veicolo: " ++ show(vehicle[i]) ++ "\n" ++
    "  ANDATA : Pick " ++ show(arrival[i]) ++ " -> Drop " ++ show(arrival[i+N_USERS]) ++ 
    " (Ride: " ++ show(ride_time_outbound[i]) ++ " min)\n" ++
    "  RITORNO: Pick " ++ show(arrival[i+2*N_USERS]) ++ " -> Drop " ++ show(arrival[i+3*N_USERS]) ++ 
    " (Ride: " ++ show(ride_time_inbound[i]) ++ " min)\n"
    | i in 1..N_USERS
] ++
[
    "\n--- DATI TECNICI (Per Parser) ---\n",
    "next = " ++ show(next) ++ ";\n",
    "arrival = " ++ show(arrival) ++ ";\n",
    "vehicle = " ++ show(vehicle) ++ ";\n",
    "load = " ++ show(load) ++ ";\n"
];