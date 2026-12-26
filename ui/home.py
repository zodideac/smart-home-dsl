import streamlit as st

from module.utilFunction import rules_using, temperature_bounds
from ui.language import display_name, friendly, identifier


def dashboard(studio, send):
    snapshot = studio.env.snapshot()
    rooms = snapshot["rooms"]
    devices = [d for group in rooms.values() for d in group.values()]
    with st.container(horizontal=True, gap="large"):
        for name, count in [("Rooms", len(rooms)), ("Devices", len(devices)),
                            ("Sensors", sum(d["kind"] == "sensor" for d in devices)),
                            ("Rules", len(snapshot["rules"]))]:
            st.metric(name, count, border=True, width="stretch")
    if not rooms:
        st.subheader("Welcome! Set up your first room")
        st.write("Load the sample home, or add your own temperature sensor below.")
        if st.button("Load sample home", type="primary"):
            reply = studio.load_sample()
            # A success is a toast, shown after the rerun so it isn't lost.
            st.session_state["toast" if reply["ok"] else "notice"] = (
                reply["message"] if reply["ok"] else reply)
            st.rerun()
    if rooms:
        st.subheader("All Rooms")
    for room, items in rooms.items():
        with st.container(border=True):
            st.markdown(f"#### :material/home: {display_name(room)}")
            with st.container(horizontal=True):
                for name, d in items.items():
                    with st.container(border=True, width=140):
                        st.markdown(f"**{display_name(name)}**")
                        st.caption(d["kind"].capitalize())
                        if d["type"] == "Bool":
                            st.badge(d["value"].upper(), color="green" if d["value"] == "on" else "gray")
                        else:
                            value = d["value"]
                            if d["type"] == "Temp":
                                value = value[:-1] + " °C"
                            st.write(f"**{value}**")
                        if d["kind"] == "actuator" and d["type"] == "Bool":
                            target = "off" if d["value"] == "on" else "on"
                            if st.button(f"Turn {target}", key=f"power:{room}:{name}", width="stretch"):
                                send(f"set {identifier(room)} {identifier(name)} to {target}")
    with st.expander("+ Add room or device", expanded=not rooms):
        create_device(rooms, send)
    if rooms:
        with st.expander("Remove a room or device"):
            remove_items(studio, rooms)
    if studio.log:
        st.subheader("Recent updates")
        for raw, reply, _ in reversed(studio.log[-4:]):
            st.caption(friendly(reply["message"], studio.env.rooms) if reply["ok"] else reply["message"])


def remove_items(studio, rooms):
    room = st.selectbox("Room to change", list(rooms), format_func=display_name, key="remove:room")
    device = st.selectbox("What to remove", [None, *rooms[room]], key=f"remove:what:{room}",
                          format_func=lambda n: "Entire room" if n is None else display_name(n))
    if used := rules_using(studio.env.state, room, device):
        st.warning("These rules will be deleted too:")
        for rule in used:
            st.write(friendly(rule.text, rooms))
    if st.checkbox("Yes, remove it", key=f"remove:ok:{room}:{device}"):
        if st.button("Remove", key="remove:go"):
            st.session_state.notice = studio.remove(room, device)
            del st.session_state["remove:room"]
            st.rerun()


def create_device(rooms, send):
    choice = st.selectbox("Room", [*rooms, "+ New room"],
                          format_func=lambda item: item if item == "+ New room" else display_name(item))
    room = st.text_input("New room name", placeholder="Kitchen") if choice == "+ New room" else choice
    template = st.selectbox("Device template", ["Temperature", "Timer", "Motion", "Fan", "Light", "Alarm", "Switch"])
    actuator = template in ("Fan", "Light", "Alarm", "Switch")
    name = st.text_input("Device name", "temp" if template == "Temperature" else template.lower(),
                         key="name:" + template)
    if template in ("Temperature", "Timer"):
        temp = template == "Temperature"
        unit = st.selectbox("Unit", ["C", "F"] if temp else ["s", "m"])
        low, high = temperature_bounds(unit) if temp else (0.0, None)
        number = st.number_input("Initial reading", value=20.0 if temp else 0.0,
                                 min_value=low, max_value=high, key="value:" + template)
        if temp:
            st.caption(f"Allowed range: {low:g} to {high:g} °{unit}")
        value = f"{number:.2f}{unit}"
    else:
        value = st.selectbox("Initial state", ["off", "on"])
    if st.button("Add device", type="primary", key="create"):
        if not room.strip() or not name.strip():
            st.warning("Enter a room and a device name.")
            return
        try:
            room, name = identifier(room), identifier(name)
        except ValueError as error:
            st.warning(str(error))
            return
        kind = "actuator" if actuator else "sensor"
        send(f"define {kind} {name} in {room} as {value}")
