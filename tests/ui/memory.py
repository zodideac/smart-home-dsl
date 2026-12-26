"""Keep session homes in a dict, so UI tests write no session files."""
import copy
from unittest.mock import patch

import streamlit as st

from module.Database import Database, empty_state


class MemoryDatabase(Database):
    def __init__(self, store, sid):
        super().__init__(None)
        self.store, self.sid = store, sid

    def load(self):
        return copy.deepcopy(self.store.get(self.sid, empty_state()))

    def save(self, state):
        self.store[self.sid] = copy.deepcopy(state)


def use_memory_sessions(test):
    store = {}
    st.cache_resource.clear()
    for mock in (patch("ui.session.session_db", lambda sid: MemoryDatabase(store, sid)),
                 patch("ui.session.prune", lambda: None),
                 patch.dict("os.environ", {"DOMUS_PERSIST": "0"})):
        mock.start()
        test.addCleanup(mock.stop)
    return store
