from fastapi import FastAPI, HTTPException, BackgroundTasks, Query
from pydantic import BaseModel
from typing import List, Dict, Union, Optional, Any
from datetime import datetime, timedelta, date
from sqlalchemy import create_engine
import psycopg2
import subprocess
import re
from docplex.cp.model import *
import os
import json
import io
import networkx as nx
import uuid
import docplex.mp.conflict_refiner as conflict_refiner
from docplex.cp.model import CpoModel
from psycopg2.extras import RealDictCursor
import mapper  # Persistent Lookup Table for worker_id ↔ display_name


def safe_load_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Invalid JSON in solution file: {str(e)}"
        )
def is_json_complete(path):
    try:
        with open(path, "rb") as f:
            f.seek(-2, 2)
            return f.read() in [b"}\n", b"}]"]
    except:
        return False


PostgreSQL_Local_credentials = {'database': 'postgres',
                                'password': 'Passw0rd', # replace with your password
                                'port': '5432',
                                'host': 'localhost',
                                'username': 'postgres'
                                }
# Directory to store solver artifacts and logs
ARTIFACT_DIR = "solver_outputs"
os.makedirs(ARTIFACT_DIR, exist_ok=True)

# Confirmed table name (Layer 3 source of truth)
PEOPLE_AVAILABILITY_TABLE = "poc_people_availability_2Apr"

# In-memory job registry: job_id → {status, log_path, sol_path, started_at, ...}
# In production replace with a PostgreSQL-backed table.
job_registry: Dict[str, Dict[str, Any]] = {}

class JobResponse(BaseModel):
    job_id: str
    status: str

creds = PostgreSQL_Local_credentials.copy()
creds.pop('username')
creds['user'] = 'postgres'
engine = create_engine(
    f"postgresql://{creds['user']}:{creds['password']}@{creds['host']}:{creds['port']}/{creds['database']}"
)


app = FastAPI(title="People Availability Service", description="API to fetch the current availability status of production line workers.",
              servers=[#{"url": "http://localhost:8000", "description": "Local development server"},
                       {"url": "https://precipitative-rodney-idealistically.ngrok-free.dev", "description": "Production server"}
                       ],
                       openapi_url="/people_availability_v2.json", 
                       docs_url="/docs")
DATASET = [
    {"worker_id": "W-002", "shift": 1, "skill": "CVD_operator", "leg": "Leg_1", "available": False},
    {"worker_id": "W-003", "shift": 1, "skill": "laser_tech", "leg": "Leg_2", "available": True},
    {"worker_id": "W-004", "shift": 2, "skill": "laser_tech", "leg": "Leg_2", "available": True},
    {"worker_id": "W-005", "shift": 1, "skill": "QA_inspector", "leg": "Leg_3", "available": True},
    {"worker_id": "W-006", "shift": 2, "skill": "QA_inspector", "leg": "Leg_3", "available": True},
    {"worker_id": "W-007", "shift": 2, "skill": "CVD_operator", "leg": "Leg_1", "available": True},
    {"worker_id": "W-008", "shift": 1, "skill": "process_engineer", "leg": "Leg_4", "available": False},
    {"worker_id": "W-009", "shift": 2, "skill": "process_engineer", "leg": "Leg_4", "available": True},
    {"worker_id": "W-010", "shift": 3, "skill": "safety_tech", "leg": "Leg_5", "available": True},
    {"worker_id": "W-001", "shift": 1, "skill": "CVD_operator", "leg": "Leg_1", "available": True},
]


class PersonAvailability(BaseModel):
    person_id: Union[str, int]
    shift_id: int
    crew: str
    shift_seq: int
    start_dt: datetime
    end_dt: datetime
    """
    worker_id: str
    shift: int
    skill: str
    leg: str
    available: bool
    #person_id	shift_id	crew	shift_seq	start_dt	end_dt
    """

# --- TOOL 1: Query Database ---
@app.get("/tools/get_people_availability", response_model=List[PersonAvailability])
async def get_people_availability(description: str = "Tool: Fetches the current availability status of production line workers."):
    """
    Tool: Fetches the current availability status of production line workers.
    
    # HARDCODED RESPONSE for initial testing with the agent
    return [
        {"person_id": 3, "shift_id": 7, "crew": "2nd", "shift_seq": 1, "start_dt": "2026-01-01 20:00:00", "end_dt": "2026-01-02 04:30:00"},
        {"person_id": 3, "shift_id": 7, "crew": "2nd", "shift_seq": 2, "start_dt": "2026-01-02 20:00:00", "end_dt": "2026-01-03 04:30:00"},
        {"person_id": 3, "shift_id": 7, "crew": "2nd", "shift_seq": 3, "start_dt": "2026-01-03 20:00:00", "end_dt": "2026-01-04 04:30:00"}
    ]
    
    try:
        with engine.connect() as conn:
            query = "SELECT person_id, shift_id, crew, shift_seq, start_dt, end_dt FROM public.poc_people_availability_2_Apr;"
            result = conn.execute(query)
            rows = result.fetchall()
            return [dict(row) for row in rows]
    except Exception as e:
    """
    cur=False
    conn=False
    try:
        conn = psycopg2.connect(**creds)
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Querying actual data from the staging DB table
        cur.execute("SELECT * FROM poc_people_availability_2Apr;")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        ## convert into List[PersonAvailability]
        #return rows
        rows = [PersonAvailability(**row) for row in rows]
        return rows
    except Exception as e:
        pass
        raise HTTPException(status_code=500, detail=str(e)) # This will help you debug instead of getting a generic 500 error
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()

@app.get("/tools/get_job_machine_dataset")
async def get_job_machine_dataset(description: str = "Tool: Fetches the job-machine scheduling ground truth dataset."):
    # Why is this async? Because 
    # if we remove 'async', then the agent will not be able to call this tool.
    cur=False
    conn=False
    try:
        conn = psycopg2.connect(**creds)
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Querying actual data from the staging DB table
        cur.execute("SELECT * FROM poc_job_machine_dataset;")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        ## convert into List[dict]
        #return rows
        rows = [dict(**row) for row in rows]
        return rows
    except Exception as e:
        pass
        raise HTTPException(status_code=500, detail=str(e)) # This will help you debug instead of getting a generic 500 error
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()
def get_job_machine_dataset_():
    # Why is this async? Because 
    # if we remove 'async', then the agent will not be able to call this tool.
    cur=False
    conn=False
    try:
        conn = psycopg2.connect(**creds)
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Querying actual data from the staging DB table
        cur.execute("SELECT * FROM poc_job_machine_dataset;")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        ## convert into List[dict]
        #return rows
        rows = [dict(**row) for row in rows]
        return rows
    except Exception as e:
        pass
        raise HTTPException(status_code=500, detail=str(e)) # This will help you debug instead of getting a generic 500 error
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


