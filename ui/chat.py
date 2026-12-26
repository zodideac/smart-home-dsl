import streamlit as st

from ui.language import friendly


def feedback(reply, rooms):
    if reply["ok"]:
        st.write(friendly(reply["message"], rooms))
        if reply.get("warning"):
            st.warning(friendly(reply["warning"], rooms))
        for event in reply.get("triggered", []):
            st.success(f'{friendly(event["target"], rooms)} is now {event["value"]}.')
    elif reply.get("stage") == "syntax":
        st.warning(reply["message"] if reply.get("debug") is not None else
                   "I couldn't read this command. Check the names and units or use a suggested command.")
        if reply.get("hint"):
            st.caption(reply["hint"])
    else:
        st.error(reply["message"])


def queue_suggestion(key):
    # Consume the selection once, before Streamlit redraws the page.
    st.session_state.pending_command = st.session_state.pop(key)


def suggestions(reply, key):
    commands = reply.get("suggestions")
    if not isinstance(commands, (list, tuple)):
        return
    choices = list(dict.fromkeys(c for c in commands if isinstance(c, str) and c.strip()))
    if choices:
        st.pills("Try instead", choices, key=key,
                 on_change=queue_suggestion, args=(key,))


def chat(studio, send):
    with st.container(horizontal=True):
        for title, query in [("All devices", "show devices"), ("My routines", "show rules"),
                             ("Device summary", "show symbol table")]:
            if st.button(title):
                send(query)
    with st.expander("Things you can ask"):
        for example in ("define sensor temp in kitchen as 20C", "add fan, alarm in kitchen",
                        "if kitchen temp > 80F turn on kitchen fan", "make kitchen temp 30C",
                        "what is kitchen temp in fahrenheit?", "check kitchen", "turn off kitchen fan"):
            st.code(example, language=None)
    for index, (raw, reply, _) in enumerate(studio.chat_log):
        with st.chat_message("user"):
            st.text(raw)
        with st.chat_message("assistant"):
            feedback(reply, studio.env.rooms)
            suggestions(reply, f"chat:{index}")
    if prompt := st.chat_input("Try 'turn on living room fan' or 'check kitchen'..."): 
        send(prompt)


def inspector(studio):
    st.divider()
    st.subheader("Developer View")
    if not studio.log:
        st.caption("Run a command to see its trace.")
        return
    index = st.selectbox("Command", range(len(studio.log) - 1, -1, -1),
                         format_func=lambda i: f"{i + 1}. {studio.log[i][0]}")
    _, reply, debug = studio.log[index]
    if reply.get("debug") is not None:
        st.json(reply["debug"])
    else:
        if "command" in debug:
            st.code(debug["command"], language=None)
        if "ast" in debug:
            st.write("Abstract syntax tree")
            st.json(debug["ast"])
        if not reply["ok"]:
            st.json(reply)
    if "scope" in debug:
        st.write("Room bindings")
        st.json(debug["scope"])
    st.write("State changes")
    st.json(debug["changes"])
