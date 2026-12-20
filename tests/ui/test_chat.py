import unittest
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
