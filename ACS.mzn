% ╔════════════════════════════════════════════════════════════════════════════╗
% ║                    AUTONOMOUS CAR SHARING - DARP MODEL                     ║
% ║                          (Dial-a-Ride Problem)                             ║
% ╠════════════════════════════════════════════════════════════════════════════╣
% ║  DESCRIZIONE:                                                              ║
% ║  Modello MiniZinc per il problema di car sharing autonomo a Parma.         ║
% ║  Ogni utente richiede: "Devo andare in X entro l'ora Y e resto Z ore".     ║
% ║  Il sistema deve:                                                          ║
% ║    1) Portare tutti a destinazione entro ±30min dall'orario richiesto      ║
% ║    2) Minimizzare la distanza totale percorsa dalla flotta                 ║
% ║                                                                            ║
% ║  APPROCCIO: Giant Tour con vincolo circuit()                               ║
% ║  - Tutti i veicoli sono concatenati in un unico circuito hamiltoniano      ║
% ║  - I "ponti virtuali" (END_k -> START_{k+1}) separano i tour               ║
% ║                                                                            ║
% ║  STRUTTURA EVENTI (per ogni utente i):                                     ║
% ║    - Evento i:           Pickup Andata    (casa -> destinazione)           ║
% ║    - Evento i+N_USERS:   Dropoff Andata   (arrivo a destinazione)          ║
% ║    - Evento i+2*N_USERS: Pickup Ritorno   (destinazione -> casa)           ║
% ║    - Evento i+3*N_USERS: Dropoff Ritorno  (arrivo a casa)                  ║
% ╚════════════════════════════════════════════════════════════════════════════╝

include "globals.mzn";

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 1: PARAMETRI DI INPUT ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Questi parametri vengono forniti dal file .dzn (data file)

% --- Topologia della Rete Stradale ---
% Numero di location nel grafo (es. Piazza Garibaldi, Stazione, Ospedale, etc.)
int: N_LOCS = 5; 

% Matrice delle distanze reali tra le location (in metri)
% real_dist[i,j] = distanza stradale da location i a location j
array[1..N_LOCS, 1..N_LOCS] of int: real_dist; 

% Matrice dei tempi di percorrenza tra le location (in minuti)
% Calcolati assumendo velocità media 20 km/h come da specifica
array[1..N_LOCS, 1..N_LOCS] of int: real_time;

% --- Parametri della Flotta ---
int: K;          % Numero di veicoli autonomi disponibili
int: C;          % Capacità massima di ogni veicolo (posti disponibili)

% --- Parametri degli Utenti ---
int: N_USERS;    % Numero totale di utenti/richieste da servire

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 2: DEFINIZIONE INSIEMI E INDICI ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Struttura del "Giant Tour": un unico circuito che concatena tutti i veicoli
%
%  [START_1] -> ... trip nodes ... -> [END_1] -+
%                                              |  (ponte virtuale)
%  [START_2] <- - - - - - - - - - - - - - - - -+
%       |
%       +-> ... trip nodes ... -> [END_2] -+
%                                          |  (ponte virtuale)
%  [START_3] <- - - - - - - - - - - - - - -+
%       |
%      ...
%       |
%  [END_K] -----> [START_1]  (chiude il circuito)

% Numero totale di eventi di viaggio (4 per utente: 2 pickup + 2 dropoff)
int: N_TotalTrip = 4 * N_USERS; 

% Numero totale di nodi nel grafo degli eventi
% = eventi di viaggio + nodi deposito (1 START + 1 END per veicolo)
int: N_EVENTS = N_TotalTrip + 2*K; 

% --- Definizione degli Insiemi ---

% TotalTrip: tutti gli eventi di pickup/dropoff degli utenti
% Indici 1..4*N_USERS organizzati come:
%   [1..N_USERS]:              Pickup Andata
%   [N_USERS+1..2*N_USERS]:    Dropoff Andata  
%   [2*N_USERS+1..3*N_USERS]:  Pickup Ritorno
%   [3*N_USERS+1..4*N_USERS]:  Dropoff Ritorno
set of int: TotalTrip = 1..N_TotalTrip; 

