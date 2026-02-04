include "globals.mzn";



% ==============================================================================

% 1. PARAMETRI DI INPUT

% ==============================================================================

int: N_LOCS = 5;

array[1..N_LOCS, 1..N_LOCS] of int: real_dist;

array[1..N_LOCS, 1..N_LOCS] of int: real_time;



int: K;          % Numero Veicoli (m nel paper)

int: N_USERS;    % Numero Utenti (n nel paper)

int: C;          % Capacità Veicolo (Q_k nel paper)



% --- Definizione Insiemi e Indici ---

% Mappatura del grafo G = (V, A) descritto nel paper [Sez 3.1]

int: N_TotalTrip = 4 * N_USERS;

int: N_EVENTS = N_TotalTrip + 2*K;



set of int: TotalTrip = 1..N_TotalTrip;

set of int: STARTS = N_TotalTrip+1 .. N_TotalTrip+K;   % Nodi 0 nel paper

set of int: ENDS = N_TotalTrip+K+1 .. N_TotalTrip+2*K; % Nodi 2n+1 nel paper

set of int: EVENTS = 1..N_EVENTS;



array[EVENTS] of int: node_location;

array[EVENTS] of int: early_time;    % e_i nel paper

array[EVENTS] of int: late_time;     % l_i nel paper

array[EVENTS] of int: demand;        % q_i nel paper

array[EVENTS] of int: service;       % d_i nel paper



% ==============================================================================

% 2. VARIABILI DECISIONALI

% ==============================================================================

% Nota: Il paper usa variabili binarie x_ij^k (3-index).

% Noi usiamo la formulazione "Successor" (next) ottimizzata per CP.

array[EVENTS] of var EVENTS: next;        % Definisce il percorso (equivalente a x_ij nel paper)

array[EVENTS] of var 1..K: vehicle;       % Assegnamento Veicolo (l'indice k nel paper)

array[EVENTS] of var 0..1440: arrival;    % u_i nel paper (Time of service)

array[EVENTS] of var 0..C: load;          % w_i nel paper (Load upon leaving)



% --- Variabili di Reporting (Per Eq. 8 del Paper) ---

array[1..N_USERS] of var int: ride_time_outbound; % r_i nel paper

array[1..N_USERS] of var int: ride_time_inbound;



% ==============================================================================

% 3. PRE-PROCESSING: ARC CONSISTENCY

% ==============================================================================

% [EXTRA - CP OPTIMIZATION]

% Questa sezione non esiste nel paper matematico. Serve a Gecode per tagliare

% domini impossibili prima di iniziare la ricerca.

function bool: is_feasible(int: i, int: j) =

    if i == j then false              

    elseif j in STARTS then false      

    elseif i in ENDS then false        

    else

        early_time[i] + service[i] + real_time[node_location[i], node_location[j]] <= late_time[j]

    endif;



constraint forall(i in TotalTrip union STARTS)(

    let {

        set of int: valid_successors = { j | j in EVENTS where is_feasible(i, j) }

        union (if i in STARTS then { i + K } else {} endif)

        union { j | j in ENDS }

    } in

    next[i] in valid_successors

);



% ==============================================================================

% 4. VINCOLI STRUTTURALI E ROUTING

% ==============================================================================



% [PAPER Eq. 2, 3, 4, 5] - Flusso e Visita Nodi

% Il paper usa sommatorie su x_ij per garantire che ogni nodo P e D sia visitato una volta.

% In CP, 'alldifferent' e la struttura a circuito garantiscono la stessa logica:

% - Ogni richiesta è servita esattamente una volta

% - I veicoli partono dal deposito e tornano al deposito

constraint alldifferent([next[i] | i in TotalTrip union STARTS]);



constraint forall(i in ENDS)(next[i] = i); % [EXTRA] Gestione tecnica nodi finali in CP



constraint forall(i in TotalTrip union STARTS)(

    not (next[i] in STARTS)

);



% [PAPER Eq. 2 e 4] - Assegnamento Veicolo Unico

% Garantisce che se il veicolo k visita i, allora visita anche il successivo j.

constraint forall(k in 1..K)(

    vehicle[N_TotalTrip + k] = k /\          

    vehicle[N_TotalTrip + K + k] = k        

);



constraint forall(i in TotalTrip union STARTS)(

    vehicle[next[i]] = vehicle[i]

);



% [PAPER Implicito in Eq. 2 e 4] - Coupling

% Pickup e Drop devono essere fatti dallo stesso veicolo (parte della definizione di richiesta).

constraint forall(i in 1..N_USERS)(

    vehicle[i] = vehicle[i + N_USERS] /\            

    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS]

);