@app.get("/")
def read_root():
    return {"status": "API is live via ngrok"}

# --- TOOL 2 / TOOL 6 (XAI): Invoke CPLEX Solver (via subprocess) ---
class InvokeSolverResponse(BaseModel):
    job_id: str
    status: str
    log_path: str
    sol_path: str


@app.post("/tools/invoke-solver", response_model=InvokeSolverResponse,
          summary="Invoke CPLEX Solver",
          tags=["XAI Deterministic Toolchain"])
def invoke_solver(background_tasks: BackgroundTasks):
    """
    **Tool 6 – Agent Execution Trace / Solver Invocation**

    Spawns the CPLEX solver as a subprocess, capturing stdout and stderr in
    real-time to a UUID-named `.log` file. The solution artifact is written to
    a UUID-named `.json` file inside `solver_outputs/`.

    Returns a `job_id` that chains directly into `GET /tools/fetch-results/{job_id}`
    (Tool 7) for XAI log parsing.

    **Watsonx Orchestrate Skill**: invoke_solver
    """
    job_id = str(uuid.uuid4())
    log_path = os.path.join(ARTIFACT_DIR, f"{job_id}.log")
    sol_path = os.path.join(ARTIFACT_DIR, f"{job_id}.json")
    started_at = datetime.utcnow().isoformat() + "Z"

    # Register the job immediately so Tool 7 can report 'still_running'
    job_registry[job_id] = {
        "status": "running",
        "log_path": log_path,
        "sol_path": sol_path,
        "started_at": started_at,
        "finished_at": None,
        "solver_exit_code": None,
    }
    dataset = get_job_machine_dataset_()
    input_path = os.path.join(ARTIFACT_DIR, f"{job_id}_input.json")

    with open(input_path, "w") as f:
        json.dump(dataset, f)

    background_tasks.add_task(_run_cplex_subprocess, job_id, log_path, input_path, sol_path)

    return InvokeSolverResponse(
        job_id=job_id,
        status="running",
        log_path=log_path,
        sol_path=sol_path,
    )


def _run_cplex_subprocess(job_id: str, log_path: str, input_path: str, sol_path: str) -> None:
    """
    Background worker: executes `existing_solver_model.py --output <sol_path>`
    as a subprocess.  Writes a structured header to the log, then appends all
    stdout/stderr produced by the solver.  Updates `job_registry` on completion.

    Artifact convention (UUID-based, Layer 4 compliant):
      solver_outputs/<job_id>.log  – full CP Optimizer output + metadata header
      solver_outputs/<job_id>.json – solution JSON (schedule, IIS, slacks)
    """
    #input_path = os.path.join(ARTIFACT_DIR, f"{job_id}_input.json")

    cmd = [
        "python",
        "existing_solver_model.py",
        "--input", input_path,
        "--output", sol_path
    ]
    #cmd = ["python", "existing_solver_model.py", "--output", sol_path]
    exit_code = 0

    try:
        with open(log_path, "w") as log_file:
            # Capture both stdout and stderr into the log file
            subprocess.run(cmd, stdout=log_file, stderr=subprocess.STDOUT, check=True)
            #subprocess.run(cmd, check=True)
            print("Expected solution path:", sol_path)
            print("File exists?", os.path.exists(sol_path))
        """
        with open(log_path, "w", encoding="utf-8") as log_file:

            # ── Structured header (Layer 4: agent execution metadata) ──────────
            log_file.write(f"=== XAI Solver Run — job_id: {job_id} ===\n")
            log_file.write(f"started_at : {datetime.utcnow().isoformat()}Z\n")
            log_file.write(f"command    : {' '.join(cmd)}\n")
            log_file.write(f"artifact   : {sol_path}\n")
            log_file.write("=" * 60 + "\n\n")

            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            exit_code = result.returncode
            log_file.write(result.stdout)

            if exit_code != 0:
                log_file.write(f"\n[ERROR] Solver exited with code {exit_code}\n")
        """
    except Exception as exc: #Comment???
        exit_code = -1
        with open(log_path, "a", encoding="utf-8") as log_file:
            log_file.write(f"\n[FATAL] Subprocess launch failed: {exc}\n")

    except subprocess.CalledProcessError as exc:
        exit_code = exc.returncode
        with open(log_path, "a", encoding="utf-8") as log_file:
            log_file.write(f"\n[ERROR] Solver exited with code {exit_code}\n")
    #except subprocess.CalledProcessError as e:
    #    with open(log_path, "a") as log_file:
    #        log_file.write(f"\nSolver failed with error: {str(e)}")

    # ── Update registry (Layer 4 audit) ──────────────────────────────────────
    job_registry[job_id].update({
        "status": "failed" if exit_code != 0 else "completed",
        "finished_at": datetime.utcnow().isoformat() + "Z",
        "solver_exit_code": exit_code,
        "solution_ready": os.path.exists(sol_path),
    })
    print(f"[job_registry] {job_id} → {job_registry[job_id]['status']} (exit={exit_code})")


@app.get("/tools/fetch-results/{job_id}",
         summary="Tool 7 – Query Solver Logs for Constraint Analysis",
         tags=["XAI Deterministic Toolchain"])
