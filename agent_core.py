from tools_client import *
from artifact_blueprint import build_explanation
import time

def extract_task_from_query(query):
    if query and "Job" in query:
        words = query.split()
        for word in words:
            if word.startswith("Job"):
                return word
    return None

class SchedulerAgent:

    def run(self, user_query):

        print("Step 1: Fetching operational snapshot...")
        snapshot = get_operational_snapshot()

        print("Step 2: Invoking solver...")
        job = invoke_solver()
        job_id = job["job_id"]

        print("Step 3: Waiting for solver to finish...")

        results = {}
        for i in range(15):
            results = fetch_results(job_id)

            if results.get("solution_ready"):
                print("Solver finished.")
                break

            print(f"Retry {i+1}: Solver still running...")
            time.sleep(2)

        else:
            print("Solver did not finish in time.")

        print("DEBUG RESULTS:", results)

        print("Step 4: Analyzing constraints based on status...")
        status = results.get("solver_metrics", {}).get("solver_status") \
                 or results.get("registry", {}).get("status") \
                 or "unknown"

        iis_data = None
        slack_data = None
        trace_data = None
        risk_data = None

        if status == "infeasible":
            print("Detected infeasible → calling IIS tool")
            iis_data = get_iis_report(job_id)

        elif status == "optimal":
            print("Detected optimal → calling slack + trace tools")
            
            slack_data = get_constraint_slack(job_id)
            
            task = extract_task_from_query(user_query) or "JobA"
            trace_data = get_allocation_trace(task, job_id)

            if "risk" in user_query.lower():
                risk_data = get_risk_score(task_id=task, person_id=3)

        print("Step 5: Building explanation...")
        explanation = build_explanation(
            results=results,
            snapshot=snapshot,
            iis=iis_data,
            slacks=slack_data,
            trace=trace_data,
            risk=risk_data
        )

        return explanation
