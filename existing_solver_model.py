import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from people_availability_snapshot import get_job_machine_dataset, safe_load_json, is_json_complete
from docplex.cp.model import *
import argparse
import json
from sqlalchemy import create_engine
import psycopg2 
import io
from collections import defaultdict
import networkx as nx
from psycopg2.extras import RealDictCursor
from fastapi import HTTPException


#dataset = {"jobs": rows}
#dataset["machines"] = [f"Leg{i+1}" for i in range(5)]


# Example: {'job_name': 'JobA', 'duration_on_Leg1': 50, 
#           'duration_on_Leg2': 70, 'precedence': None, 
#           'duration_on_Leg3': 53, 'duration_on_Leg4': 18, 
#           'duration_on_Leg5': 17}


######################################################################################
######################################################################################

def run_scheduling_model(data):
    mdl = CpoModel()
    constraints_registry = []
    
    # Create interval variables for each job on each machine (V6 style)
    job_vars = {}
    job_alts = {}


    # Step 1: Create alternatives
    for j in data["jobs"]:
        alts = []
        for m in data["machines"]:
            alts.append(
                mdl.interval_var(
                    name=f"{j['job_name']}_{m}",
                    size=j[f"duration_on_{m}"],
                    optional=True
                )
            )
        job_alts[j['job_name']] = alts

    
    # Step 2: Enforce exactly one machine per job
    for j in data["jobs"]:
        job_vars[j['job_name']] = mdl.interval_var(name=j['job_name'])
        mdl.add(mdl.alternative(
            job_vars[j['job_name']],
            job_alts[j['job_name']]
        ))
        constraints_registry.append({
            "name": f"alternative_{j['job_name']}",
            "type": "alternative",
            "variables": [v.get_name() for v in job_alts[j['job_name']]]+[job_vars[j['job_name']].get_name()]
        })

    # No-Overlap Constraint
    for m in data["machines"]:
        mdl.add(mdl.no_overlap([job_alts[j['job_name']][data["machines"].index(m)] for j in data["jobs"]]))
        constraints_registry.append({
            "name": f"no_overlap_{m}",
            "type": "no_overlap",
            "variables": [v.get_name() for v in [job_alts[j['job_name']][data["machines"].index(m)] for j in data["jobs"]]]
        })
            
    # Force all jobs to be present (can be relaxed later)
    #for var in job_vars.values():
     #   mdl.add(mdl.presence_of(var))
        
    # Add Precedence Relations (The "necessities" mentioned in the meeting)
    for j in data["jobs"]:
        if j["precedence"]:
            mdl.add(mdl.end_before_start(job_vars[j["precedence"]], job_vars[j["job_name"]]))
            constraints_registry.append({
                "name": f"precedence_{j['job_name']}",
                "type": "precedence",
                "variables": [job_vars[j["precedence"]].get_name(), job_vars[j["job_name"]].get_name()]
            })
    
    # Objective: minimize makespan
    #makespan = mdl.max(mdl.end_of(v) for v in job_vars.values())
    #mdl.maximize(makespan) ###########???????

    makespan = mdl.max(
        mdl.end_of(alt)
        for alts in job_alts.values()
        for alt in alts
    )
    mdl.minimize(makespan)

    
    # Solve
    sol = mdl.solve(log_output=True)
    return mdl, sol, job_alts, job_vars, constraints_registry

######################################################################################
######################################################################################

def extract_full_results(sol, job_alts, job_vars, dataset):
    schedule, legend = [], [] 
    for j in dataset["jobs"]:
        alts = job_alts[j['job_name']]
        chosen = None
        for i, v in enumerate(alts):
            if sol.get_var_solution(v).is_present():
                chosen = i
                break
        legend.append(chosen)

    for name, var in job_vars.items():
        itv = sol.get_var_solution(var)
        if itv and itv.is_present():
            schedule.append({
                "Task": name,
                "Start": itv.get_start(),
                "End": itv.get_end()#,
                #"Resource": dataset["machines"][]  #"Machine1"
            })
    legend = [dataset["machines"][ind] for ind in legend]
    return schedule, legend

