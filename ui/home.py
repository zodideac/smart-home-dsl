import streamlit as st

from ui.language import display_name, identifier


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
        st.subheader("Create your first room")
        st.write("Start with a temperature sensor. Add a fan next to try an automation.")
    if rooms:
        st.subheader("Your rooms")
    for room, items in rooms.items():
        with st.container(border=True):
            st.markdown(f"#### :material/home: {display_name(room)}")
            for name, d in items.items():
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.markdown(f"**{display_name(name)}**", width="stretch")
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
                        if st.button(f"Turn {target}", key=f"power:{room}:{name}"):
                            send(f"set {identifier(room)} {identifier(name)} to {target}")
    with st.expander("Add device", expanded=not rooms):
        create_device(rooms, send)
    if studio.log:
        st.subheader("Recent activity")
        for raw, reply, _ in reversed(studio.log[-4:]):
            st.caption(reply["message"] if reply["ok"] else "Command rejected. See Chat for details.")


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
        number = st.number_input("Initial reading", value=20.0 if temp else 0.0,
                                 min_value=None if temp else 0.0, key="value:" + template)
        unit = st.selectbox("Unit", ["C", "F"] if temp else ["s", "m"])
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
