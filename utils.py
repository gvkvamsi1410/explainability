# utils.py
import json
import socket

HOST = '127.0.0.1'
PORT = 65432

def send_message(socket_obj: socket.socket, message: dict):
    """Sends a JSON dictionary over a socket."""
    data = json.dumps(message).encode('utf-8')
    # Use 4 bytes for length prefix
    length = len(data).to_bytes(4, byteorder='big')
    socket_obj.sendall(length + data)

def receive_message(socket_obj: socket.socket) -> dict | None:
    """Receives a JSON dictionary from a socket."""
    # Read the 4 bytes prefix
    length_bytes = bytearray()
    while len(length_bytes) < 4:
        chunk = socket_obj.recv(4 - len(length_bytes))
        if not chunk:
            return None
        length_bytes.extend(chunk)
        
    length = int.from_bytes(length_bytes, byteorder='big')
    
    # Read the data based on prefix length
    data = bytearray()
    while len(data) < length:
        chunk = socket_obj.recv(length - len(data))
        if not chunk:
            return None
        data.extend(chunk)
        
    return json.loads(data.decode('utf-8'))
