include "globals.mzn";

% ==============================================================================
% 1. PARAMETRI DI INPUT (Acquisizione Dati)
% ==============================================================================
% Questi parametri vengono popolati automaticamente leggendo il file .dzn associato.

int: K;          % Numero di veicoli disponibili nella flotta.
int: N_USERS;    % Numero di utenti che richiedono il servizio.
int: C;          % Capacità massima passeggeri per ogni veicolo (es. 4).

% --- DATI TOPOLOGICI (Mappa Reale) ---
% Matrici di distanza e tempo tra gli 11 punti di interesse di Parma (Hub, Stazione, ecc.)
% I valori sono interi per efficienza computazionale (metri e minuti).
array[1..11, 1..11] of int: real_dist;
array[1..11, 1..11] of int: real_time;


% ==============================================================================
% 2. DEFINIZIONE DEL GRAFO LOGICO (Eventi)
% ==============================================================================
% Il problema non è modellato sui nodi fisici (che sono statici), ma su "Eventi" dinamici.
% Ogni richiesta utente genera 4 eventi distinti che devono essere schedulati.

int: N_TotalTrip = 4 * N_USERS;    % Totale task utenti (Pickup/Drop Andata + Pickup/Drop Ritorno)
int: N_EVENTS = N_TotalTrip + 2*K; % Totale nodi nel grafo (Task Utenti + Start/End per ogni veicolo)

% Definizione dei Set (Insiemi) per facilitare la scrittura dei vincoli
set of int: TotalTrip = 1..N_TotalTrip;                % Range degli eventi operativi (Pickup/Drop)
set of int: STARTS    = N_TotalTrip+1 .. N_TotalTrip+K;  % Range dei nodi di Partenza (Deposito)
set of int: ENDS      = N_TotalTrip+K+1 .. N_TotalTrip+2*K; % Range dei nodi di Arrivo (Deposito)
set of int: EVENTS    = 1..N_EVENTS;                   % Insieme completo di tutti i nodi

% --- PROPRIETÀ DI OGNI EVENTO ---
array[EVENTS] of int: node_location; % Quale luogo fisico (1..11) corrisponde a questo evento?
array[EVENTS] of int: early_time;    % Time Window: Orario minimo di inizio (Earliest Start Time)
array[EVENTS] of int: late_time;     % Time Window: Orario massimo di fine (Latest Arrival Time)
array[EVENTS] of int: demand;        % Variazione carico: +1 (Pickup), -1 (Drop), 0 (Depositi)
array[EVENTS] of int: service;       % Tempo di servizio necessario (es. tempo per salire/scendere)


% ==============================================================================
% 3. VARIABILI DECISIONALI (Il Cuore del Solver)
% ==============================================================================
% Queste sono le incognite che il solver (Gecode) deve determinare.

% 1. ROUTING: Chi viene dopo di me? Definisce la sequenza del percorso.
array[EVENTS] of var EVENTS: next;

% 2. PREDECESSORI (Channeling): Chi viene PRIMA di me? 
%    Necessaria per la "Doppia Vista" (Inverse Constraint) che potenzia la propagazione.
array[EVENTS] of var EVENTS: prev; 

% 3. ASSEGNAMENTO: Quale veicolo (1..K) si fa carico di questo evento?
array[EVENTS] of var 1..K: vehicle; 

% 4. SCHEDULING: A che ora esatta (minuti da inizio giornata) arrivo all'evento?
array[EVENTS] of var 0..1440: arrival; 

% 5. CAPACITÀ: Quante persone ci sono a bordo quando arrivo all'evento?
array[EVENTS] of var 0..C: load; 


% ==============================================================================
% 4. VINCOLI DEL MODELLO (Constraint Programming)
% ==============================================================================

% ------------------------------------------------------------------------------
% A. VINCOLI DI STRUTTURA DEL PERCORSO (Circuiti)
% ------------------------------------------------------------------------------

% VINCOLO 1: Unicità del successore (Alldifferent)
% Ogni task e ogni punto di partenza deve avere un successore distinto.
% Escludiamo gli ENDS da qui perché la loro gestione è specifica (vedi sotto).
constraint alldifferent([next[i] | i in TotalTrip union STARTS]);

