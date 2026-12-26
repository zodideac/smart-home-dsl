import streamlit as st

from module.utilFunction import temperature_bounds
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
        st.info("Add a sensor and an on/off device on My Home to build a rule.")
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
                unit = c.selectbox("Unit", ["F", "C"] if temp else ["s", "m"])
                low, high = temperature_bounds(unit) if temp else (0.0, None)
                default = {"F": 80.0, "C": 30.0}.get(unit, 10.0)
                number = b.number_input("Threshold", value=default, min_value=low, max_value=high)
                if temp:
                    b.caption(f"Allowed range: {low:g} to {high:g} °{unit}")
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
    else:
        st.caption("While a condition is true, manual commands must agree with its rule.")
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
        st.info("Add a sensor on My Home to try a reading.")
        return
    source = st.selectbox("Sensor", list(sensors), format_func=display)
    sensor = sensors[source]
    st.caption("Saved reading • " + sensor["value"])
    if sensor["type"] == "Bool":
        value = st.selectbox("Preview state", ["off", "on"], index=int(sensor["value"] == "on"))
    else:
        current = float(sensor["value"][:-1])
        unit = sensor["value"][-1]
        if sensor["type"] == "Temp":
            low, high = 16.0, 30.0       # comfortable room range for the slider
            if not low <= current <= high:
                st.caption(f"The saved reading is outside the slider's {low:g} to {high:g} °C range.")
        else:
            low, high = min(0., current), max(3600., current)
        new = st.slider(f"Preview reading ({unit})", low, high,
                        min(max(current, low), high), step=0.1, key=f"preview:{source}:{current}")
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
