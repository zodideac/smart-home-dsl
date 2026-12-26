import itertools
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import streamlit as st
import yaml
from streamlit.testing.v1 import AppTest

from controller import getResponseForUser as controller
from module.Database import Database
from module.utilFunction import Environment
from module.Exporter import home_assistant_automations
from module.utilFunction import Err
from ui.studio import Studio
from ui import session
from ui.language import shared
from memory import use_memory_sessions


MAIN = Path(__file__).resolve().parents[2] / "main.py"


class StudioTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state.json"
        self.home = Studio(Environment(Database(str(self.path))))
        for text in ("add sensor temp in living room at 20C", "add fan in living room",
                     "if living room temp > 80F turn on living room fan"):
            self.assertTrue(self.home.run(text)["ok"], text)

    def test_confirmed_removal_checks_selection_and_supports_undo(self):
        before = self.home.env.snapshot()
        self.assertFalse(self.home.remove_rule(1, "outdated rule")["ok"])
        self.assertEqual(self.home.env.snapshot(), before)
        self.assertTrue(self.home.remove_rule(1, before["rules"][0])["ok"])
        self.assertFalse(self.home.env.rules)
        self.home.undo()
        self.assertEqual(self.home.env.snapshot(), before)

    def test_shared_home_reopens_stale_environment_without_resetting_the_file(self):
        stale = self.home.env
        before = self.path.read_bytes()
        del stale.load_warnings
        with patch.object(controller, "_default_env", stale), \
             patch.object(controller, "DEFAULT_DB_PATH", str(self.path)):
            restored = controller.get_default_env()
            self.assertIsNot(restored, stale)
            self.assertIs(controller.get_default_env(), restored)
            self.assertEqual(restored.snapshot(), stale.snapshot())
            self.assertEqual(self.path.read_bytes(), before)

    def test_casual_input_and_inspector(self):
        raw = "Turn on living room fan"
        reply = self.home.run(raw)
        self.assertTrue(reply["ok"], reply)
        _, _, trace = self.home.log[-1]
        self.assertIn("living_room.fan", trace["scope"])
        self.assertIn("living_room.fan", trace["changes"])
        if shared:
            self.assertEqual(reply["debug"]["raw_input"], raw)
            self.assertTrue(reply["debug"]["normalized"])
            self.assertEqual(reply["debug"]["pattern"], "mutate")

    @unittest.skipUnless(shared, "Quoted reserved words require Task B")
    def test_reserved_name_in_chat(self):
        for command in ('define actuator "on" in kitchen as off', 'set kitchen "on" to on'):
            reply = self.home.run(command)
            self.assertTrue(reply["ok"], reply)
            self.assertEqual(reply["debug"]["raw_input"], command)
        self.assertTrue(self.home.env.lookup("kitchen", "on").value)

    def test_preview_does_not_write_or_consume_a_trigger(self):
        before = self.path.read_bytes()
        for temp, count in [(25, 0), (30, 1), (30, 1)]:
            reply, _ = self.home.preview(f"simulate living_room temp to {temp}C")
            self.assertEqual(len(reply["triggered"]), count)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(self.home.history), 3)
        self.assertEqual(len(self.home.run("make living room temp 30C")["triggered"]), 1)

    def test_rejected_temperature_does_not_change_preview_or_saved_state(self):
        before = self.path.read_bytes()
        command = "simulate living_room temp to 60.01C"
        reply, preview = self.home.preview(command)
        self.assertEqual(reply["error_type"], "Temperature Range Error")
        self.assertEqual(preview, self.home.env.snapshot())
        self.assertFalse(self.home.run(command)["ok"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(self.home.history), 3)

    def test_undo_restores_both_devices_and_latch(self):
        before = self.home.env.snapshot()
        self.home.run("make living room temp 30C")
        self.assertEqual(set(self.home.log[-1][2]["changes"]), {"living_room.fan", "living_room.temp"})
        self.home.run("check living room")
        self.home.undo()
        self.assertEqual(Environment(Database(str(self.path))).snapshot(), before)
        self.assertEqual(len(self.home.run("make living room temp 30C")["triggered"]), 1)

    def test_scope_and_rejected_commands(self):
        self.home.run("add fan in kitchen")
        self.home.run("turn on kitchen fan")
        self.assertFalse(self.home.env.lookup("living_room", "fan").value)
        self.assertEqual(self.home.log[-1][2]["scope"], {"kitchen.fan": "actuator / bool"})
        for text in ["???", "add fan in kitchen", "turn on living room temp"]:
            self.assertFalse(self.home.run(text)["ok"])
            self.assertFalse(self.home.log[-1][2]["changes"])
        self.home.run("???")
        self.assertNotIn("ast", self.home.log[-1][2])

    def test_shared_home_never_undoes_another_sessions_work(self):
        other = Studio(self.home.env)
        other.run("add light in kitchen")
        self.home.run("turn on kitchen light")
        self.home.undo()
        self.assertFalse(self.home.history)
        self.assertFalse(self.home.env.lookup("kitchen", "light").value)

    def test_storage_error_does_not_change_home(self):
        before = self.home.env.snapshot()
        with patch.object(Database, "save", side_effect=OSError):
            self.assertFalse(self.home.run("turn on living room fan")["ok"])
        self.assertEqual(before, self.home.env.snapshot())
        self.assertEqual(len(self.home.history), 3)

    def test_two_word_room_does_not_break_existing_dsl(self):
        self.home.run("define actuator room in living as off")
        self.assertTrue(self.home.run("set living room to on")["ok"])
        self.assertTrue(self.home.env.lookup("living", "room").value)
        self.assertTrue(self.home.run('what is "living room" fan?')["ok"])

    def test_export_round_trip_and_unsupported_rule(self):
        data = home_assistant_automations(self.home.env.state).value
        self.assertEqual(json.loads(json.dumps(data)), yaml.safe_load(yaml.safe_dump(data)))
        self.assertAlmostEqual(data[0]["trigger"][0]["above"], 26.67, places=2)
        self.assertEqual(data[0]["action"][0]["target"]["entity_id"], "switch.living_room_fan")
        self.home.run("when living_room temp == 30C then set living_room fan to off")
        self.assertIsInstance(home_assistant_automations(self.home.env.state), Err)


class LimitTests(unittest.TestCase):
    def setUp(self):
        self.home = Studio(Environment())

    def slow_clock(self):
        """Each command arrives 11 s after the last, so only quotas apply."""
        return patch("ui.studio.time.monotonic", side_effect=itertools.count(step=11))

    def test_rate_limit_slides(self):
        with patch("ui.studio.time.monotonic", return_value=100.0) as clock:
            for _ in range(25):
                self.assertTrue(self.home.run("show devices")["ok"])
            for reply in (self.home.run("add fan in den", chat=True), self.home.load_sample(),
                          self.home.remove_rule(1, "x")):
                self.assertEqual(reply["stage"], "limit")
            self.assertFalse(self.home.env.rooms)
            self.assertEqual(len(self.home.chat_log), 1)
            clock.return_value = 110.0
            self.assertTrue(self.home.run("add fan in den")["ok"])

    def test_room_and_device_quotas(self):
        with self.slow_clock():
            names = ", ".join(f"d{i}" for i in range(20))
            self.assertTrue(self.home.run(f"add {names} in hall")["ok"])
            self.assertEqual(self.home.run("add extra in hall")["stage"], "limit")
            for i in range(14):
                self.assertTrue(self.home.run(f"add fan in room{i}")["ok"])
            self.assertEqual(self.home.run("add fan in attic")["stage"], "limit")
        self.assertEqual(len(self.home.env.rooms), 15)
        self.assertEqual(len(self.home.env.rooms["hall"]), 20)

    def test_rule_quota(self):
        with self.slow_clock():
            self.home.run("add sensor temp in den at 20C")
            self.home.run("add fan in den")
            for i in range(30):
                self.assertTrue(self.home.run(f"if den temp > {i}C turn on den fan")["ok"], i)
            self.assertEqual(self.home.run("if den temp > 40C turn on den fan")["stage"], "limit")
            self.assertTrue(self.home.remove_rule(1, self.home.env.rules[0].text)["ok"])
        self.assertEqual(len(self.home.env.rules), 29)


class SessionFileTests(unittest.TestCase):
    def test_oldest_files_are_evicted_and_bad_ids_refused(self):
        with TemporaryDirectory() as tmp, patch.object(session, "FOLDER", Path(tmp)), \
                patch.object(session, "MAX_SESSIONS", 3):
            for age, sid in enumerate(("00000001", "00000002", "00000003", "00000004")):
                session.session_db(sid).save({"rooms": {}, "rules": []})
                os.utime(Path(tmp) / f"{sid}.json", (1000 + age, 1000 + age))
            self.assertEqual(sorted(p.stem for p in Path(tmp).glob("*.json")),
                             ["00000002", "00000003", "00000004"])
            for bad in ("../../etc", "ABCDEF12", "1234567", "12345678\n"):
                with self.assertRaises(ValueError):
                    session.session_db(bad)


class VisualTests(unittest.TestCase):
    def setUp(self):
        self.store = use_memory_sessions(self)
        self.app = self.open()
        self.env = self.app.session_state["studio"].env

    def open(self):
        return AppTest.from_file(str(MAIN), default_timeout=40).run()

    def click(self, title):
        next(b for b in self.app.button if b.label == title).click().run()
        self.assertFalse(self.app.exception)

    def page(self, name):
        self.app.radio[0].set_value(name).run()
        self.assertFalse(self.app.exception)

    def box(self, label):
        return next(c for c in self.app.checkbox if c.label == label)

    def test_refresh_keeps_the_home_and_reset_clears_only_this_one(self):
        self.click("Load sample home")
        self.assertEqual([t.value for t in self.app.toast], ["Sample home loaded."])
        self.assertFalse(any("Sample home" in m.value for m in self.app.markdown))
        other = self.open()
        next(b for b in other.button if b.label == "Load sample home").click().run()
        sid = self.app.query_params["s"]
        sid = sid[0] if isinstance(sid, list) else sid
        self.assertRegex(sid, r"^[0-9a-f]{8}$")
        self.assertEqual(len(self.store), 2)

        st.cache_resource.clear()                 # as after a server restart
        again = AppTest.from_file(str(MAIN), default_timeout=40)
        again.query_params["s"] = sid
        again.run()
        env = again.session_state["studio"].env
        self.assertEqual(env.snapshot(), self.env.snapshot())

        self.app = again
        self.box("I understand").check().run()
        self.click("Clear all rooms")
        self.assertFalse(self.store[sid]["rooms"])
        self.assertEqual(sum(bool(home["rooms"]) for home in self.store.values()), 1)

    def test_sessions_are_isolated(self):
        self.click("Load sample home")
        other = self.open().session_state["studio"]
        self.assertTrue(self.env.rooms)
        self.assertFalse(other.env.rooms)

    def test_cached_home_from_before_temperature_limits_is_reloaded_once(self):
        self.click("Load sample home")
        sid = self.app.query_params["s"]
        sid = sid[0] if isinstance(sid, list) else sid
        saved = self.store[sid]["rooms"]["living_room"]["temp"]
        saved["value"] = 100
        del self.env.load_warnings  # Simulate the object cached before the deploy.
        self.app.run()
        self.assertFalse(self.app.exception)
        restored = self.app.session_state["studio"].env
        self.assertIsNot(restored, self.env)
        self.assertTrue(self.app.warning)
        self.assertEqual(saved["value"], 100)
        self.assertEqual(restored.lookup("living_room", "temp").value, 60)
        self.assertEqual(len(restored.rules), 1)
        self.page("Simulator")
        self.assertIs(self.app.session_state["studio"].env, restored)
        self.app.slider[0].set_value(20.).run()
        self.click("Apply to Home")
        self.assertEqual(self.store[sid]["rooms"]["living_room"]["temp"]["value"], 20)
        self.assertFalse(self.app.warning)

    def test_sample_home_names_latch_and_chat_log(self):
        self.click("Load sample home")
        studio = self.app.session_state["studio"]
        self.assertEqual(set(self.env.rooms), {"living_room", "kitchen"})
        self.assertEqual(len(self.env.rules), 1)
        self.page("Simulator")
        self.app.slider[0].set_value(30.).run()
        self.click("Apply to Home")
        self.assertTrue(any("Living Room Fan" in s.value for s in self.app.success))
        self.app.slider[0].set_value(29.).run()
        self.assertTrue(any("Already active" in i.value for i in self.app.info))
        self.assertFalse(studio.chat_log)
        self.assertTrue(studio.log)
        self.page("Assistant")
        self.assertEqual(len(self.app.chat_message), 0)
        self.assertEqual(len(self.app.sidebar.children), 0)

    def test_undo_survives_a_refresh_and_shows_in_chat(self):
        self.click("Load sample home")
        self.click("Turn on")
        sid = self.app.query_params["s"]
        again = AppTest.from_file(str(MAIN), default_timeout=40)
        again.query_params["s"] = sid[0] if isinstance(sid, list) else sid
        self.app = again.run()
        self.page("Assistant")
        self.click("Undo")
        self.assertFalse(self.env.lookup("living_room", "fan").value)
        self.assertEqual(len(self.app.chat_message), 2)

    def test_remove_a_device_and_its_rules_then_undo(self):
        self.click("Load sample home")
        next(w for w in self.app.selectbox if w.label == "What to remove").select("fan").run()
        self.box("Yes, remove it").check().run()
        self.click("Remove")
        self.assertNotIn("fan", self.env.rooms["living_room"])
        self.assertFalse(self.env.rules)
        self.box("Yes, remove it").check().run()      # now "Entire room"
        self.click("Remove")
        self.assertNotIn("living_room", self.env.rooms)
        self.click("Undo")
        self.click("Undo")
        self.assertEqual(len(self.env.rules), 1)

    def build(self):
        app = self.app
        app.text_input[0].set_value("Kitchen").run()
        self.click("Add device")
        next(w for w in app.selectbox if w.label == "Room").select("kitchen").run()
        next(w for w in app.selectbox if w.label == "Device template").select("Fan").run()
        self.click("Add device")
        self.page("Automations")
        self.click("Save rule")
        self.assertEqual(len(self.env.rules), 1)

    def test_invalid_form_and_prompt_rerun(self):
        self.click("Add device")
        self.assertTrue(self.app.warning)
        self.assertFalse(self.env.rooms)
        self.page("Assistant")
        self.click("All devices")
        self.app.run()
        self.assertEqual(len(self.app.chat_message), 2)

    def test_manual_buttons_and_assistant_honor_the_same_active_rule(self):
        app = self.app
        studio = app.session_state["studio"]
        for command in ("define sensor temp in kitchen as 20C", "add fan in kitchen"):
            self.assertTrue(studio.run(command)["ok"])
        self.page("Automations")
        for comparison, power in (("<=", "off"), (">", "on")):
            for label, option in (("Unit", "C"), ("Comparison", comparison), ("Turn device", power)):
                next(w for w in app.selectbox if w.label == label).select(option).run()
            app.number_input[0].set_value(28.).run()
            self.click("Save rule")
        self.assertEqual(len(self.env.rules), 2)
        before = self.env.history
        undo_count = len(studio.history)
        self.page("My Home")
        self.click("Turn on")
        self.assertIn("Rule 1 requires off", app.error[0].value)
        self.page("Assistant")
        app.chat_input[0].set_value("turn on the fan").run()
        self.assertFalse(app.exception)
        self.assertIn("Kitchen Temp is 20C", app.error[0].value)
        self.assertFalse(self.env.lookup("kitchen", "fan").value)
        self.assertIs(self.env.history, before)
        self.assertEqual(len(studio.history), undo_count)
        self.page("Simulator")
        app.slider[0].set_value(29.).run()
        self.click("Apply to Home")
        self.page("My Home")
        self.click("Turn off")
        self.assertIn("Rule 2 requires on", app.error[0].value)
        self.assertTrue(self.env.lookup("kitchen", "fan").value)

    def test_temperature_bounds_across_forms_and_preview(self):
        app = self.app

        def check_units():
            for unit, bounds in (("F", (-22., 140.)), ("C", (-30., 60.))):
                next(w for w in app.selectbox if w.label == "Unit").select(unit).run()
                self.assertFalse(app.exception)
                field = app.number_input[0]
                self.assertEqual((field.min, field.max), bounds)
                self.assertTrue(field.min <= field.value <= field.max)

        check_units()
        self.build()
        check_units()
        self.page("Simulator")
        self.assertEqual((app.slider[0].min, app.slider[0].max), (16., 30.))
        for reading in (30., 16.):
            app.slider[0].set_value(reading).run()
            self.click("Apply to Home")
            self.assertEqual(self.env.lookup("kitchen", "temp").value, reading)

    def test_multiword_form_names_through_rule_and_preview(self):
        app = self.app
        app.text_input[0].set_value("Living Room").run()
        app.text_input(key="name:Temperature").set_value("Air Temp").run()
        self.click("Add device")
        next(w for w in app.selectbox if w.label == "Room").select("living_room").run()
        next(w for w in app.selectbox if w.label == "Device template").select("Fan").run()
        name = "on" if shared else "ceiling_fan"
        app.text_input(key="name:Fan").set_value(name).run()
        self.click("Add device")
        self.click("Turn on")
        self.assertTrue(self.env.lookup("living_room", name).value)
        self.click("Turn off")
        self.page("Automations")
        self.click("Save rule")
        self.assertEqual(len(self.env.rules), 1)
        self.page("Simulator")
        app.slider[0].set_value(30.).run()
        self.assertFalse(self.env.lookup("living_room", name).value)
        self.click("Apply to Home")
        self.assertTrue(self.env.lookup("living_room", name).value)

    def test_visual_flow(self):
        self.build()
        self.page("Simulator")
        self.app.slider[0].set_value(30.).run()
        self.assertFalse(self.env.lookup("kitchen", "fan").value)
        self.click("Apply to Home")
        self.assertTrue(self.env.lookup("kitchen", "fan").value)
        self.app.toggle[0].set_value(True).run()
        self.assertTrue(self.app.json)
        self.click("Undo")
        self.assertFalse(self.env.lookup("kitchen", "fan").value)
        self.page("Export Config")
        self.assertIn("numeric_state", self.app.code[0].value)
        self.app.selectbox[0].select("JSON").run()
        self.assertEqual(len(json.loads(self.app.code[0].value)), 1)

    def test_cancel_delete_and_reset(self):
        self.build()
        self.box("Confirm removal").check().run()
        self.box("Confirm removal").uncheck().run()
        self.assertEqual(len(self.env.rules), 1)
        self.box("Confirm removal").check().run()
        self.click("Delete rule")
        self.assertFalse(self.env.rules)
        self.box("I understand").check().run()
        self.click("Clear all rooms")
        self.assertFalse(self.env.rooms)
        self.assertFalse(self.app.session_state["studio"].log)