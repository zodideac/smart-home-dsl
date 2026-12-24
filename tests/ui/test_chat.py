import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from controller import getResponseForUser as controller
from module.utilFunction import Environment

MAIN = str(Path(__file__).resolve().parents[2] / "main.py")


class ChatTests(unittest.TestCase):
    def test_chat_handles_valid_and_invalid_input(self):
        env = Environment()
        with patch.object(controller, "get_default_env", return_value=env):
            app = AppTest.from_file(MAIN, default_timeout=40).run()
            if app.radio:
                app.radio[0].set_value("Chat").run()
            app.chat_input[0].set_value("define sensor temp in kitchen as 20C").run()
            self.assertEqual(env.snapshot()["rooms"]["kitchen"]["temp"]["value"], "20C")
            app.chat_input[0].set_value("???").run()
            self.assertFalse(app.exception)
            self.assertTrue(app.warning or app.error)
            self.assertEqual(len(app.chat_message), 4)

    def test_shared_display_name(self):
        normalizer = SimpleNamespace(display_name=lambda name: f"Shared {name}")
        from ui.language import display_name
        with patch("ui.language.shared", normalizer):
            self.assertEqual(display_name("living_room"), "Shared living_room")

    def test_controller_suggestions_and_private_debug(self):
        reply = {"ok": False, "stage": "syntax", "message": "Try again",
                 "suggestions": ["show devices", "show rules", "show devices"],
                 "debug": {"canonical_dsl": "private-trace", "state_diff": {}}}
        with patch.object(controller, "get_default_env", return_value=Environment()), \
             patch("ui.studio.run_command", side_effect=lambda history, text: (history, reply)) as respond, \
             patch("ui.studio.inspect_command", side_effect=AssertionError("Unexpected reparse")):
            app = AppTest.from_file(MAIN, default_timeout=40).run()
            app.radio[0].set_value("Chat").run()
            app.chat_input[0].set_value("???").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.warning[0].value, "Try again")
            self.assertFalse(app.toggle[0].value)
            self.assertFalse(app.json)
            self.assertEqual(app.pills[0].options, ["show devices", "show rules"])
            app.pills[0].set_value("show devices").run()
            self.assertFalse(app.exception)
            self.assertEqual(respond.call_args.args[1], "show devices")
            app.toggle[0].set_value(True).run()
            self.assertIn("private-trace", app.sidebar.json[0].value)
            app.toggle[0].set_value(False).run()
            self.assertFalse(app.json)
            self.assertEqual(respond.call_count, 2)
