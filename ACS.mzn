include "globals.mzn";

% ==========================================
% 1. PARAMETRI DI INPUT (Dal file .dzn)
% ==========================================

int: K;          % Numero Auto
int: N_USERS;    % Numero Utenti
int: C;          % Capacità (4 posti)

% Dati della Mappa Reale (11x11)
% Questi sono i dati che prima davano errore: ora li dichiariamo correttamente.
array[1..11, 1..11] of float: real_dist;
array[1..11, 1..11] of int: real_time;

% Dati Specifici dell'Istanza (Task)
% Definiamo i nodi del grafo logico
int: N_TASKS = 2 * N_USERS;
int: N_NODES = N_TASKS + 2*K;

set of int: TASKS = 1..N_TASKS;
set of int: STARTS = N_TASKS+1 .. N_TASKS+K;
set of int: ENDS = N_TASKS+K+1 .. N_TASKS+2*K;
set of int: NODES = 1..N_NODES;

% Parametri per ogni nodo del grafo
% Mappatura: Nodo Grafo -> Nodo Reale (1..11)
array[NODES] of int: node_location; % assegna a ogni task un luogo geografico
array[NODES] of int: early_time;    % orario minimo in cui posso arrivare
array[NODES] of int: late_time;     % orario massimo in cui posso ripartire
%demand: per ogni nodo del grafo, segniamo se sale, scende o semplicemente si ferma
%gestisce la capacità della macchina
array[NODES] of int: demand;        % +1 (sale), -1 (scende), 0 (deposito)
%tempo del servizio 
array[NODES] of int: service;       % Tempo di servizio (es. 2 min)

% ==========================================
% 2. VARIABILI DECISIONALI
% ==========================================

array[NODES] of var NODES: next;         % Percorso: quale nodo visito dopo i?
array[NODES] of var 1..K: vehicle;       % Assegnamento: quale veicolo serve il nodo i?
array[NODES] of var 0..1440: arrival;    % Tempo: a che ora arrivo al nodo i?
array[NODES] of var 0..C: load;          % Carico: quanti passeggeri ho a bordo?

% ==========================================
% 3. VINCOLI
% ==========================================

% --- A. Routing (Percorso) ---
constraint alldifferent(next); % Circuito: tutti i nodi visitati una volta

% I nodi END sono dei "pozzi": puntano a se stessi per chiudere il giro
constraint forall(i in ENDS)(next[i] = i);

% Nessun nodo (tranne gli End stessi) può puntare a uno Start
constraint forall(i in TASKS union STARTS)(
    not (next[i] in STARTS)
);

% --- B. Assegnamento Veicoli ---
% Fissiamo i veicoli per i depositi
constraint forall(k in 1..K)(
    vehicle[N_TASKS + k] = k /\          % Il deposito Start k appartiene al veicolo k
    vehicle[N_TASKS + K + k] = k         % Il deposito End k appartiene al veicolo k
);

% Propagazione: se vado da i a next[i], il veicolo deve essere lo stesso
constraint forall(i in TASKS union STARTS)(
    vehicle[next[i]] = vehicle[i]
);

% --- C. Tempi e Finestre Temporali ---
constraint forall(i in NODES)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% Calcolo orario arrivo al prossimo nodo (Lookup sulla matrice reale)
constraint forall(i in TASKS union STARTS)(
    arrival[next[i]] >= arrival[i] + service[i] + 
        real_time[node_location[i], node_location[next[i]]]
);

% --- D. Capacità ---
% I veicoli partono vuoti
constraint forall(k in STARTS)(load[k] = 0);

% Aggiornamento carico passeggeri
constraint forall(i in TASKS union STARTS)(
    load[next[i]] = load[i] + demand[next[i]]
);

% --- E. Precedenze (Opzionale ma consigliato) ---
% L'andata (i) deve avvenire prima del ritorno (i + N_USERS) dello stesso utente
constraint forall(i in 1..N_USERS)(
    arrival[i] < arrival[i+N_USERS]
);

% ==========================================
% 4. OBIETTIVO
% ==========================================

% Somma delle distanze reali percorse
var float: total_dist = sum(i in TASKS union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);

solve 
    :: int_search(next, first_fail, indomain_random, complete)
    minimize total_dist;

output [
    "Distanza Totale: " ++ show(total_dist) ++ "\n"
];