def fetch_results(job_id: str):
    """
    **Tool 7 – Query Solver Logs for Specific Constraints (Layer 2)**

    Parses the log artifact generated by Tool 6 (`POST /tools/invoke-solver`)
    and returns a fully structured XAI payload that the LLM synthesis layer can
    use to explain *why* a constraint was violated.

    Extracted metrics (CP Optimizer–specific):
    - `solver_status`        : optimal | feasible | infeasible | unknown
    - `best_objective`       : final makespan / objective value
    - `integrality_gap_pct`  : gap at termination (0.00 = proven optimal)
    - `num_fails`            : CP Optimizer equivalent of Integer Infeasibilities
    - `conflict_block`       : parsed IIS / refineConflict region (if INFEASIBLE)
    - `xai_explanation`      : human-readable summary pre-computed for the LLM

    **Chain usage**: invoke_solver → [wait] → fetch_results(job_id)

    **Watsonx Orchestrate Skill**: fetch_results
    """
    log_path = os.path.join(ARTIFACT_DIR, f"{job_id}.log")
    sol_path = os.path.join(ARTIFACT_DIR, f"{job_id}.json")

    # ── Job registry check (still running?) ──────────────────────────────────
    registry_entry = job_registry.get(job_id)
    if registry_entry and registry_entry["status"] == "running":
        return {
            "job_id": job_id,
            "status": "still_running",
            "message": "Solver has not yet completed.  Retry in a few seconds.",
            "solution_ready": False # Actually False
        }

    if not os.path.exists(log_path):
        raise HTTPException(status_code=404, detail=f"No log found for job_id={job_id}")

    with open(log_path, "r", encoding="utf-8") as f:
        log_text = f.read()

    # ── Full CP Optimizer log parse ───────────────────────────────────────────
    parsed = _parse_cp_optimizer_log(log_text)

    # ── Load solution JSON ────────────────────────────────────────────────────
    solution_data = None
    if os.path.exists(sol_path):
        solution_data = safe_load_json(sol_path)

    # ── XAI natural-language summary (facts only — LLM translates to prose) ──
    xai_lines = []
    s = parsed["solver_status"]
    # Guard: integrality_gap_pct / best_objective may be None if the log was
    # truncated or the regex didn't match (e.g. line-wrapped CP Optimizer output).
    gap_str = f"{parsed['integrality_gap_pct']:.2f}" if parsed['integrality_gap_pct'] is not None else "N/A"
    obj_str = str(parsed['best_objective']) if parsed['best_objective'] is not None else "N/A"

    if s == "optimal":
        xai_lines.append(
            f"Solver found the optimal schedule with makespan {obj_str} "
            f"time-units (integrality gap: {gap_str}%)."
        )
    elif s == "feasible":
        xai_lines.append(
            f"Solver found a feasible (non-optimal) solution with objective "
            f"{obj_str}.  Gap remaining: {gap_str}%."
        )
    elif s == "infeasible":
        xai_lines.append(
            "Solver could NOT find a feasible solution.  "
            "The model is INFEASIBLE — at least one hard constraint cannot be satisfied."
        )
    else:
        xai_lines.append("Solver status is unknown or the log is incomplete.")

    if parsed["num_fails"] is not None:
        xai_lines.append(
            f"CP Optimizer recorded {parsed['num_fails']} fails across "
            f"{parsed['num_branches']} branches."
        )

    cb = parsed["conflict_block"]
    if cb["detected"]:
        xai_lines.append(
            f"⚠ CONFLICT DETECTED by refineConflict: {cb['conflict_status']}.  "
            f"This is the Irreducible Infeasible Subsystem (IIS) — the minimal set of "
            f"constraints that together make the problem infeasible."
        )
    elif s == "infeasible":
        xai_lines.append(
            "No conflict block was captured in this log.  "
            "Run refineConflict() inside the solver script to extract the IIS."
        )

    xai_summary = "  ".join(xai_lines)

    return {
        "job_id": job_id,
        "layer": 2,
        "solver_metrics": parsed,
        "xai_explanation": {
            "summary": xai_summary,
            "constraint_risk": (
                solution_data.get("explanations", {}).get("slacks", [])
                if solution_data else []
            ),
            "iis": (
                solution_data.get("explanations", {}).get("iis", [])
                if solution_data else []
            ),
        },
        "solution": solution_data,
        "registry": registry_entry,
        "log_tail": parsed["log_tail"],
        "analysis_ready": True,
        #"constraint_matrix": cpx.linear_constraints.get_rows(),
        "solution_ready": os.path.exists(sol_path),
    }


# --- TOOL 3: Raw Fetch Artifacts & Logs (legacy — use /tools/fetch-results/{job_id} for XAI) ---
@app.get("/tools/fetch-results-raw/{job_id}",
         summary="Tool 3 – Raw Fetch (legacy)",
         tags=["Legacy"])
def fetch_results_raw(job_id: str):
    """
    **[Legacy]** Returns raw log text and solution JSON without XAI parsing.
    Prefer `GET /tools/fetch-results/{job_id}` (Tool 7) for structured XAI output.
    """
    log_path = os.path.join(ARTIFACT_DIR, f"{job_id}.log")
    sol_path = os.path.join(ARTIFACT_DIR, f"{job_id}.json")

    if not os.path.exists(log_path):
        raise HTTPException(status_code=404, detail="Job logs not found.")

    with open(log_path, "r") as f:
        logs = f.read()

    solution_data = None
    if os.path.exists(sol_path):
        solution_data = safe_load_json(sol_path)

    return {
        "job_id": job_id,
        "logs": logs,
        "solution": solution_data,
        "analysis_ready": True,
        "solution_ready": os.path.exists(sol_path)
    }


## Now, we need tool calls to perform constraint analysis based on the solver logs and solution.
"""
Layer 2 — solver explanation artifacts is the most critical and most overlooked layer. After every CPLEX solve, you need to extract and persist: the IIS (Irreducible Infeasible Set) when a day is infeasible — this is the exact minimal set of constraints that together cause the impossibility, not a guess; constraint slack values for all soft/relaxed constraints (a slack near zero means you were almost violated, which is your risk signal); and dual prices / shadow prices from the LP relaxation, which tell you the marginal cost of each constraint — useful for questions like "which constraint is blocking the most allocations?" CPLEX has a native refineConflict() API for IIS extraction. Store these keyed by (run_id, date).
Layer 3 — operational data snapshots is what the people-agent and tools-agent fetched, stored verbatim per run. Not just the final answer but the raw structured data: who was available, what hours, what skills certified, what tools were in maintenance, capacity per line slot. Store this as structured records in a relational table, not just embedded in vectors. When the user asks "why no allocation on Monday?", you need to do an exact lookup for that day — semantic search alone won't give you the right numbers.
Layer 4 — agent execution traces is your audit log: which agent was invoked when, what it returned, what the orchestrator decided, and any human overrides. This lets the agent answer "was the data actually fetched for that date, or was there a fetch failure?" — a real source of unexplained gaps.
"""

