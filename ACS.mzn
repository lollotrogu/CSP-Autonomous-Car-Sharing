include "globals.mzn"; % Include la libreria standard per i vincoli globali (necessaria per 'alldifferent')

% --- PARAMETRI DI INPUT ---
int: K;       % Numero di veicoli (auto) disponibili
int: N_USERS; % Numero di utenti
int: C;       % Capacità massima di ogni veicolo (es. 4 posti)

% --- DEFINIZIONE DELLA STRUTTURA DEI NODI ---
int: N_TASKS = 2 * N_USERS; % Totale task: ogni utente ha un viaggio di andata (Out) e uno di ritorno (In)

% Il grafo contiene: i Task + 1 nodo Start per ogni auto + 1 nodo End per ogni auto
% Indici 1..N_TASKS: I task veri e propri (Clienti)
% Indici N_TASKS+1 .. N_TASKS+K: I depositi di partenza (uno specifico per ogni auto)
% Indici N_TASKS+K+1 .. N_TASKS+2*K: I depositi di arrivo (uno specifico per ogni auto)
int: N_NODES = N_TASKS + 2*K; 

% Definizione degli insiemi (Set) per facilitare la scrittura dei vincoli
set of int: TASKS = 1..N_TASKS;                 % Insieme degli indici dei task
set of int: STARTS = N_TASKS+1 .. N_TASKS+K;    % Insieme degli indici di Start
set of int: ENDS = N_TASKS+K+1 .. N_TASKS+2*K;  % Insieme degli indici di End
set of int: NODES = 1..N_NODES;                 % Insieme di tutti i nodi

% --- LETTURA DATI GREZZI (RAW) DAL FILE .DZN ---
% Questi array contengono i dati letti dal file, che ha solo un nodo Start e un nodo End generici
array[NODES] of int: early_time_raw;   % Orario minimo di inizio servizio
array[NODES] of int: late_time_raw;    % Orario massimo di inizio servizio
array[NODES] of int: service_time_raw; % Tempo necessario per salita/discesa passeggero
array[NODES] of int: demand_raw;       % Passeggeri: +1 (sale), -1 (scende)
array[NODES, NODES] of int: travel_time_raw; % Matrice dei tempi di percorrenza
array[NODES, NODES] of float: dist_raw;      % Matrice delle distanze

