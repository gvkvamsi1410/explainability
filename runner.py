# runner.py
from fastapi import FastAPI
from pydantic import BaseModel
from mapper import get_worker_id
from masker import global_masker
from data import get_worker_data
from llm_simulator import generate_response

app = FastAPI()

class RequestModel(BaseModel):
    name: str

def process_request(name: str) -> str:
    print(f"\n[Runner] Received request for name: {name}")
    
    # Step 2: Map -> worker_id
    worker_id = get_worker_id(name)
    if not worker_id:
        return f"Error: Name '{name}' not found in system."
    print(f"[Runner] Mapped name '{name}' -> worker_id '{worker_id}'")
    
    # Step 3: Mask -> UUID
    user_token = global_masker.mask(name, worker_id)
    print(f"[Runner] Masked name '{name}' -> token '{user_token}'")
    
    # Step 4: Fetch data from dataset
    worker_data = get_worker_data(worker_id)
    print(f"[Runner] Fetched data for '{worker_id}': {worker_data}")
    
    # Step 5: Send masked data to LLM simulator
    llm_response = generate_response(user_token, worker_data)
    print(f"[Runner] LLM generated response: '{llm_response}'")
    
    # Step 6: Unmask response
    unmasked_name = global_masker.unmask(user_token)
    final_response = llm_response.replace(f"User {user_token}", unmasked_name)
    print(f"[Runner] Unmasked response: '{final_response}'")
    
    # Step 7: Return final result
    return final_response

@app.post("/check-availability")
def check_availability(request: RequestModel):
    final_response = process_request(request.name)
    return {"result": final_response}