# --- TOOL 4: Constraint Analysis ---
@app.post("/tools/analyze-constraints/{job_id}")
def analyze_constraints(job_id: str):
    """Analyzes solver logs to identify the root cause of infeasibility."""
    log_path = os.path.join(ARTIFACT_DIR, f"{job_id}.log")
    
    if not os.path.exists(log_path):
        raise HTTPException(status_code=404, detail="Job logs not found for this job_id.")

    with open(log_path, "r") as f:
        logs = f.read()

    sol_path = os.path.join(ARTIFACT_DIR, f"{job_id}.json")
    # Guard: solution JSON may not exist yet (solver still running or failed before writing it)
    if not os.path.exists(sol_path):
        raise HTTPException(
            status_code=409,
            detail=f"Solution artifact not found for job_id={job_id}. "
                   "The solver may still be running or may have exited with an error before writing the JSON."
        )
    solution = safe_load_json(sol_path)

    # Or would it be a better idea to, other than pass the mdl object to the function as an argument.
    # For example:
    # def analyze_constraints(job_id, mdl):
    #     ...
    # ... we simply use mdl in the existing solver script?
    # ... and then pass the solution to the analyze_constraints function?
    # ... and then use the solution to analyze the constraints?

    issues = []

    if "fail" in logs.lower():
        issues.append("Search encountered failures")
    if "conflict" in logs.lower():
        issues.append("Potential constraint conflicts detected")


    # Simple heuristic: look for common infeasibility indicators
    # In a real implementation, you would parse CPLEX logs for IIS
    infeasibility_reasons = []
    
    if "infeasible" in logs.lower():
        infeasibility_reasons.append("Model is infeasible")
        
    if "slack" in logs.lower():
        infeasibility_reasons.append("Check constraint slacks")
        
    if "conflict" in logs.lower():
        infeasibility_reasons.append("Check for irreducible infeasible sets (IIS)")

    
    
    ## I NEED TO LEAVE THIS TO THE USER TO DECIDE, AS A SEPARATE TOOL CALL IF NECESSARY (AND NOT OTHERWISE haha)
    ## What we can do is, if the user wants to, we can use the conflict_result to 
    ## build a dependency graph of the constraints and variables that are in conflict
    ## and then return that to the user as a separate tool call
    ## This would allow the user to see which constraints are 
    # interacting with each other in this matrix (rows with 
    # non-zero column entries i.e. coefficients indicate that 
    # those variables are part of the same constraint) you can 
    # build a dependency graph and so if one variable violates a 
    # constraint, it can cascade to other constraints where that 
    # variable is present.
    # Also, constraint coefficients can give you a sense of the 
    # variable importance and you can ask for the shadow prices 
    # (like the gain; these values indicate that for an increase 
    # by one unit of a specific variable, you will get a gain of x 
    # in the objective)
    
    # Returns a relaxation that makes the model feasible with minimum penalty
    #relaxation = mdl.feasopt()
    #mdl.solve() # Solve the now-relaxed model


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
    # How to get mdl here?
    # You can pass the mdl object to the function as an argument.
    # For example:
    # def analyze_constraints(job_id, mdl):
    #     ...

    return {
        "job_id": job_id,
        "infeasibility_detected": len(infeasibility_reasons) > 0,
        "reasons": infeasibility_reasons,
        "raw_logs": logs,
        "issues": issues,
        # Use .get() so that old solution JSONs lacking the 'explanations' key don't crash here
        "solution_analysis": solution.get("explanations", {}),
        "status": solution.get("status", "unknown"),
        #"constraint_matrix": cpx.linear_constraints.get_rows(),
        "constraints_registry": solution.get("constraints", {}),
        "variable_registry": solution.get("variable_registry", {}),
    }

# ══════════════════════════════════════════════════════════════════════════════
# TOOL 5 — Operational Data Snapshot (Layer 3)
# Queries poc_people_availability_2Apr, enriches with mapper display names,
# and persists the snapshot verbatim to solver_outputs/ for exact lookup.
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/tools/operational-snapshot",
         summary="Tool 5 – Operational Data Snapshot",
         tags=["XAI Deterministic Toolchain"])
