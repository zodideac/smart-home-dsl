import streamlit as st


def feedback(reply):
    if reply["ok"]:
        st.write(reply["message"])
        for event in reply.get("triggered", []):
            st.success(f'{event["target"]} is now {event["value"]}.')
    elif reply["stage"] == "syntax":
        st.warning("I couldn't read this command. Check the names and units or use a suggested command.")
        if reply.get("hint"):
            st.caption(reply["hint"])
    else:
        st.error(reply["message"])


def chat(studio, send):
    with st.container(horizontal=True):
        for title, query in [("Show devices", "show devices"), ("Show rules", "show rules"),
                             ("House overview", "show symbol table")]:
            if st.button(title):
                send(query)
    with st.expander("Example commands"):
        for example in ("define sensor temp in kitchen as 20C", "add fan, alarm in kitchen",
                        "if kitchen temp > 80F turn on kitchen fan", "make kitchen temp 30C",
                        "what is kitchen temp in fahrenheit?", "check kitchen", "turn off kitchen fan"):
            st.code(example, language=None)
    for raw, reply, _ in studio.log:
        with st.chat_message("user"):
            st.text(raw)
        with st.chat_message("assistant"):
            feedback(reply)
    if prompt := st.chat_input("Ask about a room or control a device"):
        send(prompt)


def inspector(studio):
    st.divider()
    st.subheader("Under the hood")
    if not studio.log:
        st.caption("Run a command to see its trace.")
        return
    index = st.selectbox("Command", range(len(studio.log) - 1, -1, -1),
                         format_func=lambda i: f"{i + 1}. {studio.log[i][0]}")
    _, reply, debug = studio.log[index]
    if "command" in debug:
        st.code(debug["command"], language=None)
    if "ast" in debug:
        st.write("Abstract syntax tree")
        st.json(debug["ast"])
        st.write("Room bindings")
        st.json(debug["scope"])
    if not reply["ok"]:
        st.json(reply)
    st.write("State changes")
    st.json(debug["changes"])
