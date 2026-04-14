import requests

BASE_URL = "http://127.0.0.1:8000"

def get_operational_snapshot():
    return requests.get(f"{BASE_URL}/tools/operational-snapshot").json()

def invoke_solver():
    return requests.post(f"{BASE_URL}/tools/invoke-solver").json()

def fetch_results(job_id):
    return requests.get(f"{BASE_URL}/tools/fetch-results/{job_id}").json()

def get_iis_report(job_id):
    return requests.get(f"{BASE_URL}/tools/get-iis-report", params={"job_id": job_id}).json()

def get_constraint_slack(job_id):
    return requests.get(f"{BASE_URL}/tools/get-constraint-slack", params={"job_id": job_id}).json()

def get_allocation_trace(task_id, job_id):
    return requests.get(
        f"{BASE_URL}/tools/get-allocation-trace",
        params={"task_id": task_id, "job_id": job_id}
    ).json()

def get_risk_score(task_id, person_id):
    return requests.get(
        f"{BASE_URL}/tools/get-risk-score",
        params={"task_id": task_id, "person_id": person_id}
    ).json()
