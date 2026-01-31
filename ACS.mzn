include "globals.mzn";

% ==========================================
% 1. PARAMETRI DI INPUT (Dal file .dzn)
% ==========================================

int: K;          % Numero Auto
int: N_USERS;    % Numero Utenti
int: C;          % Capacità (4 posti)

% Dati della Mappa Reale (11x11)
% Questi sono i dati che prima davano errore: ora li dichiariamo correttamente.
array[1..11, 1..11] of int: real_dist;
array[1..11, 1..11] of int: real_time;

% LOGICA -NODI/EVENTI
% Definiamo i nodi del grafo logico
% Ogni utente ha 4 eventi: 
% 1..N: Pickup Andata | N+1..2N: Drop Andata | 2N+1..3N: Pickup Ritorno | 3N+1..4N: Drop Ritorno
int: N_TotalTrip = 4 * N_USERS; % Number of operation (pickup - dropoff - pickup - dropoff ) for each user 
int: N_EVENTS = N_TotalTrip + 2*K; % Number of events in the day (events for each car and each user)

set of int: TotalTrip = 1..N_TotalTrip; % valore effettivo dei viaggi effettuati andata e ritorno  (range che puo assumere) 
set of int: STARTS = N_TotalTrip+1 .. N_TotalTrip+K; %numero partenze giornata
set of int: ENDS = N_TotalTrip+K+1 .. N_TotalTrip+2*K;
set of int: EVENTS = 1..N_EVENTS; % valore effettivo eventi  (range che puo assumere)

% Parametri per ogni nodo del grafo
array[EVENTS] of int: node_location; % Mappatura: Nodo Grafo -> Nodo Reale (1..11)
array[EVENTS] of int: early_time;    % Finestra temporale: apertura
array[EVENTS] of int: late_time;     % Finestra temporale: chiusura
array[EVENTS] of int: demand;        % +1 (sale), -1 (scende), 0 (deposito)
array[EVENTS] of int: service;       % Tempo di servizio (es. 2 min)

% ==========================================
% 2. VARIABILI DECISIONALI
% ==========================================

array[EVENTS] of var EVENTS: next;         % Percorso: quale nodo visito dopo i?
array[EVENTS] of var 1..K: vehicle;       % Assegnamento: quale veicolo serve il nodo i?
array[EVENTS] of var 0..1440: arrival;    % Tempo: a che ora arrivo al nodo i?
array[EVENTS] of var 0..C: load;          % Carico: quanti passeggeri ho a bordo?

% ==========================================
% 3. VINCOLI
% ==========================================

% --- A. Routing (Percorso) ---
% CORREZIONE: Applica alldifferent solo a Task e Start.
% Gli ENDS sono esclusi perché puntano a se stessi (creando doppi valori leciti che alldifferent bloccherebbe).
constraint alldifferent([next[i] | i in TotalTrip union STARTS]);

% I nodi END sono dei vicoli ciechi: puntano a se stessi per chiudere il giro
constraint forall(i in ENDS)(next[i] = i);

% Nessun evento può avere come successore uno Start
constraint forall(i in TotalTrip union STARTS)(
    not (next[i] in STARTS)
);

% --- B. Assegnamento Veicoli ---
% ad ogni veicolo k viene fissato il proprio start e end
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\          % Il deposito Start k appartiene al veicolo k, se k è 1 conviciamoci del fatto che corrisponde al punto start 1
    vehicle[N_TotalTrip + K + k] = k         % Il deposito End k appartiene al veicolo k
);

% Propagazione: se vado da i a next[i], il veicolo deve essere lo stesso
constraint forall(i in TotalTrip union STARTS)(
    vehicle[next[i]] = vehicle[i]
);

% --- NUOVO!!!: Stesso veicolo per Pickup e Drop ---
%la macchina che ti prende su è la stessa che ti lascia giù
constraint forall(i in 1..N_USERS)(
    vehicle[i] = vehicle[i + N_USERS] /\           % Andata
    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS] % Ritorno
);

