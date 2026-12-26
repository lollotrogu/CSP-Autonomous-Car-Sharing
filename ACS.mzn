include "globals.mzn";

% ==============================================================================
% 0. OPTIONAL ABLATION PARAMETERS (override via -D "PRUNING_LEVEL_OPT=1;" etc.)
% ==============================================================================
% PRUNING_LEVEL:
%  -1 : No static arc domain filtering (only self-loop & Start exclusion)
%   0 : Base model M0 (direct time reachability + outbound-only look-ahead)
%   1 : Propagation-enhanced model M1 (+ return look-ahead, intra-user precedence,
%       boundary load invariants, and chained idle-vehicle symmetry breaking)
%   2 : Full shortest-path arc-pruned model M2 (+ depot-boundary structural rules,
%       Floyd-Warshall pickup-detour and dropoff-predecessor max-ride pruning)
opt int: PRUNING_LEVEL_OPT;
int: PRUNING_LEVEL = PRUNING_LEVEL_OPT default 2;

opt bool: SYMMETRY_BREAKING_OPT;
bool: USE_SYMMETRY_BREAKING = SYMMETRY_BREAKING_OPT default true;

opt bool: CUSTOM_SEARCH_OPT;
bool: USE_CUSTOM_SEARCH = CUSTOM_SEARCH_OPT default true;

opt int: UB_CUTOFF_OPT;

% ==============================================================================
% 1. INPUT PARAMETERS
% ==============================================================================
int: N_LOCS = 10; % Number of operational locations in Parma
array[1..N_LOCS, 1..N_LOCS] of int: real_dist; % Road distance matrix (meters)
array[1..N_LOCS, 1..N_LOCS] of int: real_time; % Travel time matrix (minutes)

int: K;          % Number of homogeneous autonomous vehicles
int: N_USERS;    % Number of round-trip user requests
int: C;          % Seating capacity per vehicle

% ==============================================================================
% 2. LOGICAL EVENT GRAPH SETS AND INDEXING
% ==============================================================================
int: N_TotalTrip = 4 * N_USERS;       % 4 atomic events per user request
int: N_EVENTS = N_TotalTrip + 2 * K;  % User events + Start_k and End_k delimiters

set of int: OUT_PICK = 1 .. N_USERS;
set of int: OUT_DROP = N_USERS + 1 .. 2 * N_USERS;
set of int: RET_PICK = 2 * N_USERS + 1 .. 3 * N_USERS;
set of int: RET_DROP = 3 * N_USERS + 1 .. 4 * N_USERS;

set of int: PICKUPS   = OUT_PICK union RET_PICK;
set of int: DROPOFFS  = OUT_DROP union RET_DROP;
set of int: TotalTrip = 1 .. N_TotalTrip;
set of int: STARTS    = N_TotalTrip + 1 .. N_TotalTrip + K;
set of int: ENDS      = N_TotalTrip + K + 1 .. N_TotalTrip + 2 * K;
set of int: EVENTS    = 1 .. N_EVENTS;

array[EVENTS] of int: node_location; % Physical location index (1..N_LOCS)
array[EVENTS] of int: early_time;    % Earliest service start (min from 00:00)
array[EVENTS] of int: late_time;     % Latest service start (min from 00:00)
array[EVENTS] of int: demand;        % Occupancy delta: +1 pickup, -1 drop, 0 depot
array[EVENTS] of int: service;       % Boarding/alighting service duration (min)

% All-pairs shortest-path travel-time lower bounds via unrolled Floyd-Warshall
% (guarantees exact multi-hop pruning even under discretized non-metric matrices)
function array[1..N_LOCS, 1..N_LOCS] of int: sp_step(
    array[1..N_LOCS, 1..N_LOCS] of int: M, int: k
) = array2d(1..N_LOCS, 1..N_LOCS, [ min(M[a, b], M[a, k] + M[k, b]) | a, b in 1..N_LOCS ]);

