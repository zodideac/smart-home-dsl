"""Run with python -m streamlit run main.py."""
import os

import streamlit as st

from controller.getResponseForUser import get_default_env
from ui.export import export_view
from ui.chat import chat, feedback, inspector, suggestions
from ui.home import dashboard
from ui.rules import automation, simulation
from ui.session import current_env
from ui.studio import Studio

st.set_page_config(page_title="DOMUS Smart Home Studio", page_icon="🏠", layout="wide")
# Each visitor has a home saved under ?s=<id>, so it survives a refresh.
# DOMUS_PERSIST=1 (local use) shares one saved home instead.
env = get_default_env() if os.environ.get("DOMUS_PERSIST") == "1" else current_env()
persist = os.environ.get("DOMUS_PERSIST") == "1"
if (not isinstance(st.session_state.get("studio"), Studio)
        or st.session_state.studio.env is not env):
    # A visitor's undo points stay with their home, so a refresh keeps them.
    # A shared saved home keeps them per browser session instead.
    points = [] if persist else vars(env).setdefault("undo_points", [])
    st.session_state.studio = Studio(env, history=points)
studio = st.session_state.studio
views = {"My Home": dashboard, "Automations": automation, "Simulator": simulation, "Assistant": chat, "Export Config": export_view}


def send(command):
    reply = studio.run(command, chat=page == "Assistant")
    if page != "Assistant":
        st.session_state.notice = reply
    st.rerun()


st.markdown("### :material/home: DOMUS Smart Home Studio")
page = st.radio("Workspace", list(views), horizontal=True, label_visibility="collapsed")
with st.container(horizontal=True, vertical_alignment="center"):
    if st.button("Undo", icon=":material/undo:", disabled=not studio.history):
        try:
            st.session_state.toast = studio.undo(chat=page == "Assistant")
            st.rerun()
        except OSError:
            st.error("Unable to save. Check file permissions.")
    inspect = st.toggle("Developer View", value=False)
    with st.popover("Start Over", icon=":material/restart_alt:"):
        st.caption("This clears all rooms, rules and your session history.")
        if st.checkbox("I understand"):
            if st.button("Clear all rooms"):
                try:
                    studio.reset()
                except OSError:
                    st.error("Reset failed. Check file permissions.")
                else:
                    st.session_state.clear()
                    st.rerun()

if command := st.session_state.pop("pending_command", None):
    send(command)

st.title("Manage Your Smart Home" if page == "My Home" else page)
if message := st.session_state.pop("toast", None):
    st.toast(message)
if getattr(studio.env, "load_warnings", ()):
    st.warning("Older temperature data needed adjustment. The next save will create "
               "a backup beside the original file before writing these changes.")
    for warning in getattr(studio.env, "load_warnings", ()):
        st.text(warning)
if "notice" in st.session_state:
    notice = st.session_state.pop("notice")
    feedback(notice, studio.env.rooms)
    suggestions(notice, "notice:suggestions")
views[page](studio, send)
if inspect:
    inspector(studio)