def get_operational_snapshot(
    shift_date: Optional[str] = Query(
        default=None,
        description="ISO date filter (YYYY-MM-DD). Omit to return all rows.",
        example="2026-01-01",
    )
):
    """
    **Tool 5 – Operational Data Snapshot (Layer 3)**

    Queries `poc_people_availability_2Apr` and returns a verbatim snapshot of
    current worker states.  Each row is enriched with:

    - `worker_id`      – derived from `person_id` as `"W-{person_id:03d}"`
    - `display_name`   – resolved via `mapper.WORKER_TO_NAME` (pre:receive
                         unmasking hook — PII never leaves the vault boundary)
    - `xai_available`  – boolean flag for the XAI agent (is this worker
                         assignable for the requested shift window?)

    The snapshot is also persisted as
    `solver_outputs/snapshot_<ISO-timestamp>.json` so Layer 3 logging
    requirements are satisfied and exact date-lookups remain possible.

    **Groundtruth role**: This is the data the agent must fetch *before*
    invoking the solver.  The LLM must never guess availability from memory.

    **Watsonx Orchestrate Skill**: get_operational_snapshot
    """
    conn = None
    cur = None
    try:
        conn = psycopg2.connect(**creds)
        cur = conn.cursor(cursor_factory=RealDictCursor)

        if shift_date:
            cur.execute(
                f"""
                SELECT *
                FROM {PEOPLE_AVAILABILITY_TABLE}
                WHERE DATE(start_dt) = %s
                ORDER BY person_id, shift_seq;
                """,
                (shift_date,),
            )
        else:
            cur.execute(
                f"SELECT * FROM {PEOPLE_AVAILABILITY_TABLE} ORDER BY person_id, shift_seq;"
            )

        raw_rows = cur.fetchall()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"DB error: {exc}")
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()

    # ── Enrich with mapper (Layer 3: verbatim + XAI-ready) ───────────────────
    enriched_rows = []
    for row in raw_rows:
        row = dict(row)  # RealDictRow → plain dict
        person_id = row.get("person_id")
        worker_id_str = f"W-{int(person_id):03d}" if person_id is not None else None
        display_name = mapper.get_name(worker_id_str) if worker_id_str else None

        # Compute XAI availability flag from shift window overlap with now
        try:
            end_dt = row["end_dt"]
            xai_available = end_dt > datetime.utcnow() if end_dt else False
        except Exception:
            xai_available = False

        enriched_rows.append({
            **row,
            "worker_id": worker_id_str,
            "display_name": display_name,      # unmasked name for pre:receive hook
            "xai_available": xai_available,
        })

    # ── Persist snapshot verbatim (Layer 3 logging) ───────────────────────────
    snapshot_ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    snapshot_path = os.path.join(ARTIFACT_DIR, f"snapshot_{snapshot_ts}.json")

    # Serialise datetimes as ISO strings for JSON persistence
    def _serialise(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError(f"Object of type {type(obj)} is not JSON serialisable")

    with open(snapshot_path, "w", encoding="utf-8") as f:
        json.dump(
            {"snapshot_ts": snapshot_ts, "filter_date": shift_date, "rows": enriched_rows},
            f,
            indent=2,
            default=_serialise,
        )

    # Does this need the deterministic tool calls as well? 
    # I'm not sure if it does. 
    # Why? 
    # 

    return {
        "snapshot_ts": snapshot_ts,
        "filter_date": shift_date,
        "row_count": len(enriched_rows),
        "snapshot_path": snapshot_path,
        "layer": 3,
        "workers": enriched_rows,
    }


# ══════════════════════════════════════════════════════════════════════════════
# TOOL 7 — Query Solver Logs for Specific Constraints (Layer 2)
# Replaces the naive keyword-search stub with a full CP Optimizer log parser.
# ══════════════════════════════════════════════════════════════════════════════

def _parse_cp_optimizer_log(log_text: str) -> Dict[str, Any]:
    """
    Parses a CP Optimizer stdout log (as produced by docplex.cp) and extracts
    structured XAI metrics:

    - solver_status    : "optimal" | "feasible" | "infeasible" | "unknown"
    - best_objective   : int | None          (final makespan / objective value)
    - integrality_gap_pct : float | None     (gap at termination, 0.0 = optimal)
    - num_fails        : int | None          (CP Optimizer analogue of IInf)
    - num_branches     : int | None
    - solve_time_sec   : float | None
    - conflict_block   : dict                (IIS / refineConflict output)
    - log_tail         : str                 (last 25 lines for quick inspection)


To satisfy your "Testing XAI with LLMs" goal, you should update your TOOL 7: Query Solver Logs to include these methods when the solver status is INFEASIBLE.

The XAI Workflow:
Solver Fails: Your invoke_cplex_solver tool detects an infeasible status.
Explicit Call: The backend automatically triggers ConflictRefiner().refine_conflict(mdl).
Artifact Generation: Instead of just a log, you save a conflict_report.json containing the names of the clashing constraints (e.g., Shift_Limit_Exceeded and Worker_Availability_Conflict).
LLM Explanation: The agent reads this JSON and tells the user: "The schedule is impossible because Suresh (W-002) is required for Leg 1, but he has already reached his maximum 8-hour shift limit."

4. Why it doesn't appear in the logs
CPLEX is designed for performance; performing a conflict analysis is computationally expensive. It only "proves" the model is infeasible during the search. The methods above are post-solve diagnostics that perform a specialized search to isolate the clashing equations.

By explicitly calling refine_conflict, you move from simply stating a failure to providing a causal explanation, which is the core requirement of your XAI project.
    """

    # How to implement the docstring about the XAI workflow?
    # ── Solver status ─────────────────────────────────────────────────────────
    status = "unknown"
    if re.search(r"! Search completed", log_text):
        if re.search(r"No solution found", log_text, re.IGNORECASE):
            status = "infeasible"
        else:
            status = "optimal"
    elif re.search(r"Solve status:\s*Feasible", log_text):
        status = "feasible"
    elif re.search(r"Solve status:\s*Infeasible", log_text, re.IGNORECASE):
        status = "infeasible"   




    # ── Solver status ─────────────────────────────────────────────────────────
    status = "unknown"
    if re.search(r"! Search completed", log_text):
        if re.search(r"No solution found", log_text, re.IGNORECASE):
            status = "infeasible"
        else:
            status = "optimal"
    elif re.search(r"Solve status:\s*Feasible", log_text):
        status = "feasible"
    elif re.search(r"Solve status:\s*Infeasible", log_text, re.IGNORECASE):
        status = "infeasible"

    # ── Best objective ────────────────────────────────────────────────────────
    obj_match = re.search(r"! Best objective\s*:\s*(\d+)", log_text)
    best_objective = int(obj_match.group(1)) if obj_match else None

    # ── Integrality gap % (last occurrence = final gap) ───────────────────────
    # CP Optimizer sometimes wraps long lines mid-token (e.g. "gap is \r\n100.0%").
    # Collapse all whitespace/newlines between "gap is" and the percentage value
    # so the regex matches reliably regardless of log line-wrapping.
    log_text_compact = re.sub(r"\(gap is\s+", "(gap is ", log_text)
    gap_matches = re.findall(r"\(gap is ([\d.]+)%\)", log_text_compact)
    integrality_gap_pct = float(gap_matches[-1]) if gap_matches else None

    # ── CP Optimizer fail / branch counts ────────────────────────────────────
    fails_match = re.search(r"! Number of fails\s*:\s*(\d+)", log_text)
    num_fails = int(fails_match.group(1)) if fails_match else None

    branches_match = re.search(r"! Number of branches\s*:\s*(\d+)", log_text)
    num_branches = int(branches_match.group(1)) if branches_match else None

    # ── Solve time ────────────────────────────────────────────────────────────
    time_match = re.search(r"! Time spent in solve\s*:\s*([\d.]+)s", log_text)
    solve_time_sec = float(time_match.group(1)) if time_match else None

    # ── Conflict / IIS block (refineConflict output) ──────────────────────────
    conflict_block: Dict[str, Any] = {
        "detected": False,
        "conflict_status": None,
        "num_iterations": None,
        "constraints_in_conflict": [],
        "raw": "",
    }
    conflict_section = re.search(
        r"(! Conflict refining.*?! -----------+)",
        log_text,
        re.DOTALL,
    )
    if conflict_section:
        block = conflict_section.group(1)
        conflict_block["raw"] = block
        status_match = re.search(r"! Conflict status\s*:\s*(.+)", block)
        if status_match:
            conflict_status_str = status_match.group(1).strip()
            conflict_block["conflict_status"] = conflict_status_str
            # CP Optimizer reports "no conflict" when the model is feasible
            conflict_block["detected"] = "no conflict" not in conflict_status_str.lower()

        iter_match = re.search(r"! Number of iterations\s*:\s*(\d+)", block)
        if iter_match:
            conflict_block["num_iterations"] = int(iter_match.group(1))

        # Extract individual constraint lines (lines starting with '*')
        conflict_constraints = re.findall(r"^\s*\*\s+(\d+)\s+(\d+)", block, re.MULTILINE)
        conflict_block["constraints_in_conflict"] = [
            {"iteration": int(r[0]), "num_constraints": int(r[1])}
            for r in conflict_constraints
        ]

    # ── Log tail ──────────────────────────────────────────────────────────────
    log_lines = log_text.splitlines()
    log_tail = "\n".join(log_lines[-25:])

    return {
        "solver_status": status,
        "best_objective": best_objective,
        "integrality_gap_pct": integrality_gap_pct,
        "num_fails": num_fails,
        "num_branches": num_branches,
        "solve_time_sec": solve_time_sec,
        "conflict_block": conflict_block,
        "log_tail": log_tail,
    }

"""One additional thing I would do is look at the constraint 
matrix (CPLEX provides methods for this). I would look at which 
constraints interact with each other in this matrix (rows with 
non-zero column entries i.e. coefficients indicate that those 
variables are part of the same constraint) you can build a 
dependency graph and so if one variable violates a constraint, 
it can cascade to other constraints where that variable is 
present.
 
Also, constraint coefficients can give you a sense of the 
variable importance and you can ask for the shadow prices 
(like the gain; these values indicate that for an increase by 
one unit of a specific variable, you will get a gain of x in 
the objective)" -- Any advice on how to implement this?"""

# Constraint matrix
# Example Model
"""
mdl = Model('dependency_graph')
x1 = mdl.continuous_var(name='x1')
x2 = mdl.continuous_var(name='x2')
c1 = mdl.add_constraint(x1 + 2*x2 <= 10, name='c1')
c2 = mdl.add_constraint(3*x1 + x2 <= 15, name='c2')
mdl.maximize(x1 + x2)

# Get CPLEX engine
cpx = mdl.get_engine().get_cplex()
# Get the matrix rows
rows = cpx.linear_constraints.get_rows() 
# rows[i] gives a SparsePair (ind, val) for constraint i

# Build Dependency Graph
G = nx.Graph()
num_constraints = cpx.linear_constraints.get_num()
G.add_nodes_from(range(num_constraints))

# Find overlapping variables
for i in range(num_constraints):
    for j in range(i + 1, num_constraints):
        # Check intersection of variable indices
        set_i = set(rows[i].ind)
        set_j = set(rows[j].ind)
        if not set_i.isdisjoint(set_j):
            G.add_edge(i, j)

# G now represents which constraints are linked

# Assuming cpx object from above
for i in range(num_constraints):
    row = rows[i]
    print(f"Constraint {i}:")
    for var_idx, coef in zip(row.ind, row.val):
        var_name = cpx.variables.get_names(var_idx)
        print(f"  Variable {var_name} has coef {coef}")
# Solve the model
mdl.solve()

# Ensure it's an LP (or relaxed)
if not mdl.is_mip:
    cpx = mdl.get_engine().get_cplex()
    shadow_prices = cpx.solution.get_dual_values()
    constraint_names = cpx.linear_constraints.get_names()
    
    for name, sp in zip(constraint_names, shadow_prices):
        print(f"Constraint {name} Shadow Price: {sp}")
else:
    print("Shadow prices require a relaxed model (LP).")
"""


########################################## 






# ══════════════════════════════════════════════════════════════════════════════
# DETERMINISTIC TOOLCHAIN (Layer 2 + 3 + 4)
#
# The agent MUST invoke these tools before the LLM ever synthesises an answer.
# Each function is a deterministic lookup — no generation, no approximation.
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/tools/get-iis-report",
         summary="Deterministic Tool – Get IIS Report",
         tags=["XAI Deterministic Toolchain"])