array[1..N_LOCS, 1..N_LOCS] of int: sp_time =
    sp_step(sp_step(sp_step(sp_step(sp_step(
    sp_step(sp_step(sp_step(sp_step(sp_step(real_time, 1), 2), 3), 4), 5),
    6), 7), 8), 9), 10);

function int: max_ride_limit(int: p) =
    real_time[node_location[p], node_location[p + N_USERS]] * 2 + 30;

% ==============================================================================
% 3. DECISION VARIABLES
% ==============================================================================
array[EVENTS] of var EVENTS: next;      % Successor node in the Giant Tour
array[EVENTS] of var 1..K: vehicle;     % Vehicle index serving each event
array[EVENTS] of var 0..1440: arrival;  % Service start time at each event
array[EVENTS] of var 0..C: load;        % Vehicle occupancy after serving event

array[1..N_USERS] of var 0..1440: ride_time_outbound;
array[1..N_USERS] of var 0..1440: ride_time_inbound;

% ==============================================================================
% 4. COMPILE-TIME ARC PRUNING (STATIC DOMAIN FILTERING)
% ==============================================================================
function bool: same_user_backward(int: i, int: j) =
    if i in OUT_DROP then (j == i - N_USERS)
    elseif i in RET_PICK then (j == i - 2 * N_USERS \/ j == i - N_USERS)
    elseif i in RET_DROP then (j == i - 3 * N_USERS \/ j == i - 2 * N_USERS \/ j == i - N_USERS)
    else false
    endif;

function bool: is_feasible_m0(int: i, int: j) =
    if i == j then false
    elseif j in STARTS then false
    elseif i in ENDS then false
    elseif j in ENDS then true
    else
        let {
            int: travel_time = real_time[node_location[i], node_location[j]];
            int: arrival_at_j = early_time[i] + service[i] + travel_time;
        } in
        arrival_at_j <= late_time[j]
        /\
        if j <= N_USERS then
            let {
                int: dest_travel = real_time[node_location[j], node_location[j + N_USERS]];
                int: dest_arrival = max(arrival_at_j, early_time[j]) + service[j] + dest_travel;
            } in
            dest_arrival <= late_time[j + N_USERS]
        else
            true
        endif
    endif;

function bool: is_feasible_m1(int: i, int: j) =
    if not is_feasible_m0(i, j) then false
    elseif j in ENDS then true
    elseif (i in TotalTrip) /\ (j in TotalTrip) /\ same_user_backward(i, j) then false
    elseif j in RET_PICK then
        let {
            int: t_ij = real_time[node_location[i], node_location[j]];
            int: arr_j = max(early_time[j], early_time[i] + service[i] + t_ij);
        } in
        arr_j + service[j] + real_time[node_location[j], node_location[j + N_USERS]] <= late_time[j + N_USERS]
    else
        true
    endif;

function bool: is_feasible_m2(int: i, int: j) =
    if not is_feasible_m1(i, j) then false
    elseif (i in STARTS) /\ (j in DROPOFFS) then false
    elseif (i in STARTS) /\ (j in ENDS) then (j == i + K)
    elseif (i in PICKUPS) /\ (j in ENDS) then false
    elseif j in ENDS then
        (early_time[i] + service[i] + real_time[node_location[i], node_location[j]] <= late_time[j])
    else
        let {
            int: t_ij = real_time[node_location[i], node_location[j]];
            int: arr_j = max(early_time[j], early_time[i] + service[i] + t_ij);
        } in
        % Pickup detour & max-ride-time look-ahead via shortest-path lower bound
        (if (i in PICKUPS) /\ (j != i + N_USERS) then
            let {
                int: d = i + N_USERS;
                int: sp_jd = sp_time[node_location[j], node_location[d]];
                int: min_ride_via_j = max(early_time[j] - late_time[i] - service[i], t_ij) + service[j] + sp_jd;
            } in
            (arr_j + service[j] + sp_jd <= late_time[d])
            /\
            (min_ride_via_j <= max_ride_limit(i))
         else true endif)
        /\
        % Predecessor pickup reachability & max-ride-time when entering a dropoff
        (if (i in TotalTrip) /\ (j in DROPOFFS) /\ (i != j - N_USERS) then
            let {
                int: p = j - N_USERS;
                int: sp_pi = sp_time[node_location[p], node_location[i]];
                int: min_arr_i_from_early_p = max(early_time[i], early_time[p] + service[p] + sp_pi);
                int: min_arr_i_from_late_p  = max(early_time[i], late_time[p] + service[p] + sp_pi);
                int: min_arr_j_from_late_p  = max(early_time[j], min_arr_i_from_late_p + service[i] + t_ij);
            } in
            (early_time[p] + service[p] + sp_pi <= late_time[i])
            /\
            (min_arr_i_from_early_p + service[i] + t_ij <= late_time[j])
            /\
            (min_arr_j_from_late_p - late_time[p] - service[p] <= max_ride_limit(p))
         else true endif)
    endif;

