"""Run with python -m streamlit run main.py."""
import os

import streamlit as st

from controller.getResponseForUser import get_default_env
from module.Database import Database
from module.utilFunction import Environment
from ui.export import export_view
from ui.chat import chat, feedback, inspector, suggestions
from ui.home import dashboard
from ui.rules import automation, simulation
from ui.studio import Studio

st.set_page_config(page_title="DOMUS Smart Home Studio", page_icon="🏠", layout="wide")
if "studio" not in st.session_state:
    # Each browser session gets its own in-memory home. DOMUS_PERSIST=1 (local use)
    # shares one saved home instead.
    persist = os.environ.get("DOMUS_PERSIST") == "1"
    st.session_state.studio = Studio(get_default_env() if persist else Environment(Database(None)))
studio = st.session_state.studio
views = {"Dashboard": dashboard, "Automation": automation, "What-If": simulation, "Chat": chat,
         "Export": export_view}


def send(command):
    reply = studio.run(command, chat=page == "Chat")
    if page != "Chat":
        st.session_state.notice = reply
    st.rerun()


st.markdown("### :material/home: DOMUS Smart Home Studio")
page = st.radio("Workspace", list(views), horizontal=True, label_visibility="collapsed")
with st.container(horizontal=True, vertical_alignment="center"):
    if st.button("Undo", icon=":material/undo:", disabled=not studio.history):
        try:
            st.toast(studio.undo())
            st.rerun()
        except OSError:
            st.error("Unable to save. Check file permissions.")
    inspect = st.toggle("Inspector Mode", value=False)
    with st.popover("Reset", icon=":material/restart_alt:"):
        st.caption("This clears all rooms, rules and your session history.")
        if st.checkbox("I understand"):
            if st.button("Reset everything"):
                try:
                    studio.reset()
                except OSError:
                    st.error("Reset failed. Check file permissions.")
                else:
                    st.session_state.clear()
                    st.rerun()

if command := st.session_state.pop("pending_command", None):
    send(command)

st.title("Manage Your Smart Home" if page == "Dashboard" else page)
if "notice" in st.session_state:
    notice = st.session_state.pop("notice")
    feedback(notice, studio.env.rooms)
    suggestions(notice, "notice:suggestions")
views[page](studio, send)
if inspect:
    inspector(studio)
