include "globals.mzn";


%Input parameters
int: N_LOCS =10; %number of locations 
array[1..N_LOCS, 1..N_LOCS] of int: real_dist; %real distance between locations (in meters) 
array[1..N_LOCS, 1..N_LOCS] of int: real_time; %real time between locations (in minutes)

int: K;          % Number of vehicles
int: N_USERS;    % Number of users 
int: C;          % Vehicle capacity (number of passengers)

%Definition of sets and indexes 
int: N_TotalTrip = 4 * N_USERS; %Total number of trip events (Pickups + Dropoffs)
int: N_EVENTS = N_TotalTrip + 2*K; %Number of events = (Number of trip events) + (Starts + Ends)

set of int: TotalTrip = 1..N_TotalTrip; 
set of int: STARTS = N_TotalTrip+1 .. N_TotalTrip+K;   
set of int: ENDS = N_TotalTrip+K+1 .. N_TotalTrip+2*K; 
set of int: EVENTS = 1..N_EVENTS; 

array[EVENTS] of int: node_location; % location index for each event
array[EVENTS] of int: early_time;   % start of time window (in minutes from start of day)
array[EVENTS] of int: late_time;    % end of time window (in minutes from start of day)
array[EVENTS] of int: demand;       % +1 for Pickups, -1 for Dropoffs, 0 for START/END
array[EVENTS] of int: service;      % service time at each event (in minutes)


array[EVENTS] of var EVENTS: next; % successor event in the giant tour        
array[EVENTS] of var 1..K: vehicle;  % vehicle assignment for each event (1..K for real events, 0 for virtual links)
array[EVENTS] of var 0..1440: arrival;  % arrival time at each event (in minutes from start of day, 0..1440)
array[EVENTS] of var 0..C: load; % load of the vehicle after performing the event (number of passengers on board)

array[1..N_USERS] of var int: ride_time_outbound; %effective ride time for outbound trip 
array[1..N_USERS] of var int: ride_time_inbound; %effective ride time for inbound trip 


%This is a helper function to check if it's feasible to go 
%from event i to event j considering time windows and precedence constraints.
function bool: is_feasible(int: i, int: j) =
    if i == j then false               
    elseif j in STARTS then false
    elseif i in ENDS then false
    else
        let {
            %Minimum arrival time at J when leaving I as early as possible
            int: travel_time = real_time[node_location[i], node_location[j]];
            int: arrival_at_j = early_time[i] + service[i] + travel_time;
        } in
        % 1. Base check: Arrival at J on time?
        arrival_at_j <= late_time[j] 
        /\
        % 2. LOOK-AHEAD: If J is a Pickup, do I have time to go to its Dropoff?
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

%valid successors for each event (considering time windows and precedence)
constraint forall(i in TotalTrip union STARTS)(
    let {
        set of int: valid_successors = { j | j in EVENTS where is_feasible(i, j) } 
        union { j | j in ENDS } 
    } in 
    next[i] in valid_successors
);


%Giant tour 

%Global constraint circuit to ensure that 'next' forms a single giant tour covering all events exactly once.
constraint circuit(next);

%Virtual bridges between vehicles: End of vehicle k -> Start of vehicle k+1
constraint forall(k in 1..K-1)(
    next[N_TotalTrip + K + k] = N_TotalTrip + k + 1
);
% Close the loop: End of last vehicle -> Start of first vehicle
constraint next[N_TotalTrip + 2*K] = N_TotalTrip + 1;

% 3. Assignment of vehicles to deposits 
constraint forall(k in 1..K)(
    vehicle[N_TotalTrip + k] = k /\          
    vehicle[N_TotalTrip + K + k] = k         
);

%if I'm not at the end of a vehicle route, I must keep the same vehicle.
constraint forall(i in EVENTS)(
    if not (i in ENDS) then
        vehicle[next[i]] = vehicle[i]
    else
        true % If I'm at END, the successor changes vehicle (handled by the virtual bridges above)
    endif
);