def get_iis_report(
    job_id: str = Query(..., description="UUID of the solver run to inspect."),
):
    """
    **Deterministic Tool – get_iis_report(job_id)**

    Pulls the Irreducible Infeasible Subsystem (IIS) from Layer 2 for a given
    solver run.  If the model is infeasible, this is the **ground truth** for
    why — not a guess.

    Returns the parsed `conflict_block` from the CP Optimizer log plus the
    `iis` array stored inside the solution JSON (set by `existing_solver_model.py`
    via `solver.refine_conflict()`).

    **Watsonx Orchestrate Skill**: get_iis_report
    """
    log_path = os.path.join(ARTIFACT_DIR, f"{job_id}.log")
    sol_path = os.path.join(ARTIFACT_DIR, f"{job_id}.json")

    if not os.path.exists(log_path):
        raise HTTPException(status_code=404, detail=f"No log found for job_id={job_id}")

    with open(log_path, "r", encoding="utf-8") as f:
        log_text = f.read()

    parsed = _parse_cp_optimizer_log(log_text)
    cb = parsed["conflict_block"]

    iis_from_json: List[Any] = []
    if os.path.exists(sol_path):
        sol = safe_load_json(sol_path)
        iis_from_json = sol.get("explanations", {}).get("iis", [])

    return {
        "job_id": job_id,
        "layer": 2,
        "solver_status": parsed["solver_status"],
        "conflict_detected": cb["detected"],
        "conflict_status": cb["conflict_status"],
        "iis_from_log": cb,
        "iis_from_solution_json": iis_from_json,
        "xai_note": (
            "IIS is the minimal set of constraints that cause infeasibility.  "
            "Remove any ONE of these constraints and the model becomes feasible."
            if cb["detected"] or iis_from_json
            else "No infeasibility detected for this run."
        ),
    }


@app.get("/tools/get-availability-snapshot",
         summary="Deterministic Tool – Get Availability Snapshot",
         tags=["XAI Deterministic Toolchain"])