% STARTS: nodi deposito di partenza per ogni veicolo
% START del veicolo k è all'indice (N_TotalTrip + k)
set of int: STARTS = N_TotalTrip+1 .. N_TotalTrip+K;   

% ENDS: nodi deposito di arrivo per ogni veicolo
% END del veicolo k è all'indice (N_TotalTrip + K + k)
set of int: ENDS = N_TotalTrip+K+1 .. N_TotalTrip+2*K; 

% EVENTS: insieme di tutti i nodi del grafo
set of int: EVENTS = 1..N_EVENTS; 

% --- Array di Attributi degli Eventi ---
% Questi array sono popolati dal file .dzn

% Posizione geografica di ogni evento (indice in 1..N_LOCS)
% I depositi sono tutti a Piazza Garibaldi (location 1)
array[EVENTS] of int: node_location; 

% Finestra temporale: tempo minimo di arrivo (in minuti dalla mezzanotte)
array[EVENTS] of int: early_time;   

% Finestra temporale: tempo massimo di arrivo (in minuti dalla mezzanotte)
array[EVENTS] of int: late_time;    

% Variazione del carico: +1 per pickup, -1 per dropoff, 0 per depositi
array[EVENTS] of int: demand;       

% Tempo di servizio in ogni nodo (es. tempo per salire/scendere dal veicolo)
array[EVENTS] of int: service;      

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 3: VARIABILI DECISIONALI ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Queste sono le variabili che il solver deve determinare

% --- Routing: next[i] indica quale nodo viene visitato dopo il nodo i ---
% Forma un circuito hamiltoniano che attraversa tutti i nodi esattamente una volta
array[EVENTS] of var EVENTS: next;        

% --- Assegnamento: vehicle[i] indica quale veicolo serve il nodo i ---
% Valore in 1..K
array[EVENTS] of var 1..K: vehicle;       

% --- Scheduling: arrival[i] indica a che minuto il veicolo arriva al nodo i ---
% Range 0..1440 (minuti in un giorno: 00:00 = 0, 23:59 = 1439)
array[EVENTS] of var 0..1440: arrival;    

% --- Capacità: load[i] indica quanti passeggeri sono a bordo al nodo i ---
% Deve sempre rispettare 0 <= load[i] <= C
array[EVENTS] of var 0..C: load;          

% --- Variabili Ausiliarie per il Reporting ---
% Tempo effettivo di viaggio per ogni utente (andata e ritorno)
array[1..N_USERS] of var int: ride_time_outbound; 
array[1..N_USERS] of var int: ride_time_inbound;

% --- Metriche Aggiuntive per Analisi ---
% Numero di veicoli effettivamente utilizzati (per analisi efficienza flotta)
var 1..K: vehicles_used;

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 4: PRE-PROCESSING E RIDUZIONE DEL DOMINIO ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Eliminiamo a priori gli archi impossibili per accelerare la ricerca

% Funzione che determina se un arco (i,j) è temporalmente fattibile
% Un arco è fattibile se, partendo da i al suo early_time, si può arrivare
% a j entro il suo late_time, considerando tempo di servizio e viaggio
function bool: is_feasible(int: i, int: j) =
    if i == j then 
        false                   % Nessun self-loop
    elseif j in STARTS then 
        false                   % Non si può andare a uno START (solo gli END ci vanno)
    elseif i in ENDS then 
        false                   % Gli END hanno successori fissati (ponti virtuali)
    else
        % Verifica fattibilità temporale
        early_time[i] + service[i] + real_time[node_location[i], node_location[j]] <= late_time[j]
    endif;