% VINCOLO 2: Chiusura del Circuito (Closed Loop)
% Invece di far morire il percorso nel nodo END (vicolo cieco), lo facciamo tornare allo START.
% Start -> Task A -> Task B -> End -> Start
% Questo crea un anello perfetto che permette di usare il potente vincolo 'inverse'.
constraint forall(k in 1..K)(
    next[N_TotalTrip + K + k] = N_TotalTrip + k
);

% VINCOLO 3: Coerenza dei flussi
% Nessun evento operativo può puntare a uno Start (non si può rientrare nel deposito di partenza).
constraint forall(i in TotalTrip union STARTS)(
    not (next[i] in STARTS)
);

% VINCOLO 4: Channeling Bidirezionale (Inverse)
% Collega matematicamente 'next' e 'prev'. 
% Se il solver decide next[A]=B, forza automaticamente prev[B]=A.
% Permette di propagare i vincoli sia in avanti che all'indietro ("Doppia Vista").
%Se conviene servire A prima di B, allora B deve essere servito dopo A.
constraint inverse(next, prev);


% ------------------------------------------------------------------------------
% B. VINCOLI DI ASSEGNAMENTO VEICOLI
% ------------------------------------------------------------------------------

% VINCOLO 5: Ancoraggio ai Depositi
% I nodi Start k ed End k devono appartenere tassativamente al veicolo k.
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\          % Start k è del veicolo k
    vehicle[N_TotalTrip + K + k] = k         % End k è del veicolo k
);

% VINCOLO 6: Propagazione del Veicolo
% Se vado dal nodo i al nodo next[i], sto usando lo stesso veicolo.
constraint forall(i in TotalTrip union STARTS)(
    vehicle[next[i]] = vehicle[i]
);

% VINCOLO 7: Continuità del Servizio (Coupling)
% L'utente deve essere servito dallo stesso veicolo per l'intera tratta (Pickup -> Drop).
% Non è permesso scaricare l'utente a metà strada per farlo prendere da un'altra auto.
constraint forall(i in 1..N_USERS)(
    vehicle[i] = vehicle[i + N_USERS] /\           % Stesso veicolo per Andata
    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS] % Stesso veicolo per Ritorno
);


% ------------------------------------------------------------------------------
% C. VINCOLI TEMPORALI (Time Windows)
% ------------------------------------------------------------------------------

% VINCOLO 8: Rispetto delle Finestre Temporali
% L'arrivo deve avvenire tassativamente tra early_time e late_time.
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% VINCOLO 9: Propagazione del Tempo (Time Continuity)
% Il tempo di arrivo al prossimo nodo è >= Tempo Arrivo Attuale + Servizio + Viaggio Reale.
% Usiamo la matrice real_time per ottenere i tempi di guida effettivi tra i luoghi fisici.
constraint forall(i in TotalTrip union STARTS)(
    arrival[next[i]] >= arrival[i] + service[i] + 
        real_time[node_location[i], node_location[next[i]]]
);

% VINCOLO 10: Precedenze Logiche Intra-Viaggio
% Il Pickup deve sempre avvenire PRIMA del Drop (ovviamente).
% Aggiungiamo il tempo di viaggio tra i due per rafforzare il vincolo.
constraint forall(i in 1..N_USERS)(
    % Andata: Pickup -> Drop
    arrival[i + N_USERS] >= arrival[i] + service[i] + real_time[node_location[i], node_location[i+N_USERS]] /\ 
    % Ritorno: Pickup -> Drop
    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]
);

% VINCOLO 11: Sequenzialità Andata-Ritorno
% Il viaggio di ritorno non può iniziare prima che l'utente sia arrivato all'andata.
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] < arrival[i + 2*N_USERS]
);


% ------------------------------------------------------------------------------
% D. VINCOLI DI CAPACITÀ
% ------------------------------------------------------------------------------

% VINCOLO 12: Gestione del Carico Passeggeri
% I veicoli partono vuoti, aggiornano il carico a ogni stop (+1 o -1), e tornano vuoti.
constraint forall(k in STARTS)(load[k] = 0);

constraint forall(i in TotalTrip union STARTS)(
    load[next[i]] = load[i] + demand[next[i]]
);

constraint forall(i in ENDS)(load[i] = 0);


% ------------------------------------------------------------------------------
% G. OTTIMIZZAZIONE AVANZATA (Pre-processing)
% ------------------------------------------------------------------------------