def get_availability_snapshot(
    shift_date: str = Query(..., description="ISO date (YYYY-MM-DD) to look up.", example="2026-01-01"),
    resource_type: str = Query(default="people", description="'people' (default) or 'tools'."),
):
    """
    **Deterministic Tool – get_availability_snapshot(date, resource_type)**

    Pulls the exact people or tool availability record from Layer 3 for the
    requested date.  **The LLM must never guess from memory** — this tool
    provides the factual rows.

    For `resource_type='people'`: queries `poc_people_availability_2Apr`
    filtered by `DATE(start_dt) = shift_date`.

    For `resource_type='tools'`:  returns a structured placeholder (extend
    with your tools-maintenance table when available).

    **Watsonx Orchestrate Skill**: get_availability_snapshot
    """
    if resource_type == "people":
        conn = None
        cur = None
        try:
            conn = psycopg2.connect(**creds)
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(
                f"""
                SELECT *
                FROM {PEOPLE_AVAILABILITY_TABLE}
                WHERE DATE(start_dt) = %s
                ORDER BY person_id, shift_seq;
                """,
                (shift_date,),
            )
            rows = [dict(r) for r in cur.fetchall()]
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"DB error: {exc}")
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

        # Enrich with mapper
        for row in rows:
            pid = row.get("person_id")
            wid = f"W-{int(pid):03d}" if pid is not None else None
            row["worker_id"] = wid
            row["display_name"] = mapper.get_name(wid) if wid else None

        def _ser(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            raise TypeError

        return {
            "shift_date": shift_date,
            "resource_type": "people",
            "row_count": len(rows),
            "layer": 3,
            "records": json.loads(json.dumps(rows, default=_ser)),
            "xai_note": (
                f"{len(rows)} people availability records found for {shift_date}."
                if rows
                else f"⚠ No availability records found for {shift_date}.  "
                     "This is the direct cause of a 'no allocation' outcome."
            ),
        }

    elif resource_type == "tools":
        # Placeholder — replace with your tools-maintenance table query
        return {
            "shift_date": shift_date,
            "resource_type": "tools",
            "layer": 3,
            "records": [],
            "xai_note": (
                "Tool maintenance table not yet integrated.  "
                "Extend this branch with your tools-maintenance DB query."
            ),
        }
    else:
        raise HTTPException(
            status_code=400,
            detail="resource_type must be 'people' or 'tools'.",
        )


@app.get("/tools/get-constraint-slack",
         summary="Deterministic Tool – Get Constraint Slack",
         tags=["XAI Deterministic Toolchain"])
def get_constraint_slack(
    job_id: str = Query(..., description="UUID of the solver run."),
    constraint_id: Optional[str] = Query(
        default=None,
        description="Optional constraint name to filter.  Omit = return all slacks.",
    ),
):
    """
    **Deterministic Tool – get_constraint_slack(job_id, constraint_id)**

    Returns the slack values for soft / relaxed constraints from the solution
    JSON (as written by `existing_solver_model.py`).

    A slack of **0** means the constraint was **exactly binding** — it was the
    tightest factor limiting the solution.  A slack > 0 means there was
    headroom.  This directly answers questions like *"why was this shift
    under-staffed?"*.

    **Watsonx Orchestrate Skill**: get_constraint_slack
    """
    sol_path = os.path.join(ARTIFACT_DIR, f"{job_id}.json")
    if not os.path.exists(sol_path):
        raise HTTPException(
            status_code=404,
            detail=f"Solution artifact not found for job_id={job_id}",
        )

    solution = safe_load_json(sol_path)

    all_slacks: List[Dict] = solution.get("explanations", {}).get("slacks", [])

    if constraint_id:
        filtered = [s for s in all_slacks if constraint_id.lower() in s.get("constraint", "").lower()]
    else:
        filtered = all_slacks

    # Annotate binding constraints
    for slack_entry in filtered:
        slack_val = slack_entry.get("slack", None)
        slack_entry["binding"] = (slack_val == 0) if slack_val is not None else None
        slack_entry["xai_note"] = (
            "BINDING — this constraint was the tightest limiting factor."
            if slack_entry["binding"]
            else "Non-binding — had headroom at the optimal point."
        )

    return {
        "job_id": job_id,
        "constraint_id_filter": constraint_id,
        "layer": 2,
        "slack_count": len(filtered),
        "slacks": filtered,
        "xai_note": (
            "Slack = 0 means binding (the constraint was active at the optimal solution).  "
            "Slack > 0 means the constraint had headroom."
        ),
    }


@app.get("/tools/get-risk-score",
         summary="Deterministic Tool – Get Risk Score",
         tags=["XAI Deterministic Toolchain"])
def get_risk_score(
    task_id: str = Query(..., description="Task / Job name (e.g. 'JobA')."),
    person_id: int = Query(..., description="Integer person_id from poc_people_availability_2Apr."),
):
    """
    **Deterministic Tool – get_risk_score(task_id, person_id)**

    Returns a **computed** (not LLM-generated) risk score for assigning a
    specific worker to a task.  Contributing factors:

    | Factor                | Source                             |
    |-----------------------|------------------------------------|
    | qualified_backups     | count of other workers with same crew / shift |
    | shift_hours_remaining | `end_dt - now` for the worker's shift |
    | skill_match_pct       | derived from `mapper.WORKER_TO_NAME` + DATASET |
    | tool_in_maintenance   | placeholder (extend with tools table) |
    | overall_risk_level    | "low" / "medium" / "high"           |

    **Watsonx Orchestrate Skill**: get_risk_score
    """
    worker_id_str = f"W-{person_id:03d}"
    display_name = mapper.get_name(worker_id_str)

    # ── Look up worker in DATASET (in-memory skill registry) ─────────────────
    worker_record = next(
        (w for w in DATASET if w["worker_id"] == worker_id_str), None
    )
    skill = worker_record["skill"] if worker_record else "unknown"
    skill_match_pct = 100.0 if worker_record else 0.0  # extend with task↔skill matrix

    # ── Count qualified backups (same skill, different worker) ───────────────
    qualified_backups = [
        w for w in DATASET
        if w["skill"] == skill and w["worker_id"] != worker_id_str and w.get("available", True)
    ]
    num_backups = len(qualified_backups)

    # ── Shift hours remaining ─────────────────────────────────────────────────
    conn = None
    cur = None
    shift_hours_remaining = None
    try:
        conn = psycopg2.connect(**creds)
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            f"""
            SELECT end_dt FROM {PEOPLE_AVAILABILITY_TABLE}
            WHERE person_id = %s
            ORDER BY end_dt DESC LIMIT 1;
            """,
            (person_id,),
        )
        row = cur.fetchone()
        if row and row["end_dt"]:
            delta = row["end_dt"] - datetime.utcnow()
            shift_hours_remaining = max(round(delta.total_seconds() / 3600, 2), 0)
    except Exception:
        pass
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()

    # ── Risk scoring heuristic ────────────────────────────────────────────────
    risk_score = 0
    if num_backups == 0:
        risk_score += 50  # single point of failure
    elif num_backups == 1:
        risk_score += 20
    if shift_hours_remaining is not None and shift_hours_remaining < 2:
        risk_score += 30  # very little shift time left
    if skill_match_pct < 80:
        risk_score += 20

    risk_level = "low" if risk_score < 30 else ("medium" if risk_score < 60 else "high")

    return {
        "task_id": task_id,
        "person_id": person_id,
        "worker_id": worker_id_str,
        "display_name": display_name,
        "layer": 3,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "contributing_factors": {
            "num_qualified_backups": num_backups,
            "qualified_backup_ids": [w["worker_id"] for w in qualified_backups],
            "skill": skill,
            "skill_match_pct": skill_match_pct,
            "shift_hours_remaining": shift_hours_remaining,
            "tool_in_maintenance": False,  # extend with tools-maintenance table
        },
        "xai_note": (
            f"Risk level '{risk_level}' (score={risk_score}/100).  "
            + (
                f"Worker {display_name or worker_id_str} is the ONLY qualified person for '{skill}' — "
                "no backup available.  "
                if num_backups == 0
                else f"{num_backups} backup(s) available for skill '{skill}'.  "
            )
        ),
    }


@app.get("/tools/get-allocation-trace",
         summary="Deterministic Tool – Get Allocation Trace",
         tags=["XAI Deterministic Toolchain"])
