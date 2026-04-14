# mapper.py

NAME_TO_WORKER = {
    "Suresh": "W-002",
    "Ramesh": "W-003",
    "John": "W-004",
    "Anita": "W-005",
    "Alice": "W-006",
    "Bob": "W-007",
    "Charlie": "W-008",
    "David": "W-009",
    "Eve": "W-010",
    "Frank": "W-001"
}

WORKER_TO_NAME = {v: k for k, v in NAME_TO_WORKER.items()}

def get_worker_id(name: str) -> str | None:
    """Returns the worker ID for a given exact name."""
    return NAME_TO_WORKER.get(name)

def get_name(worker_id: str) -> str | None:
    """Returns the original name for a given worker ID."""
    return WORKER_TO_NAME.get(worker_id)
