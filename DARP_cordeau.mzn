include "globals.mzn";

% ==============================================================================
% General Many-to-Many Dial-a-Ride Problem (Cordeau 2006 Format)
% Giant-Tour CP Formulation with Tiered Shortest-Path Pruning (M0 / M1 / M2)
% ==============================================================================
opt int: PRUNING_LEVEL_OPT;
int: PRUNING_LEVEL = PRUNING_LEVEL_OPT default 2;

opt bool: SYMMETRY_BREAKING_OPT;
bool: USE_SYMMETRY_BREAKING = SYMMETRY_BREAKING_OPT default true;

int: K;          % Number of vehicles
int: N_REQ;      % Number of one-way pickup-delivery requests
int: C;          % Vehicle capacity Q
int: T_MAX;      % Maximum vehicle route duration (scaled integer)
int: L_MAX;      % Maximum passenger ride time (scaled integer)
int: H_MAX;      % Planning horizon upper bound (scaled integer)

int: N_TRIP   = 2 * N_REQ;
int: N_EVENTS = N_TRIP + 2 * K;

set of int: PICKUPS  = 1 .. N_REQ;
set of int: DROPOFFS = N_REQ + 1 .. 2 * N_REQ;
set of int: TotalTrip = 1 .. N_TRIP;
set of int: STARTS   = N_TRIP + 1 .. N_TRIP + K;
set of int: ENDS     = N_TRIP + K + 1 .. N_TRIP + 2 * K;
set of int: EVENTS   = 1 .. N_EVENTS;

% Scaled integer distance & travel-time matrices directly over event locations (1..N_LOCS)
int: N_LOCS;
array[1..N_LOCS, 1..N_LOCS] of int: dist_mat;
array[1..N_LOCS, 1..N_LOCS] of int: time_mat;
array[1..N_LOCS, 1..N_LOCS] of int: sp_time; % Precomputed exact shortest-path lower bound

array[EVENTS] of int: node_location;
array[EVENTS] of int: early_time;
array[EVENTS] of int: late_time;
array[EVENTS] of int: demand;
array[EVENTS] of int: service;

% Decision variables
array[EVENTS] of var EVENTS: next;
array[EVENTS] of var 1..K: vehicle;
array[EVENTS] of var 0..H_MAX: arrival;
array[EVENTS] of var 0..C: load;

% Static domain pruning
function bool: is_feasible_m0(int: i, int: j) =
    if i == j then false
    elseif j in STARTS then false
    elseif i in ENDS then false
    elseif j in ENDS then true
    else
        let {
            int: t_ij = time_mat[node_location[i], node_location[j]];
            int: arr_j = early_time[i] + service[i] + t_ij;
        } in
        arr_j <= late_time[j] /\
        if j in PICKUPS then
            max(arr_j, early_time[j]) + service[j] + time_mat[node_location[j], node_location[j + N_REQ]] <= late_time[j + N_REQ]
        else true endif
    endif;

function bool: is_feasible_m1(int: i, int: j) =
    if not is_feasible_m0(i, j) then false
    elseif (i in DROPOFFS) /\ (j == i - N_REQ) then false
    else true
    endif;

function bool: is_feasible_m2(int: i, int: j) =
    if not is_feasible_m1(i, j) then false
    elseif (i in STARTS) /\ (j in DROPOFFS) then false
    elseif (i in STARTS) /\ (j in ENDS) then (j == i + K)
    elseif (i in PICKUPS) /\ (j in ENDS) then false
    elseif j in ENDS then
        (early_time[i] + service[i] + time_mat[node_location[i], node_location[j]] <= late_time[j])
    else
        let {
            int: t_ij = time_mat[node_location[i], node_location[j]];
            int: arr_j = max(early_time[j], early_time[i] + service[i] + t_ij);
        } in
        (if (i in PICKUPS) /\ (j != i + N_REQ) then
            let {
                int: d = i + N_REQ;
                int: sp_jd = sp_time[node_location[j], node_location[d]];
                int: min_ride_j = max(early_time[j] - late_time[i] - service[i], t_ij) + service[j] + sp_jd;
            } in
            (arr_j + service[j] + sp_jd <= late_time[d]) /\ (min_ride_j <= L_MAX)
         else true endif)
        /\
        (if (i in TotalTrip) /\ (j in DROPOFFS) /\ (i != j - N_REQ) then
            let {
                int: p = j - N_REQ;
                int: sp_pi = sp_time[node_location[p], node_location[i]];
                int: min_arr_i_e = max(early_time[i], early_time[p] + service[p] + sp_pi);
                int: min_arr_i_l = max(early_time[i], late_time[p] + service[p] + sp_pi);
                int: min_arr_j_l = max(early_time[j], min_arr_i_l + service[i] + t_ij);
            } in
            (early_time[p] + service[p] + sp_pi <= late_time[i]) /\
            (min_arr_i_e + service[i] + t_ij <= late_time[j]) /\
            (min_arr_j_l - late_time[p] - service[p] <= L_MAX)
         else true endif)
    endif;

