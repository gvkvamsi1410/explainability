from sqlalchemy import create_engine
import psycopg2 
import io
import numpy as np
import pandas as pd
from psycopg2.extras import RealDictCursor
 
## 30th March
#data_ = [
#    {"worker_id": "W-002", "shift": 1, "skill": "CVD_operator", "leg": "Leg_1", "available": False},
#    {"worker_id": "W-003", "shift": 1, "skill": "laser_tech", "leg": "Leg_2", "available": True},
#    {"worker_id": "W-004", "shift": 2, "skill": "laser_tech", "leg": "Leg_2", "available": True},
#    {"worker_id": "W-005", "shift": 1, "skill": "QA_inspector", "leg": "Leg_3", "available": True},
#    {"worker_id": "W-006", "shift": 2, "skill": "QA_inspector", "leg": "Leg_3", "available": True},
#    {"worker_id": "W-007", "shift": 2, "skill": "CVD_operator", "leg": "Leg_1", "available": True},
#    {"worker_id": "W-008", "shift": 1, "skill": "process_engineer", "leg": "Leg_4", "available": False},
#    {"worker_id": "W-009", "shift": 2, "skill": "process_engineer", "leg": "Leg_4", "available": True},
#    {"worker_id": "W-010", "shift": 3, "skill": "safety_tech", "leg": "Leg_5", "available": True},
#    {"worker_id": "W-001", "shift": 1, "skill": "CVD_operator", "leg": "Leg_1", "available": True},
#]
#dataset = pd.DataFrame(data_)
data_ = {
    "machines": ["Leg_1", "Leg_2", "Leg_3", "Leg_4", "Leg_5"],
    "jobs": [
        {"job_name": "JobA", "duration_on_Leg1": 50, "duration_on_Leg2": 70, "precedence": None},
        {"job_name": "JobB", "duration_on_Leg1": 20, "duration_on_Leg2": 30, "precedence": "JobA"},
        {"job_name": "JobC", "duration_on_Leg1": 42, "duration_on_Leg2": 59, "precedence": None},
        {"job_name": "JobD", "duration_on_Leg1": 32, "duration_on_Leg2": 40, "precedence": "JobA"},
        {"job_name": "JobE", "duration_on_Leg1": 47, "duration_on_Leg2": 40, "precedence": "JobB"},
        {"job_name": "JobF", "duration_on_Leg1": 22, "duration_on_Leg2": 27, "precedence": "JobD"},
        {"job_name": "JobG", "duration_on_Leg1": 15, "duration_on_Leg2": 14, "precedence": "JobC"},
        {"job_name": "JobH", "duration_on_Leg1": 8, "duration_on_Leg2": 12, "precedence": "JobG"},
        {"job_name": "JobI", "duration_on_Leg1": 18, "duration_on_Leg2": 42, "precedence": "JobF"},
    ]
}
dataset = pd.DataFrame(data_["jobs"])
dataset["duration_on_Leg3"] = np.random.randint(1, 60, size=(9,))
dataset["duration_on_Leg4"] = np.random.randint(1, 60, size=(9,))
dataset["duration_on_Leg5"] = np.random.randint(1, 60, size=(9,))
 
 
try:
    connection = psycopg2.connect(
        database="postgres",
        user="postgres",
        password="Passw0rd",
        host="localhost",
        port="5432" # The default PostgreSQL port is 5432
    )
    print("Connected to PostgreSQL server successfully!")
 
    cursor = connection.cursor()

 
except psycopg2.DatabaseError as error:
    print(f"Error connecting to the database: {error}")
 
finally:
    if connection:
        cursor.close()
        connection.close()
        print("Database connection closed.")
 
################################################
PostgreSQL_Local_credentials = {'database': 'postgres',
                                      'password': 'Passw0rd', # replace with your password
                                      'port': '5432',
                                      'host': 'localhost',
                                      'username': 'postgres',
                                }
creds = PostgreSQL_Local_credentials
creds = PostgreSQL_Local_credentials.copy()
creds.pop('username')
creds['user'] = 'postgres'
engine = create_engine(
    f"postgresql://{creds['user']}:{creds['password']}@{creds['host']}:{creds['port']}/{creds['database']}"
)
 
################################################
 
#engine = create_engine(
#   'postgresql+psycopg2://postgres:Passw0rd@localhost:5432/postgres')
 
print("ENGINE created")
 
# Drop old table and create new empty table
dataset.to_sql('poc_job_machine_dataset', engine, if_exists='replace',index=False)
 
 
conn = engine.raw_connection()
cur = conn.cursor()
output = io.StringIO()
 
dataset.to_csv(output, sep='\t', header=False, index=False)
output.seek(0)
contents = output.getvalue()
#cur.copy_from(output, 'table_name', null="") # null values become ''
conn.commit()
cur.close()
conn.close()
print("Connection closed.")
 
## Uncomment the below section if you wish to verify the data
"""
############################### RETRIEVE DATA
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
    ## convert into List[PersonAvailability]
    #return rows
    rows = [dict(**row) for row in rows]
    #return rows
except Exception as e:
    print("EXception:",e)
    pass
    #raise HTTPException(status_code=500, detail=str(e)) # This will help you debug instead of getting a generic 500 error
finally:
    if cur:
        cur.close()
    if conn:
        conn.close()
print(rows)
"""
 