% Vincolo: il successore di ogni nodo deve essere tra quelli fattibili
% Nota: permettiamo sempre di andare agli ENDS (il vincolo vehicle filtrerà)
constraint forall(i in TotalTrip union STARTS)(
    let {
        set of int: valid_successors = 
            { j | j in EVENTS where is_feasible(i, j) } 
            union { j | j in ENDS }  % Gli ENDS sono sempre candidati
    } in 
    next[i] in valid_successors
);

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 5: VINCOLI DI ROUTING - GIANT TOUR ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Il "Giant Tour" concatena tutti i veicoli in un unico circuito hamiltoniano

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 5.1: STRUTTURA A CIRCUITO UNICO                                     │
% │ Il vincolo circuit() garantisce che next[] formi un ciclo hamiltoniano      │
% │ che visita ogni nodo esattamente una volta.                                 │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint circuit(next);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 5.2: PONTI VIRTUALI TRA VEICOLI                                     │
% │ Colleghiamo END del veicolo k allo START del veicolo k+1.                   │
% │ Questi archi hanno costo 0 e permettono il "reset" del tempo e carico.      │
% │                                                                             │
% │ Esempio con K=3 veicoli:                                                    │
% │   END_1 -> START_2  (ponte 1)                                               │
% │   END_2 -> START_3  (ponte 2)                                               │
% │   END_3 -> START_1  (chiude il circuito)                                    │
% └─────────────────────────────────────────────────────────────────────────────┘

% Ponti intermedi: END_k -> START_{k+1} per k = 1..K-1
constraint forall(k in 1..K-1)(
    next[N_TotalTrip + K + k] = N_TotalTrip + k + 1
);