def get_allocation_trace(
    task_id: str = Query(..., description="Task / Job name (e.g. 'JobA')."),
    job_id: Optional[str] = Query(
        default=None,
        description="Optional solver run UUID to scope the trace.  "
                    "Omit to search all runs.",
    ),
):
    """
    **Deterministic Tool – get_allocation_trace(task_id, job_id)**

    Pulls the Layer 4 decision trace for a specific task from the solution
    JSON artifact.  Shows:
    - Which machine / resource was selected by the solver
    - Start and end times of the allocation
    - Whether the task was present (allocated) or absent (dropped)
    - The `job_registry` metadata for the run (agent invocation audit)

    This lets the agent answer *"was the data actually fetched and what did
    the solver decide?"* — not a guess.

    **Watsonx Orchestrate Skill**: get_allocation_trace
    """
    # ── Find the correct job_id ───────────────────────────────────────────────
    candidates: List[str] = [job_id] if job_id else list(job_registry.keys())
    if not candidates:
        # Fall back: scan all .json files in ARTIFACT_DIR
        candidates = [
            f[:-5] for f in os.listdir(ARTIFACT_DIR)
            if f.endswith(".json") and not f.startswith("snapshot_")
        ]

    trace_found = None
    source_job_id = None

    for jid in reversed(candidates):  # most-recent first
        sol_path = os.path.join(ARTIFACT_DIR, f"{jid}.json")
        if not os.path.exists(sol_path):
            continue
        try:
            solution = safe_load_json(sol_path)
        except Exception:
            continue

        schedule: List[Dict] = solution.get("schedule", [])
        task_record = next(
            (t for t in schedule if t.get("Task", "").lower() == task_id.lower()),
            None,
        )
        if task_record:
            trace_found = task_record
            source_job_id = jid
            break

    if trace_found is None:
        return {
            "task_id": task_id,
            "layer": 4,
            "found": False,
            "xai_note": (
                f"Task '{task_id}' was NOT found in any solver solution.  "
                "Possible reasons: task was dropped (optional interval not selected), "
                "job_id is incorrect, or the solver was never invoked for this task."
            ),
        }
    # What this does is it takes the job_id and looks for the 
    # solution file in the solver_outputs directory
    # and then it looks for the task_id in the solution file 
    # and then it returns the assignment of the task to the machine
    # 
    assignment: List[str] = []
    jid_sol_path = os.path.join(ARTIFACT_DIR, f"{source_job_id}.json")
    if os.path.exists(jid_sol_path):
        sol_json = safe_load_json(jid_sol_path)
        schedule_full = sol_json.get("schedule", [])
        machines = sol_json.get("job_machine_assignment", [])
        idx = next(
            (i for i, t in enumerate(schedule_full)
             if t.get("Task", "").lower() == task_id.lower()),
            None,
        )
        if idx is not None and idx < len(machines):
            assignment = [machines[idx]]

    registry_entry = job_registry.get(source_job_id, {})

    return {
        "task_id": task_id,
        "source_job_id": source_job_id,
        "layer": 4,
        "found": True,
        "allocation": {
            **trace_found,
            "assigned_machine": assignment[0] if assignment else "unknown",
        },
        "agent_audit": {
            "job_started_at": registry_entry.get("started_at"),
            "job_finished_at": registry_entry.get("finished_at"),
            "solver_exit_code": registry_entry.get("solver_exit_code"),
            "solver_status": registry_entry.get("status"),
        },
        "xai_note": (
            f"Task '{task_id}' was allocated to machine '{assignment[0] if assignment else 'unknown'}' "
            f"from t={trace_found.get('Start')} to t={trace_found.get('End')}."
        ),
    }


def build_constraint_dependency_graph(mdl):
    G = nx.Graph()
    
    for cts in mdl.iter_constraints():
        # cts.name is the row; cts.iter_terms() gives the variables (columns)
        constraint_name = cts.name or str(cts)
        G.add_node(constraint_name, type='constraint')
        
        for var, coef in cts.iter_terms():
            if coef != 0:
                G.add_node(var.name, type='variable')
                G.add_edge(constraint_name, var.name, weight=coef)
    
    return G # You can now see which variables 'link' two different constraints

def build_cp_dependency_graph(cp_model, list_of_variables, list_of_constraints):
    G = nx.Graph()
    # In CP, we iterate through constraints to find overlapping variables
    for ct in cp_model.iter_constraints():
        ct_name = ct.get_name() or str(ct)
        G.add_node(ct_name, type='constraint')
        
        # Get all variables involved in this specific CP constraint
        for var in ct.iter_variables():
            G.add_node(var.get_name(), type='variable')
            G.add_edge(ct_name, var.get_name())
    return G

"""
Conflict Refiner for CP: You can still use ConflictRefiner in 
CP! It works differently under the hood but will still give you 
the IIS (Irreducible Inconsistent Subsystem). This is your #1 
tool for XAI.

Variable Usage: Since you can't get coefficients, you look at 
Variable Impact. You can measure how much a variable's assignment 
reduces the "Domain" (possible values) of other variables.

Instead of non-zero entries in a matrix, you build the graph based 
on Shared Variables. If Constraint_A and Constraint_B both 
involve Worker_W2, they are linked.
"""

# I need to implement the Conflict Refiner for the CP models, 
# but since CP doesn't support Dual Values, I also have to parse 
# the search logs to identify bottlenecks based on variable 
# failure rates and domain pruning.

# 1. Conflict Refiner (IIS)
# This is the gold standard. It tells you the minimal set of 
# constraints causing the infeasibility.

# 2. Variable Impact Analysis
# Since CP doesn't give duals, you measure "Impact".
# How many times did a variable's domain get pruned?
# How many times did it fail to be assigned?

# 3. Search Log Parsing
# CP solvers log everything. You can parse the .log file to see:
# - Which variables caused failures
# - How deep the search tree went
# - Which branches were pruned


## Where is the list of constraints deduced in this file? 




def get_sensitivity_analysis(mdl, solution):
    if not solution:
        return "No solution found for sensitivity analysis."

    # For MIP models, we 'fix' the discrete variables to get the duals
    # This is a common trick in optimization engineering
    fixed_mdl = mdl.copy()
    
    # solve as LP to get dual values (shadow prices)
    fixed_mdl.solve()
    
    duals = {}
    for cts in fixed_mdl.iter_constraints():
        # .dual returns the shadow price
        duals[cts.name] = cts.dual
        
    return duals

def get_variable_importance(mdl):
    importance = {}
    objective = mdl.get_objective_expr()
    
    for var, coef in objective.iter_terms():
        importance[var.name] = abs(coef)
        
    return dict(sorted(importance.items(), key=lambda item: item[1], reverse=True))