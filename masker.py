import uuid

class Masker:
    """Handles masking and unmasking of identifiable user names."""
    
    def __init__(self):
        self._name_to_token = {}
        self._token_data = {}

    def mask(self, name: str, worker_id: str) -> str:
        """Replace real names with UUID tokens."""
        if name not in self._name_to_token:
            full_uuid = str(uuid.uuid4())
            short_id = full_uuid.split('-')[0]
            self._name_to_token[name] = short_id
            self._token_data[short_id] = {
                "name": name,
                "worker_id": worker_id,
                "full_uuid": full_uuid
            }
        return self._name_to_token[name]

    def unmask(self, token: str) -> str:
        """Returns the original name for a given token."""
        data = self._token_data.get(token)
        if data:
            return data["name"]
        return token

    def reset(self):
        """Reset the internal state."""
        self._name_to_token.clear()
        self._token_data.clear()

# Global masker instance for the runner
global_masker = Masker()