% Chiusura del circuito: END dell'ultimo veicolo -> START del primo
constraint next[N_TotalTrip + 2*K] = N_TotalTrip + 1;

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 5.3: ASSEGNAMENTO FISSO DEI DEPOSITI                                │
% │ Ogni veicolo k è assegnato ai propri nodi START_k e END_k.                  │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\          % START_k appartiene al veicolo k
    vehicle[N_TotalTrip + K + k] = k         % END_k appartiene al veicolo k
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 5.4: COERENZA DEL VEICOLO LUNGO IL PERCORSO                         │
% │ Se non siamo su un END (ponte virtuale), il successore deve essere          │
% │ servito dallo stesso veicolo. Sui ponti il veicolo cambia.                  │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in EVENTS)(
    if not (i in ENDS) then
        vehicle[next[i]] = vehicle[i]   % Stesso veicolo
    else
        true    % Su END, il successore (START del prossimo veicolo) cambia veicolo
    endif
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 5.5: COUPLING - PICKUP E DROPOFF STESSO VEICOLO                     │
% │ Per ogni utente, il pickup e il dropoff (sia andata che ritorno)            │
% │ devono essere serviti dallo stesso veicolo.                                 │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in 1..N_USERS)(
    % Andata: pickup i e dropoff i+N_USERS sullo stesso veicolo
    vehicle[i] = vehicle[i + N_USERS] /\    
    % Ritorno: pickup i+2*N_USERS e dropoff i+3*N_USERS sullo stesso veicolo        
    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS] 
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 5.6: NESSUN ARCO VERSO START (eccetto dai ponti)                    │
% │ Gli START sono raggiungibili solo tramite i ponti virtuali dagli END.       │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in TotalTrip union STARTS)(
    not (next[i] in STARTS)
);

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 6: VINCOLI RIDONDANTI PER PROPAGAZIONE ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Questi vincoli sono logicamente implicati ma aiutano il solver a potare prima

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 6.1: LOWER BOUND SULLA DISTANZA TOTALE                              │
% │ La distanza minima possibile è la somma delle distanze dirette              │
% │ pickup->dropoff per ogni viaggio. Questo bound aiuta nella ricerca.         │
% └─────────────────────────────────────────────────────────────────────────────┘
var int: total_dist_lb = sum(i in 1..N_USERS)(
    real_dist[node_location[i], node_location[i+N_USERS]] +
    real_dist[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 6.2: UPPER BOUND SUL NUMERO DI PASSEGGERI CONTEMPORANEI             │
% │ In qualsiasi istante, il numero totale di passeggeri a bordo di tutti       │
% │ i veicoli non può superare K * C.                                           │
% │ NOTA: Questo vincolo può essere costoso. Campionare solo alcuni istanti.    │
% └─────────────────────────────────────────────────────────────────────────────┘
% Campionamento ogni 60 minuti per ridurre overhead computazionale
constraint forall(t in 0..24)(
    let { int: time_point = t * 60 } in
    sum(i in 1..N_USERS)(
        bool2int(arrival[i] <= time_point /\ arrival[i+N_USERS] > time_point)
    ) <= K * C
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 6.3: BOUND SULL'OBIETTIVO                                           │
% │ La distanza totale deve essere almeno il lower bound calcolato.             │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint total_dist >= total_dist_lb;

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 7: VINCOLI TEMPORALI ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 7.1: TIME WINDOWS                                                   │
% │ Ogni evento deve essere servito entro la sua finestra temporale.            │
% │ La finestra è [early_time, late_time] dove:                                 │
% │   - early_time = orario richiesto - 30 minuti (come da specifica)           │
% │   - late_time = orario richiesto + 30 minuti                                │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 7.2: CONSISTENZA TEMPORALE CON RESET AI DEPOSITI                    │
% │ Per archi normali: propaga il tempo (arrivo + servizio + viaggio)           │
% │ Per ponti virtuali (END -> START): reset del tempo (nuovo veicolo)          │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in EVENTS)(
    if i in ENDS then
        % PONTE VIRTUALE: Il nuovo veicolo riparte quando vuole
        arrival[next[i]] >= early_time[next[i]]
    else
        % ARCO NORMALE: Tempo di arrivo al successore
        arrival[next[i]] >= arrival[i] + service[i] + 
                            real_time[node_location[i], node_location[next[i]]]
    endif
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 7.3: PRECEDENZE PICKUP -> DROPOFF                                   │
% │ Per ogni utente, il dropoff deve avvenire dopo il pickup.                   │
% │ Tempo minimo = tempo di viaggio diretto tra le due location.                │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in 1..N_USERS)(
    % Andata: dropoff dopo pickup + viaggio
    arrival[i + N_USERS] >= arrival[i] + service[i] + 
                            real_time[node_location[i], node_location[i+N_USERS]] /\ 
    % Ritorno: dropoff dopo pickup + viaggio
    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + 
                              real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 7.4: PRECEDENZA ANDATA-RITORNO                                      │
% │ L'utente deve arrivare a destinazione (dropoff andata) prima di poter       │
% │ essere ripreso (pickup ritorno). Serve il tempo minimo di permanenza Z.     │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] < arrival[i + 2*N_USERS]
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 7.5: MAXIMUM RIDE TIME                                              │
% │ Limite sul tempo massimo che un utente può passare in auto.                 │
% │ Formula: max_ride_time = 2 * tempo_diretto + 30 minuti                      │
% │ Questo garantisce qualità del servizio evitando giri troppo lunghi.         │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in 1..N_USERS)(
    % Limite andata
    arrival[i + N_USERS] <= 
        arrival[i] + service[i] + 
        (real_time[node_location[i], node_location[i+N_USERS]] * 2) + 30 
    /\
    % Limite ritorno
    arrival[i + 3*N_USERS] <= 
        arrival[i + 2*N_USERS] + service[i+2*N_USERS] + 
        (real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]] * 2) + 30
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 7.6: CALCOLO RIDE TIME PER REPORTING                                │
% │ Tempo effettivo trascorso in veicolo (per output e analisi).                │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in 1..N_USERS)(
    ride_time_outbound[i] = arrival[i + N_USERS] - arrival[i] - service[i] /\
    ride_time_inbound[i] = arrival[i + 3*N_USERS] - arrival[i + 2*N_USERS] - service[i+2*N_USERS]
);

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 8: VINCOLI DI CAPACITÀ E CARICO ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 8.1: CARICO INIZIALE NULLO                                          │
% │ Ogni veicolo parte dal deposito vuoto.                                      │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(k in STARTS)(
    load[k] = 0
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 8.2: PROPAGAZIONE DEL CARICO CON RESET                              │
% │ Il carico si accumula lungo il percorso (demand = +1 pickup, -1 dropoff)    │
% │ Sui ponti virtuali (cambio veicolo) il carico si resetta a 0.               │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(i in EVENTS)(
    if i in ENDS then
        % CAMBIO VEICOLO: Il nuovo veicolo parte vuoto
        load[next[i]] = 0 
    else
        % STESSO VEICOLO: Accumula/decrementa il carico
        load[next[i]] = load[i] + demand[next[i]]
    endif
);

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 9: SYMMETRY BREAKING ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Elimina soluzioni simmetriche per ridurre lo spazio di ricerca

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 9.1: ORDINAMENTO DEI VEICOLI PER PRIMO SERVIZIO                     │
% │ Il veicolo k serve il suo primo utente prima del veicolo k+1.               │
% │ Rompe la simmetria dovuta all'intercambiabilità dei veicoli identici.       │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(k in 1..K-1)(
    let {
        % Tempo del primo pickup servito dal veicolo k
        var int: first_pickup_k = min(i in 1..N_USERS where vehicle[i] = k)(arrival[i]),
        % Tempo del primo pickup servito dal veicolo k+1
        var int: first_pickup_k1 = min(i in 1..N_USERS where vehicle[i] = k+1)(arrival[i])
    } in first_pickup_k <= first_pickup_k1
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 9.2: VEICOLI NON UTILIZZATI IN FONDO                                │
% │ Se il veicolo k non serve nessuno (va direttamente da START a END),         │
% │ allora tutti i veicoli k+1, k+2, ... devono essere anch'essi inutilizzati.  │
% │ Questo evita buchi nella numerazione dei veicoli attivi.                    │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint forall(k in 1..K)(
    (next[N_TotalTrip + k] = N_TotalTrip + K + k) -> 
    forall(k2 in k+1..K)(next[N_TotalTrip + k2] = N_TotalTrip + K + k2)
);

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ VINCOLO 9.3: CALCOLO VEICOLI EFFETTIVAMENTE UTILIZZATI                      │
% │ Un veicolo è utilizzato se non va direttamente da START a END.              │
% └─────────────────────────────────────────────────────────────────────────────┘
constraint vehicles_used = sum(k in 1..K)(
    bool2int(next[N_TotalTrip + k] != N_TotalTrip + K + k)
);

% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 10: FUNZIONE OBIETTIVO ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════

% ┌─────────────────────────────────────────────────────────────────────────────┐
% │ OBIETTIVO: MINIMIZZARE LA DISTANZA TOTALE PERCORSA                          │
% │ Somma delle distanze di tutti gli archi utilizzati nel routing.             │
% │ Gli archi dei ponti virtuali (END -> START) hanno distanza 0 (stesso hub).  │
% └─────────────────────────────────────────────────────────────────────────────┘
var int: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);

