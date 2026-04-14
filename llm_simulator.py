# llm_simulator.py

def generate_response(user_token: str, worker_data: dict) -> str:
    """
    Simulates sending query + data to an LLM.
    The LLM uses only the masked token and structured data to return natural language.
    No REAL LLM is called here.
    """
    if not worker_data:
        return f"I couldn't find any data for User {user_token}."
        
    shift = worker_data["shift"]
    skill = worker_data["skill"].replace("_", " ")
    leg = worker_data["leg"].replace("_", " ")
    available = "available" if worker_data["available"] else "not available"
    
    return f"User {user_token} is {available} in shift {shift} as a {skill} in {leg}."