######################################################################################
######################################################################################

def plot_gantt(schedule):
    
    fig, ax = plt.subplots()
    for i, task in enumerate(schedule):
        ax.broken_barh([(task["Start"], task["End"] - task["Start"])], 
                       (i*10, 9), facecolors='blue')
    
    ax.set_yticks([i*10 + 5 for i in range(len(schedule))])
    ax.set_yticklabels([t["Task"] for t in schedule])
    plt.xlabel("Time units")
    plt.show()
colours = ["blue", "green"]



def plot_gantt_with_machine_legend(schedule, legend):
    fig, ax = plt.subplots()
    for i, task in enumerate(schedule):
        ax.broken_barh([(task["Start"], task["End"] - task["Start"])], 
                       (i*10, 9), label=legend[i])
    
    ax.set_yticks([i*10 + 5 for i in range(len(schedule))])
    ax.set_yticklabels([t["Task"] for t in schedule])
    plt.xlabel("Time units")
    plt.show()


######################################################################################
######################################################################################


"""
if __name__ == "__main__":
    import sys
    print("ARGS RECEIVED:", sys.argv)
    
    parser = argparse.ArgumentParser(description="Solve scheduling problem")
    parser.add_argument("--output", type=str, required=True)
    args = parser.parse_args()

    sol, job_alts, job_vars = run_scheduling_model(dataset)
    schedule, legend = extract_full_results(sol, job_alts, job_vars, dataset)
    plot_gantt_with_machine_legend(schedule, legend)

    print("Assignment to machines:", legend)
    print("Schedule:", schedule, sep="\n")

    solution = {
        "schedule": schedule,
        "job_machine_assignment": legend,
        "status": "optimal" if sol else "no_solution",
        "objective": sol.get_objective_value() if sol else None
    }

    # 🔥 Ensure directory exists
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    if args.output:
        with open(args.output, "w") as f:
            json.dump(solution, f, indent=4)
        print(f"Solution written to {args.output}")
    else:
        print("No output file specified")
"""


"""
Layer 2 — solver explanation artifacts is the most critical and most overlooked layer. After every CPLEX solve, you need to extract and persist: the IIS (Irreducible Infeasible Set) when a day is infeasible — this is the exact minimal set of constraints that together cause the impossibility, not a guess; constraint slack values for all soft/relaxed constraints (a slack near zero means you were almost violated, which is your risk signal); and dual prices / shadow prices from the LP relaxation, which tell you the marginal cost of each constraint — useful for questions like "which constraint is blocking the most allocations?" CPLEX has a native refineConflict() API for IIS extraction. Store these keyed by (run_id, date).
Layer 3 — operational data snapshots is what the people-agent and tools-agent fetched, stored verbatim per run. Not just the final answer but the raw structured data: who was available, what hours, what skills certified, what tools were in maintenance, capacity per line slot. Store this as structured records in a relational table, not just embedded in vectors. When the user asks "why no allocation on Monday?", you need to do an exact lookup for that day — semantic search alone won't give you the right numbers.
Layer 4 — agent execution traces is your audit log: which agent was invoked when, what it returned, what the orchestrator decided, and any human overrides. This lets the agent answer "was the data actually fetched for that date, or was there a fetch failure?" — a real source of unexplained gaps.
"""