% VINCOLO 13: Filtraggio Archi Impossibili (Best Case Scenario)
% Questo vincolo statico (calcolato prima della ricerca) elimina archi non validi.
% LOGICA: "Se anche partendo nel momento più favorevole possibile (early_time) 
% arrivo comunque tardi (dopo late_time), allora l'arco è impossibile."
constraint forall(i in TotalTrip union STARTS, j in TotalTrip union ENDS where i != j)(
    if early_time[i] + service[i] + real_time[node_location[i], node_location[j]] > late_time[j] then
        next[i] != j  % Rimuove j dal dominio di next[i]
    endif
);

% --- K. SYMMETRY BREAKING (Gestione Veicoli Identici) ---
%Evitiamo soluzioni ridondanti dovute a veicoli indistinguibili.
% OBIETTIVO: Evitare che il solver perda tempo a scambiare tra loro auto vuote.
% REGOLA: "Le auto vanno riempite in ordine (1, 2, 3...). 
%          Se l'auto 1 è vuota, è VIETATO usare l'auto 2."

constraint forall(k in 1..K-1)(
    
    % ANALISI DELLA CONDIZIONE "AUTO INUTILIZZATA"
    % next[...] è il successore. 
    % N_TotalTrip + k       è il nodo START del veicolo k.
    % N_TotalTrip + K + k   è il nodo END del veicolo k.
    %
    % Quindi, dire "next[START] == END" significa:
    % "Il veicolo k è partito ed è andato subito a dormire senza caricare nessuno."
    
    (next[N_TotalTrip + k] == N_TotalTrip + K + k) 
    
    -> % IMPLICAZIONE LOGICA (Se succede quello sopra, ALLORA deve succedere questo sotto)
    
    % CONSEGUENZA SUL VEICOLO SUCCESSIVO (k+1)
    % Se il veicolo 'k' è rimasto a dormire (vuoto), 
    % allora costringiamo anche il veicolo successivo 'k+1' a rimanere vuoto.
    % Non è permesso saltare un veicolo nella fila.
    
    (next[N_TotalTrip + k + 1] == N_TotalTrip + K + k + 1)
);


% ------------------------------------------------------------------------------
% E. QUALITÀ DEL SERVIZIO (Max Ride Time)
% ------------------------------------------------------------------------------

% Parametro: Massimo tempo in minuti che un passeggero può passare a bordo.
% Per Parma (città media), 30 o 45 minuti sono valori realistici.
int: MaxRideTime = 60; 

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
% 5. FUNZIONE OBIETTIVO E STRATEGIA DI RICERCA (Updated: Vehicle Minimization)
% ==============================================================================

% 1. Calcolo della Distanza Totale (come prima)
var int: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);

% 2. Calcolo Veicoli Usati
% Un veicolo 'k' è considerato "usato" se il suo nodo START non punta direttamente al suo nodo END.
% Se next[Start] == End, il veicolo è rimasto fermo al deposito.
var int: used_vehicles_count = sum(k in 1..K)(
    bool2int(next[N_TotalTrip + k] != N_TotalTrip + K + k)
);

% 3. Parametro di Penalità (COSTO FISSO)
% Questo valore deve essere superiore alla massima distanza che sei disposto a percorrere 
% pur di risparmiare un veicolo. 
% 10000 = "Attivare un'auto costa come fare 10km a vuoto".
int: vehicle_usage_cost = 10000; 

% 4. Nuova Funzione Obiettivo Gerarchica
% Minimizza prima i veicoli (grazie al peso alto), poi i km.
var int: total_cost = total_dist + (used_vehicles_count * vehicle_usage_cost);

% STRATEGIA DI RICERCA
%configurazione GECODE
solve 
    :: int_search(next, first_fail, indomain_split, complete)
    minimize total_cost;

%CONFIGURAZIONE CON CHUFFED
% Chuffed beneficia della "free_search" (decide lui l'euristica migliore)
% Manteniamo i restart perché aiutano a uscire dai minimi locali.
%solve minimize total_dist;


% OUTPUT FORMATTATO

output [
    "Veicoli Usati: \(used_vehicles_count)\n" ++
    "Distanza Totale: \(total_dist)\n" ++
    "COSTO TOTALE (Obj): \(total_cost)\n" ++
    "----------\n" ++
    "Percorsi (next): \(next)\n" ++
    "Orari Arrivo: \(arrival)\n" ++
    "Veicoli assegnati: \(vehicle)\n"
];



