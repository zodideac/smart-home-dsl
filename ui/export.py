"""Home Assistant draft export for simple numeric threshold rules."""
import json

import streamlit as st
import yaml

from module.ASTUtils import BinExpr, DeviceRef, UnitLit, BoolLit


def automations(env):
    output = []
    for i, rule in enumerate(env.rules, 1):
        cond = rule.cond
        if not (isinstance(cond, BinExpr) and cond.op in (">", "<")
                and isinstance(cond.left, DeviceRef) and isinstance(cond.right, UnitLit)
                and isinstance(rule.expr, BoolLit)
                and env.lookup(cond.left.room, cond.left.device).kind == "sensor"):
            raise ValueError(f"Rule {i} cannot be exported. Use a sensor above or below a numeric limit and an on/off action.")
        source = cond.left
        key = "above" if cond.op == ">" else "below"
        trigger = {"platform": "numeric_state", key: cond.right.normalized,
                   "entity_id": f"sensor.{source.room}_{source.device}"}
        action = {"service": "switch.turn_on" if rule.expr.value else "switch.turn_off",
                  "target": {"entity_id": f"switch.{rule.room}_{rule.device}"}}
        output.append({"alias": rule.text, "trigger": [trigger], "action": [action]})
    return output


def export_view(studio, send):
    st.caption("Home Assistant automation drafts")
    if not studio.env.rules:
        st.info("Create an automation first.")
        return
    try:
        data = automations(studio.env)
    except ValueError as error:
        st.warning(str(error))
        return
    st.info("Check entity IDs and units before importing. The draft assumes switches and sensors in Celsius or seconds.")
    mode = st.selectbox("File format", ["YAML", "JSON"])
    if mode == "YAML":
        text = yaml.safe_dump(data, sort_keys=False)
        mime = "application/yaml"
    else:
        text = json.dumps(data, indent=2)
        mime = "application/json"
    st.download_button(f"Download {mode}", text, f"automations.{mode.lower()}", mime,
                       type="primary", on_click="ignore")
    st.code(text, language=mode.lower())
