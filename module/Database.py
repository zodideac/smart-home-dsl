"""Persistent storage for DOMUS (local JSON file).

State shape:
    {"rooms": {room: {device: {"kind", "dtype", "value"}}}, "rules": [rule-dict, ...]}

`Database(None)` is an in-memory database (used by tests and demos).
MongoDB is NOT implemented; swap this class out if the course needs it.
"""
import json
import os
import shutil
import tempfile


def empty_state():
    return {"rooms": {}, "rules": []}


class Database:
    def __init__(self, path="domus_state.json"):
        self.path = path

    def load(self):
        if not self.path or not os.path.exists(self.path):
            return empty_state()
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                state = json.load(fh)
            if not isinstance(state, dict) or "rooms" not in state:
                raise ValueError("unexpected shape")
            state.setdefault("rules", [])
            return state
        except (ValueError, OSError):
            # Keep the damaged file for inspection and start fresh.
            try:
                os.replace(self.path, self.path + ".corrupt")
            except OSError:
                pass
            return empty_state()

    def backup(self):
        """Keep the original bytes before the first write after a migration."""
        if self.path:
            path = os.path.abspath(self.path)
            with open(path, "rb") as source, tempfile.NamedTemporaryFile(
                    dir=os.path.dirname(path), prefix=os.path.basename(path) + ".",
                    suffix=".bak", delete=False) as target:
                shutil.copyfileobj(source, target)

    def save(self, state):
        if not self.path:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2)
        os.replace(tmp, self.path)  # atomic: never leaves a half-written file