% ══════════════════════════════════════════════════════════════════════════════
% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 11: STRATEGIA DI RICERCA "TURBO" (PER GRANDI ISTANZE) ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════

solve 
    :: seq_search([
        % 1. ROUTING INTELLIGENTE (dom_w_deg)
        % Invece di 'first_fail', usiamo 'dom_w_deg'.
        % Questa euristica "impara" dai fallimenti passati e attacca i nodi 
        % che causano più conflitti. È molto più potente per istanze grandi.
        int_search(next, dom_w_deg, indomain_split, complete),
        
        % 2. SCHEDULING
        % Qui va bene first_fail perché i tempi sono molto vincolati
        int_search(arrival, first_fail, indomain_min, complete),
        
        % 3. CLUSTERING
        int_search(vehicle, input_order, indomain_min, complete)
    ])
    % RESTART GEOMETRICO
    % Invece di luby(250) che è troppo frequente, usiamo geometrico.
    % Parte con 250 fail, poi aumenta il limite del 50% ogni volta (scale 1.5).
    % Questo permette al solver di andare "in profondità" quando serve.
    :: restart_geometric(1.5, 250) 
    minimize total_dist;
% ══════════════════════════════════════════════════════════════════════════════
% ▓▓▓ SEZIONE 12: OUTPUT ▓▓▓
% ══════════════════════════════════════════════════════════════════════════════
% Formattazione dei risultati per analisi e debug