% --- FUNZIONE DI MAPPING ---
% Questa funzione è CRUCIALE. Serve perché nel modello abbiamo K nodi di partenza, 
% ma nel file dati (raw) ne abbiamo solo uno fisico (l'Hub).
% La funzione dice: "Se sei un nodo Start virtuale (es. Start auto 3), 
% prendi i dati dal nodo Start fisico (Hub) del file input".
function int: map_id(int: i) = 
  if i <= N_TASKS then i                                    % Se è un task, l'ID rimane uguale
  else if i <= N_TASKS+K then N_TASKS+1                     % Tutti i nodi START virtuali mappano all'unico Start fisico
  else N_TASKS+2 endif endif;                               % Tutti i nodi END virtuali mappano all'unico End fisico

% --- ESPANSIONE DEI DATI ---
% Qui creiamo gli array effettivi usati dal solver, mappando i dati grezzi sui nodi virtuali duplicati
array[NODES] of int: early_time = [ early_time_raw[map_id(i)] | i in NODES ];
array[NODES] of int: late_time = [ late_time_raw[map_id(i)] | i in NODES ];
array[NODES] of int: service = [ service_time_raw[map_id(i)] | i in NODES ];
array[NODES] of int: q = [ demand_raw[map_id(i)] | i in NODES ];
% Creiamo le matrici complete usando la mappatura per righe e colonne
array[NODES, NODES] of int: time_matrix = array2d(NODES, NODES, [ travel_time_raw[map_id(i), map_id(j)] | i,j in NODES ]);
array[NODES, NODES] of float: dist_matrix = array2d(NODES, NODES, [ dist_raw[map_id(i), map_id(j)] | i,j in NODES ]);

% --- VARIABILI DECISIONALI ---
array[NODES] of var NODES: next;              % next[i] indica il nodo visitato subito dopo i
array[NODES] of var STARTS union TASKS: pred; % pred[i] indica il nodo visitato subito prima di i
array[NODES] of var 1..K: vehicle;            % vehicle[i] indica quale auto serve il nodo i
array[NODES] of var 0..1440: arrival;         % arrival[i] è l'orario di arrivo al nodo i (in minuti)
array[NODES] of var 0..C: load;               % load[i] è il carico dell'auto (passeggeri a bordo) al nodo i

% --- VINCOLI ---

% 1. STRUTTURA DEL PERCORSO (Circuit/Path)
constraint alldifferent(next); % Ogni nodo deve avere un successore diverso (evita biforcazioni)
constraint alldifferent(pred); % Ogni nodo deve avere un predecessore diverso

% Vincolo di consistenza: se vado da A a B (next[A]=B), allora il predecessore di B deve essere A
constraint forall(i in TASKS union STARTS)(
  pred[next[i]] = i
);

% Gestione dei nodi END (Pozzi):
% Un nodo END punta a se stesso. Questo serve a chiudere il percorso dell'auto.
constraint forall(i in ENDS)(next[i] = i); 

% Nessun nodo può avere come successore un nodo START (i nodi START sono punti di origine)
constraint forall(i in NODES)(next[i] in TASKS union ENDS);

% 2. ASSEGNAMENTO VEICOLI
constraint forall(k in 1..K)(
  vehicle[N_TASKS+k] = k /\        % Il nodo Start numero k deve essere servito dall'auto k
  vehicle[N_TASKS+K+k] = k         % Il nodo End numero k deve essere servito dall'auto k
);

% Propagazione del veicolo: se l'auto X serve il nodo i, deve servire anche il nodo successivo
constraint forall(i in TASKS union STARTS)(
  vehicle[next[i]] = vehicle[i]   
);

% 3. TEMPI E FINESTRE TEMPORALI (Time Windows)
constraint forall(i in NODES)(
  arrival[i] >= early_time[i] /\   % L'arrivo non può essere prima dell'apertura della finestra
  arrival[i] <= late_time[i]       % L'arrivo non può essere dopo la chiusura della finestra
);

% Calcolo dinamico dell'orario:
% L'arrivo al prossimo nodo >= Arrivo attuale + Tempo servizio + Tempo viaggio
constraint forall(i in TASKS union STARTS)(
  arrival[next[i]] >= arrival[i] + service[i] + time_matrix[i, next[i]]
);

% 4. CAPACITÀ (Load Constraints)
% I veicoli partono dai depositi Start con carico 0 (vuoti)
constraint forall(k in 1..K)(load[N_TASKS+k] = 0); 

% Aggiornamento del carico lungo il percorso:
% Carico al prossimo nodo = Carico attuale + variazione (+1 se sale, -1 se scende)
constraint forall(i in TASKS union STARTS)(
  load[next[i]] = load[i] + q[next[i]]
);

% 5. PRECEDENZE LOGICHE (Stesso utente)
% Questo vincolo assicura che il viaggio di andata (i) avvenga PRIMA del viaggio di ritorno (i + N_USERS)
% per lo stesso utente. È logico: non puoi tornare a casa prima di essere andato al lavoro.
constraint forall(i in 1..N_USERS)(
   arrival[i] < arrival[i+N_USERS]
);

% --- OBIETTIVO ---
% Minimizzare la distanza totale percorsa da tutte le auto.
% Somma la distanza tra ogni nodo 'i' e il suo successore 'next[i]'
var float: total_dist = sum(i in TASKS union STARTS)(dist_matrix[i, next[i]]);

solve minimize total_dist; % Chiede al solver di trovare la soluzione che minimizza total_dist