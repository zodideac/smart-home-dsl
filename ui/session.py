"""One saved home per visitor, keyed by ?s=<8 hex digits> in the URL."""
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

import streamlit as st

from module.Database import Database
from module.utilFunction import Environment

FOLDER = Path(tempfile.gettempdir()) / "domus_sessions"
MAX_AGE = 24 * 60 * 60
MAX_SESSIONS = 200


def prune():
    """Delete session files not opened or changed for 24 hours."""
    for path in FOLDER.glob("*"):
        try:
            if time.time() - path.stat().st_mtime > MAX_AGE:
                path.unlink()
        except OSError:
            pass                      # already gone, or in use


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def evict(keep):
    """Delete the oldest session files until at most `keep` remain."""
    files = sorted(FOLDER.glob("*.json"), key=_mtime)
    for path in files[:max(len(files) - keep, 0)]:
        try:
            path.unlink()
        except OSError:
            pass


class SessionDatabase(Database):
    def save(self, state):
        if not os.path.exists(self.path):     # a new file: make room for it first
            FOLDER.mkdir(exist_ok=True)
            evict(MAX_SESSIONS - 1)
        super().save(state)


def session_db(sid):
    if not re.fullmatch(r"[0-9a-f]{8}", sid):
        raise ValueError("invalid session id")
    FOLDER.mkdir(exist_ok=True)
    path = (FOLDER / f"{sid}.json").resolve()
    if path.parent != FOLDER.resolve():
        raise ValueError("session file outside the session folder")
    if path.exists():
        os.utime(path)                # opening a home keeps it for another day
    return SessionDatabase(str(path))


@st.cache_resource(show_spinner=False)
def startup():
    prune()                           # once per server process


# Tabs with the same id share one Environment, so they can't overwrite each other.
@st.cache_resource(ttl=MAX_AGE, max_entries=MAX_SESSIONS, show_spinner=False)
def session_env(sid):
    return Environment(session_db(sid))


def current_env():
    startup()
    sid = st.query_params.get("s", "")
    if not re.fullmatch(r"[0-9a-f]{8}", sid):
        sid = secrets.token_hex(4)
    st.query_params["s"] = sid
    env = session_env(sid)
    # Streamlit can retain a pre-deploy Environment across script reloads.
    # Reopen just this home so the temperature migration runs before rendering.
    if not isinstance(env, Environment) or not hasattr(env, "load_warnings"):
        session_env.clear(sid)
        env = session_env(sid)
    return env
