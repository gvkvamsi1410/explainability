# chatbot.py
import requests

API_URL = "http://127.0.0.1:8000/check-availability"

def chat():
    print("=== Secure Chatbot CLI ===")
    print("Type 'exit' or 'quit' to stop.\n")

    while True:
        try:
            name = input("Who are you checking availability for? ").strip()
            if not name:
                continue
            if name.lower() in ['exit', 'quit']:
                break
            
            # Send request to runner API
            try:
                response = requests.post(API_URL, json={"name": name})
                response.raise_for_status()
                resp = response.json()
            except requests.exceptions.RequestException as e:
                print(f"Error: Could not connect to the API. Make sure the FastAPI server is running: {e}\n")
                continue

            # Receive final response
            if resp and "result" in resp:
                print(f"\nFinal output:\n\"{resp['result']}\"\n")
            else:
                print("Error: Invalid response from backend.\n")
                
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"An error occurred: {e}")
            break

if __name__ == "__main__":
    chat()
