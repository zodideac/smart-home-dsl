"""Home Assistant draft export for simple numeric threshold rules (module/Exporter.py)."""
import streamlit as st

from module.Exporter import (export_home_assistant_json, export_home_assistant_yaml,
                             home_assistant_automations)
from module.utilFunction import Err


def export_view(studio, send):
    st.caption("Home Assistant automation drafts")
    state = studio.env.state
    if not state.rules:
        st.info("Create an automation first.")
        return
    if isinstance(result := home_assistant_automations(state), Err):
        st.warning(result.error.message)
        return
    st.info("Check entity IDs and units before importing. The draft assumes switches and sensors in Celsius or seconds.")
    mode = st.selectbox("File format", ["YAML", "JSON"])
    if mode == "YAML":
        text = export_home_assistant_yaml(state)
        mime = "application/yaml"
    else:
        text = export_home_assistant_json(state)
        mime = "application/json"
    st.download_button(f"Download {mode}", text, f"automations.{mode.lower()}", mime,
                       type="primary", on_click="ignore")
    st.code(text, language=mode.lower())