%Pickup and Dropoff on the same vehicle
constraint forall(i in 1..N_USERS)(
    vehicle[i] = vehicle[i + N_USERS] /\            
    vehicle[i + 2*N_USERS] = vehicle[i + 3*N_USERS] 
);


constraint forall(i in TotalTrip union STARTS)(
    not (next[i] in STARTS)
);



% Time Windows base
constraint forall(i in EVENTS)(
    arrival[i] >= early_time[i] /\
    arrival[i] <= late_time[i]
);

%Time Consistency with reset at vehicle change
constraint forall(i in EVENTS)(
    if i in ENDS then
        %I'm changing vehicle: The new vehicle starts fresh from its early_time
        arrival[next[i]] >= early_time[next[i]]
    else
        % SAME VEHICLE: Propagate time normally
        arrival[next[i]] >= arrival[i] + service[i] + real_time[node_location[i], node_location[next[i]]]
    endif
);

% Precedences and Ride Time 
constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] >= arrival[i] + service[i] + real_time[node_location[i], node_location[i+N_USERS]] /\ 
    arrival[i + 3*N_USERS] >= arrival[i + 2*N_USERS] + service[i+2*N_USERS] + real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]]
);

constraint forall(i in 1..N_USERS)(
    arrival[i + N_USERS] < arrival[i + 2*N_USERS]
);

% Max Ride Time 
constraint forall(i in 1..N_USERS)(
    % Outbound
    arrival[i + N_USERS] <= 
    arrival[i] + service[i] + (real_time[node_location[i], node_location[i+N_USERS]] * 2) + 30 
    /\
    % Inbound
    arrival[i + 3*N_USERS] <= 
    arrival[i + 2*N_USERS] + service[i+2*N_USERS] + (real_time[node_location[i+2*N_USERS], node_location[i+3*N_USERS]] * 2) + 30
);

% Reporting
constraint forall(i in 1..N_USERS)(
    ride_time_outbound[i] = arrival[i + N_USERS] - arrival[i] - service[i] /\
    ride_time_inbound[i] = arrival[i + 3*N_USERS] - arrival[i + 2*N_USERS] - service[i+2*N_USERS]
);

%Capacity constraints with reset at vehicle change
constraint forall(k in STARTS)(load[k] = 0);


constraint forall(i in EVENTS)(
    if i in ENDS then
        % I'm changing vehicle: The new vehicle starts empty
        load[next[i]] = 0 
    else
        % SAME VEHICLE: Accumulate load
        load[next[i]] = load[i] + demand[next[i]]
    endif
);


%Symmetry Breaking:
%Fix the first vehicle to serve the first user (both outbound and inbound) to break symmetries between identical vehicles.
constraint vehicle[1] = 1;

%Lexicographical ordering of vehicles for the first K events to break symmetries in vehicle assignments.
constraint value_precede_chain([i | i in 1..K], [vehicle[i] | i in TotalTrip]);


%Solve 

var int: total_dist = sum(i in TotalTrip union STARTS)(
    real_dist[node_location[i], node_location[next[i]]]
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
    "==========================================================\n",
    "DARP RESULTS (GIANT TOUR)\n",
    "==========================================================\n",
    "Total Distance: " ++ show(total_dist) ++ "m\n\n",
    
    "--- USER DETAILS ---\n"
] ++
[ 
    "User " ++ show(i) ++ ":\n" ++
    "  Vehicle: " ++ show(vehicle[i]) ++ "\n" ++
    "  OUTBOUND : Pick " ++ show(arrival[i]) ++ " -> Drop " ++ show(arrival[i+N_USERS]) ++ 
    " (Ride: " ++ show(ride_time_outbound[i]) ++ " min)\n" ++
    "  RETURN: Pick " ++ show(arrival[i+2*N_USERS]) ++ " -> Drop " ++ show(arrival[i+3*N_USERS]) ++ 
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