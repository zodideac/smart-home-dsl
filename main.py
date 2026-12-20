"""DOMUS chat GUI (Streamlit).   Run:  streamlit run main.py

Left sidebar  = live smart-home status panel (rooms, devices, rules).
Main area     = chat. Every message goes through controller/getResponseForUser.py.
"""
import streamlit as st

from controller.getResponseForUser import (get_default_env, get_response_for_user,
                                           reset_default_env)

EXAMPLES = [
    "define sensor temp in kitchen as 20C",
    "define actuator fan, alarm in kitchen as off",
    "when kitchen temp > 80F then set kitchen fan to on",
    "simulate kitchen temp as 30C",
    "what is kitchen temp in fahrenheit?",
    "what is status of kitchen?",
    "show symbol table",
]

st.set_page_config(page_title="DOMUS", page_icon="🏠", layout="wide")

if "messages" not in st.session_state:
    st.session_state.messages = []      # list of (role, payload)

env = get_default_env()


def render_reply(reply):
    if reply["ok"]:
        st.markdown(reply["message"])
        for t in reply.get("triggered", []):
            st.caption("⚡ %s → %s = %s" % (t["rule"], t["target"], t["value"]))
        return
    if reply["stage"] == "syntax":
        st.warning("**Syntax error:** " + reply["explanation"])
        if reply["input"].strip():
            st.code(reply["input"] + "\n" + " " * (reply["column"] - 1) + "^", language=None)
        if reply.get("hint"):
            st.info("💡 " + reply["hint"])
        st.caption(reply["message"])
    else:
        st.error("**%s** — %s" % (reply["error_type"], reply["message"]))
        if reply.get("detail"):
            st.caption(reply["detail"])


# Handle new input BEFORE drawing the sidebar so the panel is always up to date.
prompt = st.chat_input("Type a DOMUS sentence, e.g. show devices")
if prompt:
    st.session_state.messages.append(("user", prompt))
    st.session_state.messages.append(("assistant", get_response_for_user(prompt, env)))

with st.sidebar:
    st.header("🏠 Live status")
    snap = env.snapshot()
    if not snap["rooms"]:
        st.info("No devices yet. Try: `define sensor temp in kitchen as 20C`")
    for room, devices in snap["rooms"].items():
        st.subheader(room)
        st.table([{"device": n, "kind": d["kind"], "type": d["type"], "value": d["value"]}
                  for n, d in devices.items()])
    st.subheader("Rules")
    if snap["rules"]:
        for i, text in enumerate(snap["rules"], 1):
            st.markdown("%d. `%s`" % (i, text))
    else:
        st.caption("No rules registered.")
    st.divider()
    with st.expander("Example sentences"):
        for line in EXAMPLES:
            st.code(line, language=None)
    if st.button("Reset everything"):
        reset_default_env()
        st.session_state.messages = []
        st.rerun()

st.title("DOMUS — smart-home chatbot")
for role, payload in st.session_state.messages:
    with st.chat_message(role):
        if role == "user":
            st.markdown(payload)
        else:
            render_reply(payload)