function bool: arc_allowed(int: i, int: j) =
    if PRUNING_LEVEL < 0 then (i != j /\ not (j in STARTS) /\ not (i in ENDS))
    elseif PRUNING_LEVEL == 0 then is_feasible_m0(i, j)
    elseif PRUNING_LEVEL == 1 then is_feasible_m1(i, j)
    else is_feasible_m2(i, j)
    endif;

int: ACTIVE_ARCS = sum(i in TotalTrip union STARTS, j in EVENTS)(bool2int(arc_allowed(i, j)));

constraint forall(i in TotalTrip union STARTS)(
    next[i] in { j | j in EVENTS where arc_allowed(i, j) }
);

% Giant tour & virtual bridges
constraint circuit(next);
constraint forall(k in 1..K-1)(next[N_TRIP + K + k] = N_TRIP + k + 1);
constraint next[N_TRIP + 2 * K] = N_TRIP + 1;

constraint forall(k in 1..K)(
    vehicle[N_TRIP + k] = k /\
    vehicle[N_TRIP + K + k] = k
);
constraint forall(i in TotalTrip union STARTS)(vehicle[next[i]] = vehicle[i]);
constraint forall(u in PICKUPS)(vehicle[u] = vehicle[u + N_REQ]);

% Time windows, propagation, ride-time, and route-duration bounds
constraint forall(i in EVENTS)(arrival[i] >= early_time[i] /\ arrival[i] <= late_time[i]);
constraint forall(i in EVENTS)(
    if i in ENDS then
        arrival[next[i]] >= early_time[next[i]]
    else
        arrival[next[i]] >= arrival[i] + service[i] + time_mat[node_location[i], node_location[next[i]]]
    endif
);
constraint forall(u in PICKUPS)(
    arrival[u + N_REQ] >= arrival[u] + service[u] + time_mat[node_location[u], node_location[u + N_REQ]] /\
    arrival[u + N_REQ] - arrival[u] - service[u] <= L_MAX
);
constraint forall(k in 1..K)(
    arrival[N_TRIP + K + k] - arrival[N_TRIP + k] <= T_MAX
);

% Capacity & boundary load invariants
constraint forall(s in STARTS)(load[s] = 0);
constraint forall(i in EVENTS)(
    if i in ENDS then load[next[i]] = 0 else load[next[i]] = load[i] + demand[next[i]] endif
);
constraint if PRUNING_LEVEL >= 1 then
    forall(e in ENDS)(load[e] = 0) /\
    forall(p in PICKUPS)(load[p] >= demand[p]) /\
    forall(d in DROPOFFS)(load[d] <= C + demand[d])
else true endif;

% Symmetry breaking
constraint if USE_SYMMETRY_BREAKING then
    vehicle[1] = 1 /\
    value_precede_chain([k | k in 1..K], [vehicle[i] | i in TotalTrip]) /\
    (if PRUNING_LEVEL >= 1 then
        forall(k in 1..K-1)(
            (next[N_TRIP + k] = N_TRIP + K + k) -> (next[N_TRIP + k + 1] = N_TRIP + K + k + 1)
        )
     else true endif)
else true endif;

var int: total_dist = sum(i in TotalTrip union STARTS)(
    dist_mat[node_location[i], node_location[next[i]]]
);

solve
    :: seq_search([
        int_search(next, first_fail, indomain_min, complete),
        int_search(arrival, first_fail, indomain_min, complete),
        int_search(vehicle, input_order, indomain_min, complete)
    ])
    :: restart_luby(500)
    minimize total_dist;

output [
    "Total Distance: " ++ show(total_dist) ++ "\n",
    "Active Arcs: " ++ show(ACTIVE_ARCS) ++ "\n",
    "next = " ++ show(next) ++ ";\n",
    "arrival = " ++ show(arrival) ++ ";\n",
    "vehicle = " ++ show(vehicle) ++ ";\n",
    "load = " ++ show(load) ++ ";\n"
];