function bool: arc_allowed(int: i, int: j) =
    if PRUNING_LEVEL < 0 then (i != j /\ not (j in STARTS) /\ not (i in ENDS))
    elseif PRUNING_LEVEL == 0 then is_feasible_m0(i, j)
    elseif PRUNING_LEVEL == 1 then is_feasible_m1(i, j)
    else is_feasible_m2(i, j)
    endif;

int: ACTIVE_ARCS = sum(i in TotalTrip union STARTS, j in EVENTS)(
    bool2int(arc_allowed(i, j))
);

constraint forall(i in TotalTrip union STARTS)(
    next[i] in { j | j in EVENTS where arc_allowed(i, j) }
);

% ==============================================================================
% 5. GIANT TOUR ROUTING & VEHICLE COUPLING
% ==============================================================================
constraint circuit(next);

% Virtual zero-cost bridges: End_k -> Start_{k+1}, closing End_K -> Start_1
constraint forall(k in 1..K-1)(
    next[N_TotalTrip + K + k] = N_TotalTrip + k + 1
);
constraint next[N_TotalTrip + 2 * K] = N_TotalTrip + 1;

% Anchor Start_k and End_k delimiters to vehicle k
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\
    vehicle[N_TotalTrip + K + k] = k
);

% Vehicle continuity along active route segments
constraint forall(i in TotalTrip union STARTS)(
    vehicle[next[i]] = vehicle[i]
);

% Same-vehicle pairing constraint for outbound and return legs independently
constraint forall(u in 1..N_USERS)(
    vehicle[u] = vehicle[u + N_USERS] /\
    vehicle[u + 2 * N_USERS] = vehicle[u + 3 * N_USERS]
);

constraint forall(i in TotalTrip union STARTS)(
    not (next[i] in STARTS)
);

% ==============================================================================
% 6. TEMPORAL & QUALITY-OF-SERVICE CONSTRAINTS
% ==============================================================================
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

% Time propagation with regeneration across virtual depot bridges
constraint forall(i in EVENTS)(
    if i in ENDS then
        arrival[next[i]] >= early_time[next[i]]
    else
        arrival[next[i]] >= arrival[i] + service[i] + real_time[node_location[i], node_location[next[i]]]
    endif
);

% Intra-request direct travel lower bounds and strict activity separation
constraint forall(u in 1..N_USERS)(
    arrival[u + N_USERS] >= arrival[u] + service[u] + real_time[node_location[u], node_location[u + N_USERS]] /\
    arrival[u + 3 * N_USERS] >= arrival[u + 2 * N_USERS] + service[u + 2 * N_USERS] + real_time[node_location[u + 2 * N_USERS], node_location[u + 3 * N_USERS]] /\
    arrival[u + N_USERS] < arrival[u + 2 * N_USERS]
);

