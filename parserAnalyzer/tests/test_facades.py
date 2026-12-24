"""Step 6 tests: the facades other tasks call.

  run_command(history, text)                  controller (Task B's pipeline + Task A's step)
  preview_what_if(state, room, sensor, value) module/utilFunction.py
  export_home_assistant_yaml / _json(state)   module/Exporter.py
"""
import json
import unittest
from unittest import mock

import yaml

from _paths import ANTLR_READY

from module.ASTUtils import BinExpr, BoolLit, DeclareOp, DeviceRef, MutateOp, RuleOp, UnitLit
from module.Database import Database
from module.Exporter import (ExportError, export_home_assistant_json,
                             export_home_assistant_yaml, home_assistant_automations)
from module.utilFunction import (Environment, Err, History, MutabilityError, Ok, ScopeError,
                                 preview_what_if)


def kitchen_env(*rules):
    env = Environment(Database(None))
    env.run(DeclareOp("sensor", ["temp"], "kitchen", UnitLit(20, "C")))
    env.run(DeclareOp("actuator", ["fan", "alarm"], "kitchen", BoolLit(False)))
    for rule in rules:
        env.run(rule)
    return env


def threshold_rule(op=">", limit=UnitLit(80, "F"), device="fan", on=True):
    return RuleOp(BinExpr(op, DeviceRef("kitchen", "temp"), limit), "kitchen", device, BoolLit(on))


def broken_save(state):
    raise OSError("disk full")


class ExporterTests(unittest.TestCase):
    def test_a_threshold_rule_becomes_a_numeric_state_automation(self):
        state = kitchen_env(threshold_rule(limit=UnitLit(30, "C"))).state
        self.assertEqual(home_assistant_automations(state), Ok([{
            "id": "domus_rule_1",
            "alias": "when kitchen temp > 30C then set kitchen fan to on",
            "trigger": [{"platform": "numeric_state", "above": 30.0,
                         "entity_id": "sensor.kitchen_temp"}],
            "action": [{"service": "switch.turn_on",
                        "target": {"entity_id": "switch.kitchen_fan"}}]}]))

    def test_below_and_off(self):
        state = kitchen_env(threshold_rule("<", UnitLit(10, "C"), on=False)).state
        [auto] = home_assistant_automations(state).value
        self.assertEqual(auto["trigger"][0]["below"], 10.0)
        self.assertEqual(auto["action"][0]["service"], "switch.turn_off")

    def test_fahrenheit_threshold_is_written_in_celsius(self):
        state = kitchen_env(threshold_rule(limit=UnitLit(86, "F"))).state
        self.assertEqual(home_assistant_automations(state).value[0]["trigger"][0]["above"], 30.0)

    def test_unsupported_rules_are_rejected(self):
        on = BinExpr("==", DeviceRef("kitchen", "fan"), BoolLit(True))
        for rule in (threshold_rule(">="),                                   # HA has no >=
                     RuleOp(on, "kitchen", "alarm", BoolLit(True))):         # not a sensor
            result = home_assistant_automations(kitchen_env(rule).state)
            self.assertIsInstance(result, Err)
            self.assertEqual(result.error.fields, {"reason": "unsupported_rule", "index": 1})

    def test_one_bad_rule_rejects_the_whole_export(self):
        state = kitchen_env(threshold_rule(), threshold_rule(">=", device="alarm")).state
        self.assertEqual(home_assistant_automations(state).error.fields["index"], 2)
        with self.assertRaises(ExportError):
            export_home_assistant_yaml(state)
        with self.assertRaises(ExportError):
            export_home_assistant_json(state)

    def test_yaml_and_json_hold_the_same_data(self):
        state = kitchen_env(threshold_rule(), threshold_rule("<", UnitLit(15, "C"), "alarm")).state
        self.assertEqual(yaml.safe_load(export_home_assistant_yaml(state)),
                         json.loads(export_home_assistant_json(state)))

    def test_no_rules_is_an_empty_list(self):
        state = kitchen_env().state
        self.assertEqual((export_home_assistant_yaml(state), export_home_assistant_json(state)),
                         ("[]\n", "[]"))


class WhatIfTests(unittest.TestCase):
    def test_preview_shows_fired_rules_and_saves_nothing(self):
        env = kitchen_env(threshold_rule())
        env.db.save = broken_save                           # any save would raise
        preview, fired = preview_what_if(env.state, "kitchen", "temp", UnitLit(30, "C")).value
        self.assertEqual([f["target"] for f in fired], ["kitchen.fan"])
        self.assertEqual(preview.rooms["kitchen"]["fan"].value, True)
        self.assertEqual(env.state.rooms["kitchen"]["fan"].value, False)

    def test_preview_rejects_what_simulate_rejects(self):
        state = kitchen_env().state
        self.assertIsInstance(preview_what_if(state, "attic", "temp", UnitLit(1, "C")).error, ScopeError)
        self.assertIsInstance(preview_what_if(state, "kitchen", "fan", BoolLit(True)).error,
                              MutabilityError)


@unittest.skipUnless(ANTLR_READY, "needs the generated ANTLR parser")
class RunCommandTests(unittest.TestCase):
    def setUp(self):
        from controller.getResponseForUser import get_response_for_user, run_command
        self.run_command, self.get_response = run_command, get_response_for_user

    def house(self):
        history = History()
        for text in ("add sensor temp in kitchen at 20C", "add fan in kitchen"):
            history, reply = self.run_command(history, text)
            self.assertTrue(reply["ok"], text)
        return history

    def test_a_change_returns_a_longer_history_and_leaves_the_old_one(self):
        start = self.house()
        after, reply = self.run_command(start, "turn on kitchen fan")
        self.assertEqual((reply["ok"], reply["op"], reply["debug"]["stage"]), (True, "MutateOp", "executed"))
        self.assertEqual(len(after.states), len(start.states) + 1)
        self.assertEqual(start.current.rooms["kitchen"]["fan"].value, False)
        self.assertEqual(after.undo().value, start)

    def test_queries_rejections_and_coaching_return_the_same_history(self):
        start = self.house()
        for text in ("what is kitchen fan", "set kitchen temp to 100C", "bake me a pizza"):
            history, reply = self.run_command(start, text)
            self.assertIs(history, start, text)
        self.assertEqual(self.run_command(start, "set kitchen temp to 100C")[1]["error_type"],
                         "Mutability Error")

    def test_casual_english_goes_through_the_normalizer(self):
        _, reply = self.run_command(self.house(), "check kitchen")
        self.assertEqual(reply["debug"]["canonical_dsl"], "what is status of kitchen")

    def test_get_response_saves_through_the_environment(self):
        env = Environment(Database(None))
        self.assertTrue(self.get_response("add fan in kitchen", env)["ok"])
        self.assertTrue(env.history.can_undo)

    def test_a_failed_save_is_an_internal_error_and_changes_nothing(self):
        env = Environment(Database(None))
        before = env.history
        env.db.save = broken_save
        reply = self.get_response("add fan in kitchen", env)
        self.assertEqual((reply["ok"], reply["stage"]), (False, "internal"))
        self.assertIs(env.history, before)

    def test_a_bug_in_step_is_an_internal_error_not_a_crash(self):
        start = self.house()
        with mock.patch("controller.getResponseForUser.step", side_effect=RuntimeError("bug")):
            history, reply = self.run_command(start, "turn on kitchen fan")
        self.assertIs(history, start)
        self.assertEqual((reply["ok"], reply["stage"]), (False, "internal"))
        self.assertIn("RuntimeError", reply["detail"])


if __name__ == "__main__":
    unittest.main()
