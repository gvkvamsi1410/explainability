# data.py

# worker_id | shift | skill            | leg   | available
# W-002     | 1     | CVD_operator     | Leg_1 | f
# W-003     | 1     | laser_tech       | Leg_2 | t
# W-004     | 2     | laser_tech       | Leg_2 | t
# W-005     | 1     | QA_inspector     | Leg_3 | t
# W-006     | 2     | QA_inspector     | Leg_3 | t
# W-007     | 2     | CVD_operator     | Leg_1 | t
# W-008     | 1     | process_engineer | Leg_4 | f
# W-009     | 2     | process_engineer | Leg_4 | t
# W-010     | 3     | safety_tech      | Leg_5 | t
# W-001     | 1     | CVD_operator     | Leg_1 | t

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

def get_worker_data(worker_id: str) -> dict | None:
    """Returns worker data for a given ID."""
    for row in DATASET:
        if row["worker_id"] == worker_id:
            return row
    return None