% ==============================================================================

% 5. VINCOLI TEMPORALI E QUALITÀ DEL SERVIZIO

% ==============================================================================



% [PAPER Eq. 10] - Time Windows

% e_i <= u_i <= l_i

constraint forall(i in EVENTS)(

    arrival[i] >= early_time[i] /\

    arrival[i] <= late_time[i]

);



% [PAPER Eq. 6] - Time Consistency

% u_j >= u_i + d_i + t_ij

constraint forall(i in TotalTrip union STARTS)(

    arrival[next[i]] >= arrival[i] + service[i] +

        real_time[node_location[i], node_location[next[i]]]

);



% [PAPER Eq. 17] - Precedenza Pickup/Drop

% Il paper discute questo nel modello Ropke (Eq 17) o implicitamente nel ride time.

constraint forall(i in 1..N_USERS)(

    arrival[i + N_USERS] >= arrival[i] + service[i] + real_time[node_location[i], node_location[i+N_USERS]] /\

    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]

);



% [EXTRA - MODEL LOGIC] - Precedenza Andata < Ritorno

constraint forall(i in 1..N_USERS)(

    arrival[i + N_USERS] < arrival[i + 2*N_USERS]

);



% [PAPER Eq. 11] - Max Ride Time Constraint

% Il paper definisce: t_i,n+i <= r_i <= L

% Qui implementiamo L in modo dinamico (2 * tempo_reale + 30) invece che fisso,

% ma la struttura matematica del vincolo è identica all'Eq. 11.

constraint forall(i in 1..N_USERS)(

    % Andata

    arrival[i + N_USERS] <=

    arrival[i] + service[i] + (real_time[node_location[i], node_location[i+N_USERS]] * 2) + 30

    /\

    % Ritorno

    arrival[i + 3*N_USERS] <=

    arrival[i + 2*N_USERS] + service[i+2*N_USERS] + (real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]] * 2) + 30

);



% [PAPER Eq. 8] - Definizione Ride Time (r_i)

% r_i = u_n+i - (u_i + d_i)

constraint forall(i in 1..N_USERS)(

    ride_time_outbound[i] = arrival[i + N_USERS] - arrival[i] - service[i] /\

    ride_time_inbound[i] = arrival[i + 3*N_USERS] - arrival[i + 2*N_USERS] - service[i+2*N_USERS]

);



% Nota: Eq. 9 (Max Route Duration T_k) non è implementata poiché non richiesta dalle specifiche di progetto.



% ==============================================================================

% 6. CAPACITÀ E CARICO

% ==============================================================================



% [PAPER Eq. 7] - Load Consistency

% w_j >= w_i + q_j

constraint forall(k in STARTS)(load[k] = 0);

constraint forall(i in TotalTrip union STARTS)(

    load[next[i]] = load[i] + demand[next[i]]

);

constraint forall(i in ENDS)(load[i] = 0);



% [PAPER Eq. 12] - Capacity Limits

% 0 <= w_i <= Q_k (Gestito implicitamente dai domini della variabile load 0..C)



% ==============================================================================

% 7. SYMMETRY BREAKING

% ==============================================================================

% [EXTRA - CP OPTIMIZATION]

% Tecniche per ridurre lo spazio di ricerca su veicoli identici.



constraint forall(k in 1..K-1)(

    (next[N_TotalTrip + k] == N_TotalTrip + K + k) ->

    (next[N_TotalTrip + k+1] == N_TotalTrip + K + k+1)

);



constraint vehicle[1] = 1;



% ==============================================================================

% 8. OBIETTIVO E SOLVE

% ==============================================================================



% [PAPER Eq. 1] - Objective Function

% Minimize sum c_ij * x_ij

var float: total_dist = sum(i in TotalTrip union STARTS)(

    real_dist[node_location[i], node_location[next[i]]]

);



solve

    :: seq_search([

        % [EXTRA - SEARCH STRATEGY]

        % Strategia dom_w_deg per gestire i Plateau (utenti con destinazioni identiche)

        int_search(next, dom_w_deg, indomain_split, complete),

        int_search(vehicle, input_order, indomain_min, complete),

        int_search(arrival, first_fail, indomain_min, complete)

    ])

    :: restart_geometric(1.5, 500)

    minimize total_dist;



output [

    "Distanza Totale: \(total_dist)\n" ++

    "Ride Times Andata: \(ride_time_outbound)\n" ++

    "Ride Times Ritorno: \(ride_time_inbound)\n" ++

    "Percorsi (next): \(next)\n" ++

    "Veicoli: \(vehicle)\n" ++

    "Arrivi: \(arrival)\n"

];