% Ride-time definitions and maximum ride-time bounds (2 * t_direct + 30 min)
constraint forall(u in 1..N_USERS)(
    ride_time_outbound[u] = arrival[u + N_USERS] - arrival[u] - service[u] /\
    ride_time_inbound[u]  = arrival[u + 3 * N_USERS] - arrival[u + 2 * N_USERS] - service[u + 2 * N_USERS] /\
    ride_time_outbound[u] <= max_ride_limit(u) /\
    ride_time_inbound[u]  <= max_ride_limit(u + 2 * N_USERS)
);

% ==============================================================================
% 7. CAPACITY PROPAGATION & BOUNDARY INVARIANTS
% ==============================================================================
constraint forall(s in STARTS)(load[s] = 0);

constraint forall(i in EVENTS)(
    if i in ENDS then
        load[next[i]] = 0
    else
        load[next[i]] = load[i] + demand[next[i]]
    endif
);

constraint if PRUNING_LEVEL >= 1 then
    forall(e in ENDS)(load[e] = 0) /\
    forall(p in PICKUPS)(load[p] >= 1) /\
    forall(d in DROPOFFS)(load[d] <= C - 1)
else true endif;

% ==============================================================================
% 8. SYMMETRY BREAKING
% ==============================================================================
constraint if USE_SYMMETRY_BREAKING then
    vehicle[1] = 1 /\
    value_precede_chain([k | k in 1..K], [vehicle[i] | i in TotalTrip]) /\
    (if PRUNING_LEVEL >= 1 then
        forall(k in 1..K-1)(
            (next[N_TotalTrip + k] = N_TotalTrip + K + k) ->
            (next[N_TotalTrip + k + 1] = N_TotalTrip + K + k + 1)
        )
     else true endif)
else true endif;

% ==============================================================================
% 9. OBJECTIVE & SEARCH STRATEGY
% ==============================================================================
var int: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
);

constraint if occurs(UB_CUTOFF_OPT) then total_dist <= deopt(UB_CUTOFF_OPT) else true endif;

ann: search_ann =
    if USE_CUSTOM_SEARCH then
        seq_search([
            int_search(next, first_fail, indomain_min, complete),
            int_search(arrival, first_fail, indomain_min, complete),
            int_search(vehicle, input_order, indomain_min, complete)
        ])
    else
        seq_search([
            int_search(next, input_order, indomain_min, complete),
            int_search(arrival, input_order, indomain_min, complete),
            int_search(vehicle, input_order, indomain_min, complete)
        ])
    endif;

solve
    :: search_ann
    :: restart_luby(500)
    minimize total_dist;

output [
    "==========================================================\n",
    "DARP RESULTS (GIANT TOUR)\n",
    "==========================================================\n",
    "Total Distance: " ++ show(total_dist) ++ "m\n",
    "Active Arcs: " ++ show(ACTIVE_ARCS) ++ "\n\n",
    "--- USER DETAILS ---\n"
] ++
[
    "User " ++ show(i) ++ ":\n" ++
    "  Vehicle: Out=" ++ show(vehicle[i]) ++ ", Ret=" ++ show(vehicle[i + 2 * N_USERS]) ++ "\n" ++
    "  OUTBOUND : Pick " ++ show(arrival[i]) ++ " -> Drop " ++ show(arrival[i + N_USERS]) ++
    " (Ride: " ++ show(ride_time_outbound[i]) ++ " min)\n" ++
    "  RETURN: Pick " ++ show(arrival[i + 2 * N_USERS]) ++ " -> Drop " ++ show(arrival[i + 3 * N_USERS]) ++
    " (Ride: " ++ show(ride_time_inbound[i]) ++ " min)\n"
    | i in 1..N_USERS
] ++
[
    "\n--- TECHNICAL DATA (For Parser) ---\n",
    "next = " ++ show(next) ++ ";\n",
    "arrival = " ++ show(arrival) ++ ";\n",
    "vehicle = " ++ show(vehicle) ++ ";\n",
    "load = " ++ show(load) ++ ";\n"
];
