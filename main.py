"""Run with python -m streamlit run main.py."""
import streamlit as st

from controller.getResponseForUser import get_default_env
from ui.export import export_view
from ui.chat import chat, feedback, inspector, suggestions
from ui.home import dashboard
from ui.rules import automation, simulation
from ui.studio import Studio

st.set_page_config(page_title="DOMUS Studio", page_icon="🏠", layout="wide")
if "studio" not in st.session_state:
    st.session_state.studio = Studio(get_default_env())
studio = st.session_state.studio
views = {"Dashboard": dashboard, "Automation": automation, "What-If": simulation, "Chat": chat,
         "Export": export_view}


def send(command):
    reply = studio.run(command)
    if page != "Chat":
        st.session_state.notice = reply
    st.rerun()


with st.sidebar:
    st.markdown("## :material/home: DOMUS")
    st.caption("SMART HOME STUDIO")
    page = st.radio("Workspace", list(views), label_visibility="collapsed")
    st.divider()
    if st.button("Undo", icon=":material/undo:", disabled=not studio.history, width="stretch"):
        try:
            st.toast(studio.undo())
            st.rerun()
        except OSError:
            st.error("Unable to save. Check file permissions.")
    inspect = st.toggle("Inspector Mode", value=False)
    with st.expander("Reset home"):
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

st.title("House overview" if page == "Dashboard" else page)
if "notice" in st.session_state:
    notice = st.session_state.pop("notice")
    feedback(notice)
    suggestions(notice, "notice:suggestions")
views[page](studio, send)
if inspect:
    with st.sidebar:
        inspector(studio)
