import streamlit as st

from ui.language import display_name, friendly, identifier


def options(rooms, kind, dtype=None):
    return {f"{room} {name}": d for room, items in rooms.items() for name, d in items.items()
            if d["kind"] == kind and (not dtype or d["type"] == dtype)}


def display(key):
    return " / ".join(map(display_name, key.split()))


def reference(key):
    # Keep internal keys unquoted for lookups. Quote each name only at submission.
    return " ".join(map(identifier, key.split()))


def automation(studio, send):
    snapshot = studio.env.snapshot()
    rooms = snapshot["rooms"]
    sensors = options(rooms, "sensor")
    switches = options(rooms, "actuator", "Bool")
    if not sensors or not switches:
        st.info("Add a sensor and an on/off device on the Dashboard to build a rule.")
    else:
        with st.container(border=True):
            st.subheader("When")
            source = st.selectbox("Sensor", list(sensors), format_func=display)
            dtype = sensors[source]["type"]
            if dtype == "Bool":
                op = "=="
                value = st.selectbox("Sensor state", ["on", "off"])
            else:
                a, b, c = st.columns([2, 2, 1])
                op = a.selectbox("Comparison", [">", "<", ">=", "<=", "==", "!="])
                temp = dtype == "Temp"
                number = b.number_input("Threshold", value=80.0 if temp else 10.0,
                                        min_value=None if temp else 0.0)
                unit = c.selectbox("Unit", ["F", "C"] if temp else ["s", "m"])
                value = f"{number:.2f}{unit}"
            st.subheader("Then")
            target = st.selectbox("Device", list(switches), format_func=display)
            state = st.selectbox("Turn device", ["on", "off"])
            st.info(f"When {display(source)} becomes {op} {value}, turn {display(target)} {state}.")
            if st.button("Save rule", type="primary"):
                send(f"when {reference(source)} {op} {value} then set {reference(target)} to {state}")
    st.subheader("Saved rules")
    if not snapshot["rules"]:
        st.caption("No rules yet.")
    for i, rule in enumerate(snapshot["rules"], 1):
        with st.container(border=True):
            st.write(f"{i}. {friendly(rule, rooms)}")
            if st.checkbox("Confirm removal", key=f"confirm:{i}:{rule}"):
                if st.button("Delete rule", key=f"delete:{i}:{rule}"):
                    st.session_state.notice = studio.remove_rule(i, rule)
                    st.rerun()


def simulation(studio, send):
    sensors = options(studio.env.snapshot()["rooms"], "sensor")
    if not sensors:
        st.info("Add a sensor on the Dashboard to try a reading.")
        return
    source = st.selectbox("Sensor", list(sensors), format_func=display)
    sensor = sensors[source]
    st.caption("Saved reading • " + sensor["value"])
    if sensor["type"] == "Bool":
        value = st.selectbox("Preview state", ["off", "on"], index=int(sensor["value"] == "on"))
    else:
        current = float(sensor["value"][:-1])
        unit = sensor["value"][-1]
        low, high = (-30., 60.) if unit == "C" else (0., 3600.)
        new = st.slider(f"Preview reading ({unit})", min(low, current), max(high, current),
                        current, step=0.1, key=f"preview:{source}:{current}")
        value = f"{new:.2f}{unit}"
    command = f"simulate {reference(source)} to {value}"
    reply, trial = studio.preview(command)
    if not reply["ok"]:
        st.warning(reply["message"])
        return
    st.subheader("What would change?")
    st.caption("The saved home stays unchanged until you apply the reading.")
    for event in reply["triggered"]:
        st.success(f'{friendly(event["target"], trial["rooms"])} would switch to {event["value"]}.')
    if not reply["triggered"]:
        st.write("No rules would fire.")
    for rule in studio.latched(command, *source.split()):
        st.info(f"Already active: {friendly(rule, trial['rooms'])}. "
                "It fires again only after its condition has been false.")
    saved = studio.env.snapshot()["rooms"]
    st.table([{"Device": display(f"{r} {n}"), "Saved": saved[r][n]["value"], "Preview": d["value"]}
              for r, items in trial["rooms"].items() for n, d in items.items()])
    if st.button("Apply to Home", type="primary"):
        send(command)