if __name__ == "__main__":
    import sys
    print("ARGS RECEIVED:", __import__("sys").argv)
    print("RUNNING FILE:", os.path.abspath(__file__))

    parser = argparse.ArgumentParser(description="Solve scheduling problem")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True) #type=str omitted???
    args = parser.parse_args()

    print("Writing solution to:", args.output)
    #print("")
    """
    👉 ❌ This is BAD design
    Why:
    Solver should be pure compute
    DB should be in API layer
    """

    # do an API call? No, we can't do that.
    # do a DB call? Yes, we can do that.
    # do a file read? Yes, we can do that.
    # ....or, we can pass the data from the API call to the solver.
    # Here's how: 

    # Read input data
    if args.input:
        with open(args.input, "r") as f:
            dataset = json.load(f)
    else:
        dataset = get_job_machine_dataset()
    dataset = {"jobs": dataset}
    dataset["machines"] = [f"Leg{i+1}" for i in range(5)]
    
    #dataset["people_availability"] = get_people_availability()
    
    mdl, sol, job_alts, job_vars, constraints_registry = run_scheduling_model(dataset)
    schedule, legend = extract_full_results(sol, job_alts, job_vars, dataset)
    

    print("Assignment to machines:", legend)
    print("Schedule:", schedule, sep="\n")

    solution = {
        "schedule": schedule,
        "job_machine_assignment": legend,
        "status": "optimal" if sol else "no_solution",
        "objective": sol.get_objective_value() if sol else None,

        # 🔥 ADD THIS BLOCK
        "solver_metrics": {
            "solve_time": sol.get_solve_time() if hasattr(sol, 'get_solve_time') else "N/A",
            "failures": sol.get_info("NumberOfFails") if hasattr(sol, 'get_info') else "N/A",
            "branches": sol.get_info("NumberOfBranches") if hasattr(sol, 'get_info') else "N/A"
        }
    }
    
 
    # Add this before the parser block
    # For Layer 2

    # What you want (IIS, slacks, duals) is not reliably extractable from logs.
    # Instead, you should modify your solver script to persist those values to the JSON output.
    # For example:
    # solution = {
    #     "schedule": schedule,
    #     "job_machine_assignment": legend,
    #     "status": "optimal" if sol else "no_solution",
    #     "objective": sol.get_objective_value() if sol else None,
    #     "iis": sol.get_iis() if sol else None,
    #     "slacks": sol.get_slacks() if sol else None,
    #     "duals": sol.get_duals() if sol else None
    # }

    # Alternatively, you could extract these directly from the solver API (docplex / CPLEX) and then persist them as artifacts (JSON) — just like you did with the solution.
    # For example, if you have a constraint `c`:
    # slack = sol.get_constraint_slack(c)
    # dual = sol.get_constraint_dual(c)

    # What we need is something like
    # {
    #   "run_id": "...",
    #   "status": "optimal | infeasible",
    #   "objective": 70,
    #   "iis": [...],
    #   "slacks": [...],
    #   "duals": [...]
    #}
    

    if sol:
        solver = CpoSolver(mdl)
        for solv in solver:
            solv.write() # what this does is it writes the solution to a file. Which file, you ask? I say, the one specified in the output argument of the script. 
        solver.solve()
        sol_ = solver.get_last_solution()


        print("\n--- Constraint Analysis ---")
        #analyze_constraints(job_id, sol, job_alts, job_vars)  # You'll need to add this function
        # ... and then use the solution to analyze the constraints?
        #mdl.refine_conflict()
        conflict = mdl.refine_conflict() # not solver.refine_conflict() as it is not available???
        #iis = []
        #if conflict:
        #    for ct in conflict.iter_conflicts():
        #        iis.append({
        #            "constraint": str(ct.get_constraint()),
        #            "status": str(ct.get_conflict_status())
        #        })
        iis = [] #
        if conflict.is_conflict():
            for ct in conflict:
                iis.append({
                    "constraint": str(ct),
                    "status": "in_conflict"
                })
            solution['conflict_status'] = conflict.get_conflict_status()
            solution['member_constraints'] = conflict.get_member_constraints()
            solution['member_variables'] = conflict.get_member_variables()
            solution['possible_constraints'] = conflict.get_possible_constraints()
            solution['possible_variables'] = conflict.get_possible_variables()


    else:
        iis = []
    # iis stands for Irreducible Infeasible Set
    slacks = []
    # Note: Dual prices / shadow prices are not available in CP Optimizer

    for v in mdl.get_all_variables():
        if "slack" in v.get_name():
            val = sol.get_value(v)
            slacks.append({
                "constraint": v.get_name(),
                "slack": val,
                "risk": "high" if val > 0 else "none"
            })

    solution['explanations'] = {
        "iis": iis,
        "slacks": slacks,
        #"duals": duals
    }
    ### How to list all the constraints in the log? No-overlap, alternative etc.?
    #for c in mdl.get_constraints():
        # Will this get written to the log file? or the json file? 
        # 
        #print("Constraint:",c)

    #cr = conflict_refiner.ConflictRefiner()
    # Refine conflict directly from the model
    print("\nRefine conflict directly from the model")
    conflict_result = mdl.refine_conflict()

    # Display results
    print("\n=== Irreducible Inconsistent Subsystem (IIS) ===")
    conflict_result.print_conflict()
    
    #conflict_result = cr.refine_conflict(mdl)
    
    #print("\n=== Irreducible Inconsistent Subsystem (IIS) List ===")
    #for conflict in conflict_result.iter_conflicts():
        # This gives you the specific constraint names to explain to the user
        #print(f"Conflict found in: {conflict.element.name}")
    
    print(conflict_result)

    plot_gantt_with_machine_legend(schedule, legend)


    # A dependency graph for the constraint programming problem
    graph = defaultdict(set)
    variables_registry = defaultdict(lambda: {"constraints": []})

    for ct in constraints_registry:
        vars_in_ct = ct["variables"]
        for v in vars_in_ct:
            variables_registry[v]["constraints"].append(ct) #(i) number of constraints that a certain variable participates in
        for v1 in vars_in_ct:
            for v2 in vars_in_ct:
                if v1 != v2: #(ii) num of constraints a variable shares with other variables?
                    graph[v1].add(v2)

    if sol is None:
        #refine conflict?
        conflict = mdl.refine_conflict()
        iis = []
        if conflict.is_conflict():
            for ct in conflict:
                iis.append({
                    "constraint": str(ct),
                    "status": "in_conflict"
                })
                if ct["name"] in iis:
                    ct["in_conflict"] = True


    # importance: means how important is the constraint? measured by number of variables in the constraint
    # why are importance and variable_count values all zero? because 
    # the solution is not optimal??? What???

    # Degree Heuristic: Importance of a variable can be measured 
    # by the number of 
    # constraints a variable shares with other unassigned variables. 
    # A variable with a high degree is "central" to the problem, 
    # and its assignment will propagate more restrictions throughout 
    # the system.
    if sol is not None:
        #for v in mdl.get_all_variables():
        #    if "slack" in v.get_name():
        #        val = sol.get_value(v)
        #        ct["importance"] = val
        # Option A — degree centrality
        importance = {
            var: len(neighbors)
            for var, neighbors in graph.items() # (ii) number of constraints a variable shares with other variables
        }

        for var in variables_registry:
            # importance is keyed by variable name (str), not by the list of variables
            # ct["name"] is constraint name, not variable name
            variables_registry[var]["importance"] = importance.get(var, 0) # (ii) number of constraints a variable shares with other variables

        # Option B — constraint size
        var_count = defaultdict(int)

        for ct in constraints_registry:
            for v in ct["variables"]:
                var_count[v] += 1 # purpose is to count the number of variables in each constraint
        #constraint["variable_count"] = len(constraint["variables"])
            #ct["variable_count"] = var_count.get(ct["variables"], 0)
            ct["variable_count"] = len(ct["variables"]) # (iii) number of variables in a certain constraint

        # Option C — constraint weight (if you have weights)
        # for ct in constraints_registry:
        #     ct["weight"] = ct.get("weight", 1)

        # Option D - critical path (best for scheduling)
        # requires critical path analysis (not built-in to docplex)
        # you can implement it using networkx on the constraint graph
        # or use a dedicated library like python-constraint
        # For now, let's stick to degree centrality and constraint size
        # We should try to use the slack values to determine the importance of the constraints
        # The higher the slack value, the more important the constraint
        
    solution['constraints'] = constraints_registry
    solution['variable_registry'] = variables_registry
    #solution['dependency_graph'] = graph  # DO SOMETHING LATER
    # Convert to NetworkX graph
    G = nx.Graph(graph)

    # Find connected components
    components = list(nx.connected_components(G))

    # Map each variable to its component ID
    var_to_component = {}
    for i, component in enumerate(components):
        for var in component:
            var_to_component[var] = i

    # Group constraints by component
    component_constraints = defaultdict(list)
    for ct in constraints_registry:
        vars_in_ct = ct["variables"]
        if not vars_in_ct:
            continue
        
        # All variables in a constraint belong to the same component
        component_id = var_to_component[vars_in_ct[0]]
        component_constraints[component_id].append(ct)

    # Build the component graph
    component_graph = defaultdict(set)
    for ct in constraints_registry:
        vars_in_ct = ct["variables"]
        if len(vars_in_ct) < 2:
            continue
        
        # Add edges between all pairs of variables in the constraint
        for i in range(len(vars_in_ct)):
            for j in range(i + 1, len(vars_in_ct)):
                v1 = vars_in_ct[i]
                v2 = vars_in_ct[j]
                
                comp1 = var_to_component[v1]
                comp2 = var_to_component[v2]
                
                if comp1 != comp2:
                    component_graph[comp1].add(comp2)
                    component_graph[comp2].add(comp1)

    # Convert to NetworkX graph
    component_graph_nx = nx.Graph(component_graph)

    # Find connected components (should be single nodes if graph is correct)
    component_nodes = list(component_graph_nx.nodes())

    # For each component, find the critical constraints
    critical_constraints = {}
    for node in component_nodes:
        # Get all constraints for this component
        constraints = component_constraints[node]
        
        # Build a sub-model with only these constraints
        sub_mdl = mdl.clone()
        
        # Remove all other constraints
        for ct in mdl.get_constraints():
            if ct not in constraints:
                sub_mdl.remove(ct)
        
        # Solve the sub-model
        sub_sol = sub_mdl.solve(log_output=False)
        
        # Check if still infeasible
        if sub_sol and sub_sol.get_status() == "INFEASIBLE":
            # Refine conflict in sub-model
            conflict = sub_mdl.refine_conflict()
            
            # Get critical constraints (those in the conflict)
            critical = []
            if conflict:
                for ct in conflict:
                    critical.append({
                        "constraint": str(ct),
                        "status": "in_conflict"
                    })
            
            critical_constraints[node] = {
                "component_id": node,
                "constraints": constraints,
                "critical_constraints": critical,
                "num_constraints": len(constraints),
                "num_critical": len(critical)
            }
    solution['critical_constraints'] = critical_constraints
    # Store the component graph as a plain JSON-serialisable dict-of-lists
    # (NetworkX Graph objects are not JSON-serialisable and would crash json.dump)
    solution['component_graph'] = {
        str(node): [str(n) for n in component_graph_nx.neighbors(node)]
        for node in component_graph_nx.nodes()
    }
    # 🔥 Ensure directory exists
    #os.makedirs(os.path.dirname(args.output), exist_ok=True)
    """
    tmp_file = args.output + ".tmp"

    with open(tmp_file, "w") as f:
        json.dump(solution, f, indent=4)

    os.replace(tmp_file, args.output)  # atomic move
    """
    if args.output:
        with open(args.output, "w") as f:
            json.dump(solution, f, indent=4)
        print(f"Solution written to {args.output}")
        print("Solution successfully written.")
    else:
        print("No output file specified")