% --- C. Tempi e Finestre Temporali ---
%il tempo di arrivo deve essere:
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% Calcolo orario arrivo al prossimo nodo (Lookup sulla matrice reale)
constraint forall(i in TotalTrip union STARTS)(
    arrival[next[i]] >= arrival[i] + service[i] + 
        real_time[node_location[i], node_location[next[i]]]
);

% --- NUOVO: Precedenza Pickup -> Drop ---
%per far si che il tempo di arrivo al drop sia dopo il pickup
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] >= arrival[i] + service[i] + real_time[node_location[i], node_location[i+N_USERS]] /\ % Andata
    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]] % Ritorno
);

% --- D. Capacità ---
% I veicoli partono vuoti
constraint forall(k in STARTS)(load[k] = 0);

% Aggiornamento carico passeggeri (load)
constraint forall(i in TotalTrip union STARTS)(
    load[next[i]] = load[i] + demand[next[i]]
);

% A fine giornata l'auto deve essere vuota
constraint forall(i in ENDS)(load[i] = 0);

% --- E. Precedenze (Opzionale ma consigliato) ---
% L'andata (i) deve avvenire prima del ritorno (i + N_USERS) dello stesso utente 
% L'utente deve essere scaricato a destinazione (i + N_USERS) 
% prima di essere ripreso per tornare a casa (i + 2*N_USERS)
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] < arrival[i + 2*N_USERS]
);

% --- G. FILTRAGGIO ARCHI IMPOSSIBILI (CORRETTO - Best Case Scenario) ---
% Questa è una ottimizzazione di Pre-processing.
% L'obiettivo è eliminare a priori gli spostamenti che violerebbero le Time Windows 
% anche nella situazione più favorevole possibile.

constraint forall(i in TotalTrip union STARTS, j in TotalTrip union ENDS where i != j)(
    
    % VERIFICA DI FATTIBILITÀ (Logica "Anche se..."):
    % Calcoliamo l'orario di arrivo a 'j' supponendo lo scenario più ottimistico:
    % 1. early_time[i]: Arrivo al nodo 'i' appena apre (o parto dallo Start al tempo 0).
    %    Non posso fisicamente essere lì prima di questo orario.
    % 2. service[i]: Tempo necessario per caricare/scaricare l'utente.
    % 3. real_time[...]: Tempo minimo di guida per andare da 'i' a 'j'.
    
    if early_time[i] + service[i] + real_time[node_location[i], node_location[j]] > late_time[j] then
        
        % CONSEGUENZA:
        % Se la somma di questi tempi (che è il tempo MINIMO assoluto) supera 
        % l'orario di chiusura del nodo 'j' (late_time[j]), allora siamo certi 
        % che non esiste alcuna soluzione valida che colleghi 'i' a 'j'.
        % Arriveremmo in ritardo anche nel caso perfetto.
        
        next[i] != j  % VIETATO: Rimuoviamo 'j' dai possibili successori di 'i'.
        
    endif
);

% ==========================================
% 4. OBIETTIVO
% ==========================================

% Somma delle distanze reali percorse
var int: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);


%first_fail: seleziona la variabile con il dominio più piccolo
%indomain_random: assegna un valore casuale dal dominio della variabile selezionata RENDE LA RISOLUZIONE MOLTO PIU LENTA
%con indomain_random prova i valori in modo casuale uno per uno fino a trovare una soluzione

%solve 
%    :: int_search(next, first_fail, indomain_random, complete)
%    minimize total_dist;

%METODO DI BISEZIONE DEL DOMINIO
%con indomain_split: divide il dominio della variabile selezionata in due parti e prova prima la prima metà
%se il solver scopre che non ci sono soluzioni in quella metà, torna indietro e prova la seconda metà
%quindi scarta in un solo colpo la metà del dominio della variabile selezionata, rendendo la ricerca più efficiente
solve 
    :: int_search(next, first_fail, indomain_split, complete)
    minimize total_dist;

output [
    "Distanza Totale: \(total_dist)\n" ++
    "Percorsi (next): \(next)\n" ++
    "Orari Arrivo: \(arrival)\n" ++
    "Veicoli assegnati: \(vehicle)\n"
];