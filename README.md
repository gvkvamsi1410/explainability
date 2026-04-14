# Secure LLM Chatbot Pipeline

This project demonstrates a minimal yet complete and executable terminal-based pipeline where sensitive data (names) are scrubbed before being sent to an LLM simulator, and then unmasked right before the response is shown to the user.

## Files Structure

```text
project/
├── chatbot.py              # Terminal 1 (user interaction)
├── runner.py               # Terminal 2 (backend service)
├── data.py                 # Contains the dataset
├── mapper.py               # Name ↔ worker_id mapping
├── masker.py               # Masking & unmasking logic
├── llm_simulator.py        # Simulates LLM behavior
├── utils.py                # Shared helpers (TCP socket)
└── README.md               # How to run step-by-step
```

## Prerequisites

* Python 3.10+
* No massive dependencies (standard libraries only)

## How to Run Step-By-Step

1. First, start the **Backend Service**. Open **Terminal 1** and spin up the server listener:
   ```bash
   python runner.py
   ```
   *(This terminal will show you all debugging steps securely, demonstrating how inputs map back and forth).*

2. Second, start the **Chatbot CLI**. Open **Terminal 2** and spin up the user-facing portion:
   ```bash
   python chatbot.py
   ```

## Example Interaction

In **Terminal 2 (Chatbot)**, issue a query:
```text
=== Secure Chatbot CLI ===
Type 'exit' or 'quit' to stop.

Who are you checking availability for? Ramesh

Final output:
"Ramesh is available in shift 1 as a laser technician in Leg 2."
```

In **Terminal 1 (Backend Runner)**, securely observe the internal transaction without breaching LLM rules:
```text
[Runner] Received request for name: Ramesh
[Runner] Mapped name 'Ramesh' -> worker_id 'W-003'
[Runner] Masked name 'Ramesh' -> token 'USER_1'
[Runner] Fetched data for 'W-003': {'worker_id': 'W-003', 'shift': 1, 'skill': 'laser_tech', 'leg': 'Leg_2', 'available': True}
[Runner] LLM generated response: 'USER_1 is available in shift 1 as a laser technician in Leg 2.'
[Runner] Unmasked response: 'Ramesh is available in shift 1 as a laser technician in Leg 2.'
```

## How the Masking Flow Works

1. **User asks for *Ramesh*** via the CLI logic sitting in `chatbot.py`.
2. `runner.py` receives the incoming name query.
3. The name maps internally against an employee table mapping: `Ramesh` -> `W-003` inside `mapper.py`.
4. Then `runner.py` masks the string identifier immediately: `Ramesh` -> `USER_1` via tracking classes built inside `masker.py`.
5. Now `runner.py` fetches the underlying parameters of `W-003` natively residing in `data.py`.
6. Simulating generating parameters outward via an untrusted AI context (`llm_simulator.py`). This LLM uses structured data alongside `USER_1`. **The simulator NEVER consumes the true identity "Ramesh".**
7. The simulated component pipes a mapped response block securely back to `runner.py`.
8. `runner.py` overrides `USER_1` back with `Ramesh` in the returned LLM response context text by running strings through the initial `masker.py` unmasker module.
9. End user dynamically reads back a securely formulated response sequence.