output [
    "╔══════════════════════════════════════════════════════════════════════════╗\n",
    "║              RISULTATI DARP - AUTONOMOUS CAR SHARING                     ║\n",
    "╠══════════════════════════════════════════════════════════════════════════╣\n",
    "║  Distanza Totale: " ++ format_justify_string(-10, show(total_dist)) ++ 
        " metri                                   ║\n",
    "║  Veicoli Utilizzati: " ++ show(vehicles_used) ++ " su " ++ show(K) ++ 
        "                                            ║\n",
    "╚══════════════════════════════════════════════════════════════════════════╝\n\n",
    
    "┌──────────────────────────────────────────────────────────────────────────┐\n",
    "│                          DETTAGLIO UTENTI                                │\n",
    "└──────────────────────────────────────────────────────────────────────────┘\n"
] ++
[
    "┌─ Utente " ++ show(i) ++ " ─────────────────────────────────────────────────\n" ++
    "│  Veicolo assegnato: " ++ show(vehicle[i]) ++ "\n" ++
    "│  ANDATA:\n" ++
    "│    • Pickup:  " ++ show(arrival[i]) ++ " min (ore " ++ 
        show(arrival[i] div 60) ++ ":" ++ show(arrival[i] mod 60) ++ ")\n" ++
    "│    • Dropoff: " ++ show(arrival[i+N_USERS]) ++ " min (ore " ++ 
        show(arrival[i+N_USERS] div 60) ++ ":" ++ show(arrival[i+N_USERS] mod 60) ++ ")\n" ++
    "│    • Tempo in auto: " ++ show(ride_time_outbound[i]) ++ " minuti\n" ++
    "│  RITORNO:\n" ++
    "│    • Pickup:  " ++ show(arrival[i+2*N_USERS]) ++ " min (ore " ++ 
        show(arrival[i+2*N_USERS] div 60) ++ ":" ++ show(arrival[i+2*N_USERS] mod 60) ++ ")\n" ++
    "│    • Dropoff: " ++ show(arrival[i+3*N_USERS]) ++ " min (ore " ++ 
        show(arrival[i+3*N_USERS] div 60) ++ ":" ++ show(arrival[i+3*N_USERS] mod 60) ++ ")\n" ++
    "│    • Tempo in auto: " ++ show(ride_time_inbound[i]) ++ " minuti\n" ++
    "└────────────────────────────────────────────────────────────────────────\n"
    | i in 1..N_USERS
] ++
[
    "\n┌──────────────────────────────────────────────────────────────────────────┐\n",
    "│                    DATI TECNICI (Per Parser/Debug)                       │\n",
    "└──────────────────────────────────────────────────────────────────────────┘\n",
    "next = " ++ show(next) ++ ";\n",
    "arrival = " ++ show(arrival) ++ ";\n",
    "vehicle = " ++ show(vehicle) ++ ";\n",
    "load = " ++ show(load) ++ ";\n",
    "total_dist = " ++ show(total_dist) ++ ";\n",
    "vehicles_used = " ++ show(vehicles_used) ++ ";\n"
];