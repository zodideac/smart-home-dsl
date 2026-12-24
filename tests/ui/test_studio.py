import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import yaml
from streamlit.testing.v1 import AppTest

from controller import getResponseForUser as controller
from module.Database import Database
from module.utilFunction import Environment
from module.Exporter import home_assistant_automations
from module.utilFunction import Err
from ui.studio import Studio
from ui.language import shared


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
        self.assertAlmostEqual(data[0]["trigger"][0]["above"], 26.66666667)
        self.assertEqual(data[0]["action"][0]["target"]["entity_id"], "switch.living_room_fan")
        self.home.run("when living_room temp == 30C then set living_room fan to off")
        self.assertIsInstance(home_assistant_automations(self.home.env.state), Err)


class VisualTests(unittest.TestCase):
    def setUp(self):
        self.env = Environment()
        mock = patch.object(controller, "get_default_env", return_value=self.env)
        mock.start()
        self.addCleanup(mock.stop)
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[2] / "main.py"),
                                     default_timeout=40).run()

    def click(self, title):
        next(b for b in self.app.button if b.label == title).click().run()
        self.assertFalse(self.app.exception)

    def page(self, name):
        self.app.radio[0].set_value(name).run()
        self.assertFalse(self.app.exception)

    def build(self):
        app = self.app
        app.text_input[0].set_value("Kitchen").run()
        self.click("Add device")
        next(w for w in app.selectbox if w.label == "Room").select("kitchen").run()
        next(w for w in app.selectbox if w.label == "Device template").select("Fan").run()
        self.click("Add device")
        self.page("Automation")
        self.click("Save rule")
        self.assertEqual(len(self.env.rules), 1)

    def test_invalid_form_and_prompt_rerun(self):
        self.click("Add device")
        self.assertTrue(self.app.warning)
        self.assertFalse(self.env.rooms)
        self.page("Chat")
        self.click("Show devices")
        self.app.run()
        self.assertEqual(len(self.app.chat_message), 2)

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
        self.page("Automation")
        self.click("Save rule")
        self.assertEqual(len(self.env.rules), 1)
        self.page("What-If")
        app.slider[0].set_value(30.).run()
        self.assertFalse(self.env.lookup("living_room", name).value)
        self.click("Apply reading")
        self.assertTrue(self.env.lookup("living_room", name).value)

    def test_visual_flow(self):
        self.build()
        self.page("What-If")
        self.app.slider[0].set_value(30.).run()
        self.assertFalse(self.env.lookup("kitchen", "fan").value)
        self.click("Apply reading")
        self.assertTrue(self.env.lookup("kitchen", "fan").value)
        self.app.toggle[0].set_value(True).run()
        self.assertTrue(self.app.json)
        self.click("Undo")
        self.assertFalse(self.env.lookup("kitchen", "fan").value)
        self.page("Export")
        self.assertIn("numeric_state", self.app.code[0].value)
        self.app.selectbox[0].select("JSON").run()
        self.assertEqual(len(json.loads(self.app.code[0].value)), 1)

    def test_cancel_delete_and_reset(self):
        self.build()
        self.app.checkbox[0].check().run()
        self.app.checkbox[0].uncheck().run()
        self.assertEqual(len(self.env.rules), 1)
        self.app.checkbox[0].check().run()
        self.click("Delete rule")
        self.assertFalse(self.env.rules)
        self.app.sidebar.checkbox[0].check().run()
        self.click("Reset everything")
        self.assertFalse(self.env.rooms)
        self.assertFalse(self.app.session_state["studio"].log)
